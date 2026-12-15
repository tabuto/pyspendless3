#!/usr/bin/env python3
"""Il metro della configurazione esterna della pipeline (issue #15).

Non e' pytest (il progetto non lo usa): script di controllo con Checker e
sys.exit(0/1). Niente database, niente rete, niente import dell'app.

    cd pyspendless
    .venv/bin/python test/test_gh15.py config     # il lettore del config
    .venv/bin/python test/test_gh15.py uniq       # una sola fonte per i protetti
    .venv/bin/python test/test_gh15.py grep       # niente riferimenti al progetto
    .venv/bin/python test/test_gh15.py workflow   # agent.yml, prompt e template
    .venv/bin/python test/test_gh15.py            # tutte

Cosa fissa questo file, e perche'.

- **Il config e' l'unica fonte.** Non basta che `.agentic/config.json` esista e
  che gli script lo leggano: si cambia il config in una copia e si pretende che
  il comportamento cambi. Un modulo che legge il config e poi usa comunque la
  sua lista scritta a mano passerebbe qualunque controllo sulla sola presenza
  del file.
- **Un config invalido si rifiuta, non si aggira.** Il danno vero non e' un
  config rotto: e' un config *accettato a meta'*. Una `regression` vuota, una
  regex senza `^`, una chiave scritta male: in tutti e tre i casi un controllo
  si spegne in silenzio e la pipeline continua a dire "verde". Qui ogni caso
  deve sollevare ErroreConfig, e si pretende *quello*: non un KeyError, non un
  traceback, non un valore di default.
- **I due presidi restano diversi dove devono.** `run_phases` difende il
  perimetro di una fase (cio' che non si tocca MAI), il presidio in CI difende
  la PR (che aggiunge `.github/workflows/` e `docs/agentic/`). Unificare la
  fonte non vuol dire appiattire la differenza: la tabella qui sotto la fissa
  nelle due colonne, come gia' fa test_task29_0.py.
- **Il presidio deve girare da solo.** La CI lo estrae dal branch di base con
  `git show` e lo esegue da RUNNER_TEMP, fuori dall'albero del repo. Se per
  leggere il config avesse bisogno del repo intorno, il presidio morirebbe
  proprio nel momento in cui serve. Qui si riproduce quella condizione.
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PKG)
SCRIPTS = os.path.join(ROOT, '.github', 'scripts')
CONFIG = os.path.join(ROOT, '.agentic', 'config.json')

SEZIONI = ('config', 'uniq', 'grep', 'workflow')

# I path su cui le due viste si confrontano: (percorso, protetto per una fase,
# protetto in CI). Le righe dove le due colonne differiscono sono la parte
# importante: un mandato puo' concedere .github/workflows/ a una fase, la PR
# dell'agente no. Appiattire la differenza farebbe passare questa tabella solo
# se si cambiasse la tabella, ed e' il punto.
TABELLA = [
    ('pyspendless/test/test_task29_0.py',                 True,  True),
    ('pyspendless/test/fixtures/labels_cases.json',       True,  True),
    ('issue/gh-12/spec.md',                               True,  True),
    ('backlog/task29-0-agentic-workflow/task29-spec.md',  True,  True),
    ('CLAUDE.md',                                         True,  True),
    ('.agentic/config.json',                              True,  True),
    ('.agentic/setup.sh',                                 True,  True),
    ('pyspendless/app.py',                                False, False),
    ('issue/gh-12/fasi/fase-1.md',                        False, False),
    ('.github/workflows/ci.yml',                          False, True),
    ('docs/agentic/workflow.md',                          False, True),
    ('docs/agentic/runs.md',                              False, False),
]

# I config rotti: (nome del caso, trasformazione del config valido). Ognuno deve
# far sollevare ErroreConfig.
def _rotti():
    return [
        ('una chiave obbligatoria manca', lambda d: d.pop('regression')),
        ('una chiave sconosciuta (un refuso spegne un controllo)',
         lambda d: d.update({'regresion': []})),
        ('version diversa da quella che il codice legge', lambda d: d.update({'version': 99})),
        ('owners vuoto (nessuno potrebbe piu\' muovere la pipeline)',
         lambda d: d.update({'owners': []})),
        ('regression vuota (le fasi passerebbero senza regressioni)',
         lambda d: d.update({'regression': []})),
        ('una regex dei protetti non ancorata a ^',
         lambda d: d['protected'].update({'always': ['pyspendless/test/']})),
        ('una regex dei protetti non compilabile',
         lambda d: d['protected'].update({'always': ['^pyspendless/test/[']})),
        ('metro_pattern senza {n}',
         lambda d: d.update({'metro_pattern': 'pyspendless/test/metro.py'})),
        ('max_turns non positivo', lambda d: d.update({'max_turns': 0})),
        ('package_dir assoluto', lambda d: d.update({'package_dir': '/etc'})),
        ('repo senza proprietario/nome', lambda d: d.update({'repo': 'pyspendless3'})),
        ('owners non e\' una lista', lambda d: d.update({'owners': 'tabuto'})),
    ]


class Checker:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.failures = []

    def section(self, titolo):
        print('\n== {} =='.format(titolo))

    def check(self, descrizione, condizione, dettaglio=''):
        if condizione:
            self.passed += 1
            print('  OK   {}'.format(descrizione))
        else:
            self.failed += 1
            self.failures.append(descrizione)
            print('  FAIL {}{}'.format(
                descrizione, ' -> {}'.format(dettaglio) if dettaglio else ''))

    def group(self, descrizione, problemi, totale):
        self.check('{} ({}/{})'.format(descrizione, totale - len(problemi), totale),
                   not problemi, '; '.join(str(p) for p in problemi[:6]))

    def riepilogo(self):
        print('\n' + '-' * 68)
        print('{} controlli superati, {} falliti'.format(self.passed, self.failed))
        if self.failures:
            print('\nFalliti:')
            for f in self.failures:
                print('  - {}'.format(f))
        return 1 if self.failed else 0


def _carica_modulo(nome, percorso, config=None):
    """Importa un modulo per path, con AGENTIC_CONFIG impostata per l'import.

    Serve a dimostrare che il comportamento SEGUE il config: lo stesso modulo,
    importato due volte con due config diversi, deve rispondere in due modi.
    """
    import importlib.util
    prima = os.environ.get('AGENTIC_CONFIG')
    if config is not None:
        os.environ['AGENTIC_CONFIG'] = config
    try:
        spec = importlib.util.spec_from_file_location(nome, percorso)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, None
    except Exception as e:                                   # noqa: BLE001
        return None, '{}: {}'.format(type(e).__name__, e)
    finally:
        if prima is None:
            os.environ.pop('AGENTIC_CONFIG', None)
        else:
            os.environ['AGENTIC_CONFIG'] = prima


def _scrivi_config(cartella, dati, nome='config.json'):
    p = os.path.join(cartella, nome)
    with io.open(p, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(dati, ensure_ascii=False, indent=1))
    return p


def _senza_commenti_py(testo):
    """Il sorgente Python senza commenti e senza stringhe (docstring comprese).

    Un riferimento storico in un commento e' lecito - la issue #15 lo dice
    esplicitamente - un riferimento nel codice no. Si usa tokenize invece di
    una regex sulle righe perche' una regex non distingue `# pyspendless` da
    una stringa che contiene un cancelletto.
    """
    import tokenize
    fuori = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(testo).readline):
            if tok.type in (tokenize.COMMENT, tokenize.STRING):
                continue
            fuori.append(tok.string)
    except (tokenize.TokenError, IndentationError):
        return testo
    return '\n'.join(fuori)


def _senza_commenti_yaml(testo):
    righe = []
    for riga in testo.splitlines():
        if riga.lstrip().startswith('#'):
            continue
        righe.append(riga)
    return '\n'.join(righe)


def leggi(*parti):
    p = os.path.join(ROOT, *parti)
    if not os.path.exists(p):
        return None
    with io.open(p, encoding='utf-8') as fh:
        return fh.read()


# ===========================================================================
# config -- il lettore
# ===========================================================================

def check_config(checker):
    checker.section('config -- il lettore di .agentic/config.json')

    checker.check('.agentic/config.json esiste', os.path.exists(CONFIG), CONFIG)
    if not os.path.exists(CONFIG):
        return

    mod, errore = _carica_modulo('agentic_config', os.path.join(SCRIPTS, 'agentic_config.py'))
    checker.check('.github/scripts/agentic_config.py si carica', mod is not None, errore)
    if mod is None:
        return

    try:
        cfg = mod.carica(ROOT)
        errore = None
    except Exception as e:                                   # noqa: BLE001
        cfg, errore = None, '{}: {}'.format(type(e).__name__, e)
    checker.check('il config del repo e\' valido', cfg is not None, errore)
    if cfg is None:
        return

    checker.check('owners non e\' vuoto: qualcuno deve poter muovere la pipeline',
                  bool(cfg['owners']))
    checker.check('regression e\' una lista di COMANDI, non di nomi di file '
                  '(un nome di file costringe il codice a sapere come si esegue)',
                  all(' ' in c for c in cfg['regression']),
                  cfg['regression'][:1])

    # Il rifiuto. Qui si pretende ErroreConfig e non "una qualunque eccezione":
    # un KeyError che sfugge dice la stessa cosa all'utente di un segfault.
    cartella = tempfile.mkdtemp(prefix='gh15-')
    try:
        problemi = []
        for nome, rompi in _rotti():
            dati = json.loads(io.open(CONFIG, encoding='utf-8').read())
            rompi(dati)
            p = _scrivi_config(cartella, dati, 'rotto.json')
            try:
                mod.carica(os.path.dirname(os.path.dirname(p)))
                problemi.append('{}: accettato'.format(nome))
            except mod.ErroreConfig:
                pass
            except Exception as e:                           # noqa: BLE001
                problemi.append('{}: {} invece di ErroreConfig'.format(nome, type(e).__name__))
        checker.group('ogni config invalido solleva ErroreConfig', problemi, len(_rotti()))

        # Il file che non c'e' e il JSON rotto: i due modi piu' banali, ed e'
        # dove un default silenzioso farebbe piu' danno.
        for nome, contenuto in [('JSON non valido', '{"version": 1,'),
                                ('file vuoto', '')]:
            p = os.path.join(cartella, 'config.json')
            with io.open(p, 'w', encoding='utf-8') as fh:
                fh.write(contenuto)
            try:
                mod.carica(cartella)
                esito = 'accettato'
            except mod.ErroreConfig:
                esito = None
            except Exception as e:                           # noqa: BLE001
                esito = type(e).__name__
            checker.check('{} -> ErroreConfig'.format(nome), esito is None, esito)

        os.remove(os.path.join(cartella, 'config.json'))
        try:
            mod.carica(cartella)
            esito = 'accettato'
        except mod.ErroreConfig:
            esito = None
        except Exception as e:                               # noqa: BLE001
            esito = type(e).__name__
        checker.check('config assente -> ErroreConfig col percorso cercato', esito is None, esito)
    finally:
        shutil.rmtree(cartella, ignore_errors=True)

    # Le viste.
    checker.check('metro(<n>) ricava il percorso del metro dal metro_pattern',
                  mod.metro(15, cfg) == cfg['metro_pattern'].replace('{n}', '15'),
                  mod.metro(15, cfg))
    rx = re.compile(mod.metro_regex(cfg))
    atteso = cfg['metro_pattern'].replace('{n}', '7')
    checker.check('metro_regex riconosce il metro di una issue e non altro',
                  rx.match(atteso) is not None
                  and rx.match(cfg['metro_pattern'].replace('{n}', '')) is None
                  and rx.match('altro/' + atteso) is None,
                  mod.metro_regex(cfg))

    fase = mod.protetti(cfg)
    ci = mod.protetti(cfg, ci=True)
    checker.check('protetti(ci=True) contiene protetti(ci=False) e non viceversa: '
                  'il presidio della PR e\' piu\' severo del perimetro di una fase',
                  set(fase) < set(ci),
                  '{} vs {}'.format(len(fase), len(ci)))
    checker.check('la differenza fra le due viste e\' esattamente ci_extra',
                  set(ci) - set(fase) == set(cfg['protected']['ci_extra']))

    # AGENTIC_CONFIG: la condizione del presidio in CI, che gira fuori dal repo.
    cartella = tempfile.mkdtemp(prefix='gh15-env-')
    try:
        dati = json.loads(io.open(CONFIG, encoding='utf-8').read())
        dati['package_dir'] = 'altro-progetto'
        p = _scrivi_config(cartella, dati)
        prima = os.environ.get('AGENTIC_CONFIG')
        os.environ['AGENTIC_CONFIG'] = p
        try:
            altro = mod.carica()
        finally:
            if prima is None:
                os.environ.pop('AGENTIC_CONFIG', None)
            else:
                os.environ['AGENTIC_CONFIG'] = prima
        checker.check('AGENTIC_CONFIG vince sul percorso dedotto dal repo '
                      '(il presidio in CI gira da RUNNER_TEMP, fuori dall\'albero)',
                      altro['package_dir'] == 'altro-progetto', altro['package_dir'])
    finally:
        shutil.rmtree(cartella, ignore_errors=True)

    # La CLI che usano i workflow.
    for args, atteso_out in [(['verifica'], None), (['metro', '15'], mod.metro(15, cfg))]:
        proc = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, 'agentic_config.py')] + args,
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out = proc.stdout.decode('utf-8', 'replace').strip()
        checker.check('CLI `{}` esce 0{}'.format(
            ' '.join(args), '' if atteso_out is None else ' e stampa {}'.format(atteso_out)),
            proc.returncode == 0 and (atteso_out is None or out == atteso_out),
            'exit {} out={!r}'.format(proc.returncode, out))

    cartella = tempfile.mkdtemp(prefix='gh15-cli-')
    try:
        p = os.path.join(cartella, 'config.json')
        with io.open(p, 'w', encoding='utf-8') as fh:
            fh.write('{"version": 1,')
        env = dict(os.environ, AGENTIC_CONFIG=p)
        proc = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, 'agentic_config.py'), 'verifica'],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        err = proc.stderr.decode('utf-8', 'replace')
        checker.check('la CLI su un config rotto esce 1 con un messaggio, non con un '
                      'traceback (il rifiuto e\' governato)',
                      proc.returncode == 1 and 'Traceback' not in err
                      and 'ERRORE di configurazione' in err,
                      'exit {} err={!r}'.format(proc.returncode, err[-200:]))
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


# ===========================================================================
# uniq -- una sola fonte per i path protetti
# ===========================================================================

def check_uniq(checker):
    checker.section('uniq -- una sola fonte per i path protetti')

    runner, e1 = _carica_modulo('run_phases', os.path.join(SCRIPTS, 'run_phases.py'))
    presidio, e2 = _carica_modulo('check_protected_paths',
                                  os.path.join(SCRIPTS, 'check_protected_paths.py'))
    checker.check('run_phases.py si carica', runner is not None, e1)
    checker.check('check_protected_paths.py si carica', presidio is not None, e2)
    if runner is None or presidio is None:
        return

    problemi = []
    for percorso, atteso_fase, atteso_ci in TABELLA:
        got_fase = runner.protetto(percorso)
        got_ci = bool(presidio.protected_violations([percorso]))
        if got_fase != atteso_fase:
            problemi.append('{}: perimetro={} atteso {}'.format(percorso, got_fase, atteso_fase))
        if got_ci != atteso_ci:
            problemi.append('{}: CI={} atteso {}'.format(percorso, got_ci, atteso_ci))
    checker.group('le due viste giudicano la tabella come prima del config', problemi,
                  len(TABELLA) * 2)

    # La prova che la fonte e' davvero una sola: con un config che non protegge
    # nulla, ENTRAMBI devono smettere di proteggere. Se un modulo tenesse la sua
    # lista scritta a mano, qui resterebbe protetto.
    cartella = tempfile.mkdtemp(prefix='gh15-uniq-')
    try:
        dati = json.loads(io.open(CONFIG, encoding='utf-8').read())
        dati['protected'] = {'always': ['^mai-nessun-file-si-chiama-cosi/'],
                             'ci_extra': [], 'exceptions': [], 'creatable': []}
        p = _scrivi_config(cartella, dati)
        finto_runner, e1 = _carica_modulo('run_phases_x',
                                          os.path.join(SCRIPTS, 'run_phases.py'), config=p)
        finto_presidio, e2 = _carica_modulo('check_protected_paths_x',
                                            os.path.join(SCRIPTS, 'check_protected_paths.py'),
                                            config=p)
        checker.check('i due moduli si caricano con un config diverso',
                      finto_runner is not None and finto_presidio is not None,
                      e1 or e2)
        if finto_runner is not None and finto_presidio is not None:
            checker.check('il perimetro delle fasi SEGUE il config '
                          '(con protected vuoto, il metro non e\' piu\' protetto)',
                          not finto_runner.protetto('pyspendless/test/test_task29_0.py'))
            checker.check('il presidio in CI SEGUE il config',
                          not finto_presidio.protected_violations(
                              ['pyspendless/test/test_task29_0.py']))
    finally:
        shutil.rmtree(cartella, ignore_errors=True)

    # Il config e' protetto: senza, un agente si accorcia le regressioni.
    checker.check('.agentic/config.json e\' protetto nel perimetro di una fase',
                  runner.protetto('.agentic/config.json'))
    checker.check('.agentic/config.json e\' protetto anche se lo si CREA fuori fase '
                  '(non e\' fra i creabili: il tasker non lo scrive)',
                  bool(presidio.protected_violations(['A\t.agentic/config.json'], fase=False)))

    # L'eccezione dichiarata: resta una scelta leggibile, ora nel config.
    cfg = json.loads(io.open(CONFIG, encoding='utf-8').read())
    checker.check('l\'eccezione su runs.md e\' dichiarata per nome nel config, '
                  'non e\' l\'effetto di un prefisso scritto male',
                  'docs/agentic/runs.md' in cfg['protected']['exceptions'])

    # Il presidio deve girare DA SOLO, come fa la CI: tre file in una cartella
    # qualunque, AGENTIC_CONFIG valorizzata, nessun repo intorno.
    cartella = tempfile.mkdtemp(prefix='gh15-solo-')
    try:
        for f in ('check_protected_paths.py', 'agentic_config.py'):
            shutil.copy(os.path.join(SCRIPTS, f), cartella)
        shutil.copy(CONFIG, cartella)
        env = dict(os.environ, AGENTIC_CONFIG=os.path.join(cartella, 'config.json'))
        flusso = ('commit abc [#12][F1] roba\nM\tpyspendless/test/test_gh12.py\n')
        proc = subprocess.run([sys.executable, os.path.join(cartella, 'check_protected_paths.py')],
                              input=flusso.encode('utf-8'), cwd=tempfile.gettempdir(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        err = proc.stderr.decode('utf-8', 'replace')
        checker.check('il presidio gira fuori dal repo con i soli tre file e boccia '
                      'il commit di fase che tocca il metro '
                      '(e\' come lo esegue la CI: git show + RUNNER_TEMP)',
                      proc.returncode == 1 and 'test_gh12.py' in err and 'Traceback' not in err,
                      'exit {} err={!r}'.format(proc.returncode, err[-200:]))
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


# ===========================================================================
# grep -- niente riferimenti al progetto nel codice della pipeline
# ===========================================================================

# Il criterio della issue #15, reso eseguibile. I riferimenti leciti sono quelli
# nei commenti e nelle docstring (la storia del perche' una riga esiste vale
# piu' della purezza del grep); nel CODICE non ne deve restare nessuno.
PROGETTO = re.compile(r'pyspendless|tabuto|test_task(19|22|23|26)|ps-py|ps-ui')

CODICE_PIPELINE = [
    ('.github/scripts/agent_router.py', _senza_commenti_py),
    ('.github/scripts/run_phases.py', _senza_commenti_py),
    ('.github/scripts/check_protected_paths.py', _senza_commenti_py),
    ('.github/scripts/agentic_config.py', _senza_commenti_py),
    ('.github/workflows/agent.yml', _senza_commenti_yaml),
]

# I testi che un agente legge come mandato: qui il riferimento non deve esserci
# nemmeno nei commenti, perche' il testo E' il prompt.
PROMPT = [
    '.github/agent-templates/plan.md',
    '.github/agent-templates/fase-N.md',
    '.claude/agents/planner.md',
    '.claude/agents/tasker.md',
    '.claude/skills/run-phase/SKILL.md',
    '.claude/skills/split-tasks/SKILL.md',
    '.claude/skills/classify-issue/SKILL.md',
]


def check_grep(checker):
    checker.section('grep -- il codice della pipeline non nomina il progetto')

    problemi = []
    for percorso, ripulisci in CODICE_PIPELINE:
        testo = leggi(percorso)
        if testo is None:
            problemi.append('{}: manca'.format(percorso))
            continue
        trovati = sorted(set(PROGETTO.findall(ripulisci(testo))))
        if trovati:
            problemi.append('{}: {}'.format(percorso, trovati))
    checker.group('nessun riferimento al progetto nel codice (commenti e docstring '
                  'esclusi: la storia resta)', problemi, len(CODICE_PIPELINE))

    problemi = []
    for percorso in PROMPT:
        testo = leggi(percorso)
        if testo is None:
            problemi.append('{}: manca'.format(percorso))
            continue
        trovati = sorted(set(PROGETTO.findall(testo)))
        if trovati:
            problemi.append('{}: {}'.format(percorso, trovati))
    checker.group('nessun riferimento al progetto nei prompt, nemmeno nei commenti '
                  '(il testo E\' il mandato che l\'agente legge)', problemi, len(PROMPT))

    # Il seme del database e' codice DI PROGETTO, non della pipeline: sta in
    # .agentic/ con il config e il setup, non in .github/scripts/. E' il confine
    # che rende onesto il grep qui sopra, invece di tenerlo con un'eccezione.
    checker.check('il seme del database sta in .agentic/ (codice di progetto), '
                  'non fra gli script della pipeline',
                  os.path.exists(os.path.join(ROOT, '.agentic', 'seed_ci_db.py'))
                  and not os.path.exists(os.path.join(SCRIPTS, 'seed_ci_db.py')))
    setup = leggi('.agentic', 'setup.sh')
    checker.check('.agentic/setup.sh esiste ed e\' eseguibile',
                  setup is not None
                  and os.access(os.path.join(ROOT, '.agentic', 'setup.sh'), os.X_OK))

    # Non basta che il seme esista: deve GIRARE da dove sta. Spostandolo in
    # .agentic/ il suo sys.path e' rimasto indietro di un livello e `import
    # conf` falliva - dentro il setup, cioe' prima che qualunque fase partisse,
    # e con un messaggio che accusava l'ambiente invece dello spostamento. Qui
    # si esegue davvero, su un database usa-e-getta.
    cartella = tempfile.mkdtemp(prefix='gh15-seme-')
    try:
        db = os.path.join(cartella, 'seme.db')
        env = dict(os.environ, DATABASE_URL='sqlite:///' + db)
        proc = subprocess.run([sys.executable, os.path.join(ROOT, '.agentic', 'seed_ci_db.py')],
                              cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env)
        uscita = proc.stdout.decode('utf-8', 'replace')
        checker.check('il seme gira da .agentic/ e semina un database usa-e-getta',
                      proc.returncode == 0 and os.path.exists(db),
                      'exit {}: {}'.format(proc.returncode, uscita[-300:]))
        # Idempotente: la seconda esecuzione non duplica e non fallisce.
        proc = subprocess.run([sys.executable, os.path.join(ROOT, '.agentic', 'seed_ci_db.py')],
                              cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env)
        checker.check('il seme e\' idempotente: rilanciarlo non rompe niente',
                      proc.returncode == 0,
                      proc.stdout.decode('utf-8', 'replace')[-300:])
    finally:
        shutil.rmtree(cartella, ignore_errors=True)

    # E senza DATABASE_URL si rifiuta, invece di scrivere nel database di
    # sviluppo: il controllo sta PRIMA degli import, ed e' giusto cosi'.
    env = dict(os.environ)
    env.pop('DATABASE_URL', None)
    proc = subprocess.run([sys.executable, os.path.join(ROOT, '.agentic', 'seed_ci_db.py')],
                          cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    uscita = proc.stdout.decode('utf-8', 'replace')
    checker.check('senza DATABASE_URL il seme si rifiuta di scrivere, e lo dice',
                  proc.returncode != 0 and 'DATABASE_URL' in uscita
                  and 'Traceback' not in uscita,
                  uscita[-200:])


# ===========================================================================
# workflow -- agent.yml, prompt, template
# ===========================================================================

def check_workflow(checker):
    checker.section('workflow -- agent.yml legge il config, non il progetto')

    yml = leggi('.github', 'workflows', 'agent.yml')
    if yml is None:
        checker.check('.github/workflows/agent.yml esiste', False)
        return

    checker.check('nessuna guardia con l\'owner scritto a mano',
                  "sender.login == 'tabuto'" not in yml)
    guardie = len(re.findall(r'github\.event\.sender\.login', yml))
    checker.check('la guardia sull\'autore c\'e\' ancora su ogni job (6): toglierla '
                  'sarebbe il modo piu\' rapido di far passare questo controllo',
                  guardie == 6, guardie)
    checker.check('la guardia confronta con il proprietario del repo, che GitHub '
                  'conosce da se\' (un file non si puo\' leggere prima del checkout)',
                  'github.repository_owner' in yml)

    # Il comando di setup non si scrive nel workflow: il workflow lo CHIEDE al
    # config ed esegue quello che riceve. Pretendere qui il percorso letterale
    # sarebbe pretendere il difetto che la issue #15 toglie.
    checker.check('il job fasi prepara l\'ambiente con UN solo passo, che chiede '
                  'il comando al config invece di saperlo',
                  'agentic_config.py get setup' in yml
                  and 'python3 -m venv' not in yml
                  and 'pip install' not in yml)
    checker.check('il percorso del metro nei prompt viene dal config, non scritto '
                  'a mano',
                  'agentic_config.py metro' in yml)
    checker.check('agent.yml verifica il config prima di usarlo: un config rotto '
                  'deve fermare il giro, non farlo partire a meta\'',
                  'agentic_config.py verifica' in yml)

    # Il job fasi copia gli script fuori dal checkout per non farsi giudicare
    # dal codice del branch dell'agente. Dalla issue #15 il config concorre a
    # quel giudizio (dice quali sono i protetti), quindi deve seguire la stessa
    # strada: copiato dalla base e passato in AGENTIC_CONFIG.
    blocco = re.search(r'^  fasi:.*?(?=^  \w[\w-]*:|\Z)', yml, re.M | re.S)
    fasi_job = blocco.group(0) if blocco else ''
    checker.check('il job fasi copia anche il config fuori dal checkout e lo passa '
                  'in AGENTIC_CONFIG al passo che giudica l\'esito',
                  'config.json "$RUNNER_TEMP/config.json"' in fasi_job
                  and 'AGENTIC_CONFIG="$RUNNER_TEMP/config.json"' in fasi_job)

    ci = leggi('.github', 'workflows', 'ci.yml') or ''
    checker.check('il presidio in CI prende dalla BASE tutti e tre i pezzi: script, '
                  'lettore del config e config (se li prendesse dalla PR, la PR '
                  'potrebbe accorciarsi la lista dei protetti)',
                  ci.count('git show "origin/${BASE_REF}:') >= 3
                  and 'agentic_config.py' in ci and '.agentic/config.json' in ci
                  and 'AGENTIC_CONFIG=' in ci)

    fase = leggi('.github', 'agent-templates', 'fase-N.md')
    checker.check('il template di fase rimanda al config per gli esecutori e per '
                  'il metro',
                  fase is not None and 'executors' in fase and 'metro_pattern' in fase)


def main():
    richieste = [a for a in sys.argv[1:] if not a.startswith('-')]
    for s in richieste:
        if s not in SEZIONI:
            print('sezione sconosciuta: {} (valide: {})'.format(s, ', '.join(SEZIONI)))
            return 2
    checker = Checker()
    for nome in (richieste or SEZIONI):
        {'config': check_config, 'uniq': check_uniq,
         'grep': check_grep, 'workflow': check_workflow}[nome](checker)
    return checker.riepilogo()


if __name__ == '__main__':
    sys.exit(main())
