#!/usr/bin/env python3
"""
Verifica locale del task29-0 (pipeline agentica issue -> PR).

Non e' pytest (il progetto non lo usa: vedi test_task22_0.py, test_task26_0.py):
e' uno script di controllo riproducibile con assert espliciti e sys.exit(0/1).

QUESTO FILE E' IL METRO DI MISURA DELLE FASI DI CONSEGNA 2-6 (scritto in fase 0,
prima di qualunque riga di implementazione). Ogni fase ha come criterio di
"fatto" l'exit code di una sezione di questo script, non un giudizio:

    cd pyspendless
    .venv/bin/python test/test_task29_0.py kb        # fase-2  base di conoscenza
    .venv/bin/python test/test_task29_0.py router    # fase-3  dispatcher e router
    .venv/bin/python test/test_task29_0.py security  # fase-3, resta verde dopo la fase-5
    .venv/bin/python test/test_task29_0.py phases    # fase-4  esecutore delle fasi
    .venv/bin/python test/test_task29_0.py ci        # fase-5  CI e perimetro
    .venv/bin/python test/test_task29_0.py metrics   # fase-6  osservabilita'
    .venv/bin/python test/test_task29_0.py           # tutte

Exit code 0 se tutti i controlli della selezione passano, 1 altrimenti.

Le sezioni sono indipendenti: la fase-5 puo' lavorare con 'ci' rossa e le altre
verdi. Finche' una fase non e' implementata, la sua sezione fallisce con UN
messaggio che dice cosa manca, non con uno stack trace.

Le due numerazioni (sezioni di roadmap nella specifica / fasi di consegna in
fasi/fase-N.md) NON coincidono: la mappa sta in testa a
backlog/task29-0-agentic-workflow/fasi/fase-0.md.

Niente rete e niente LLM: si verificano i file del repo e la logica pura degli
script della pipeline. Le parti che parlano con GitHub (label, secret, branch
protection) si verificano a mano, con i comandi di fasi/fase-1.md.

Questo script NON importa l'applicazione: non tocca il database, non ha bisogno
delle dipendenze di requirements.txt e non modifica niente.
"""

import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))    # pyspendless/test
PKG = os.path.dirname(HERE)                          # pyspendless/
ROOT = os.path.dirname(PKG)                          # repo
SCRIPTS = os.path.join(ROOT, '.github', 'scripts')
WORKFLOWS = os.path.join(ROOT, '.github', 'workflows')
FASI = os.path.join(ROOT, 'backlog', 'task29-0-agentic-workflow', 'fasi')

OWNER = 'tabuto'            # il solo autore autorizzato (fasi/fase-3.md)
INTRUDER = 'non-tabuto'


# ===========================================================================
# Infrastruttura
# ===========================================================================

class Checker:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.failures = []

    def check(self, description, condition, detail=''):
        if condition:
            self.passed += 1
            print('  OK   {}'.format(description))
        else:
            self.failed += 1
            self.failures.append(description)
            print('  FAIL {}{}'.format(description, ' -> {}'.format(detail) if detail else ''))

    def group(self, description, failures, total):
        """Un controllo per gruppo di casi: le 17 righe della tabella delle
        transizioni non meritano 17 righe di output, ma un fallimento deve dire
        QUALE riga."""
        if not failures:
            self.passed += 1
            print('  OK   {} ({}/{} casi)'.format(description, total, total))
            return
        self.failed += 1
        self.failures.append(description)
        print('  FAIL {} ({}/{} casi falliti)'.format(description, len(failures), total))
        for f in failures[:5]:
            print('         - {}'.format(f))
        if len(failures) > 5:
            print('         ... e altri {}'.format(len(failures) - 5))

    def missing(self, fase, cosa, errore=''):
        """La fase non e' ancora implementata: un messaggio, non venti."""
        self.failed += 1
        self.failures.append('fase-{} non implementata'.format(fase))
        print('  FAIL fase-{} non ancora implementata: {}'.format(fase, cosa))
        if errore:
            print('         {}'.format(errore))

    def note(self, message):
        """Non e' un controllo: e' un'informazione sull'ambiente. Non conta."""
        print('  --   {}'.format(message))

    def section(self, title):
        print('\n== {} =='.format(title))

    def summary(self):
        print('\n{}\n{} controlli superati, {} falliti'.format('-' * 68, self.passed, self.failed))
        if self.failures:
            print('\nFalliti:')
            for failure in self.failures:
                print('  - {}'.format(failure))
        return 0 if self.failed == 0 else 1


def path(*parts):
    return os.path.join(ROOT, *parts)


def read(*parts):
    """Il contenuto del file, o None se non esiste."""
    full = os.path.join(*parts) if os.path.isabs(parts[0]) else path(*parts)
    if not os.path.exists(full):
        return None
    with io.open(full, encoding='utf-8') as fh:
        return fh.read()


def load(name):
    """Carica .github/scripts/<name>.py senza toccare sys.path.

    Un sys.path.insert sulla cartella sbagliata e' esattamente come
    test/test_task1_3.py e' diventato rosso (ModuleNotFoundError: conf).
    Il prefisso t29_ evita di registrare in sys.modules un nome che possa
    collidere con un modulo del progetto.
    """
    script = os.path.join(SCRIPTS, name + '.py')
    if not os.path.exists(script):
        return None, '{} non esiste'.format(os.path.relpath(script, ROOT))
    try:
        spec = importlib.util.spec_from_file_location('t29_' + name, script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, None
    except Exception as exc:
        return None, '{} non si importa: {}: {}'.format(
            os.path.relpath(script, ROOT), type(exc).__name__, exc)


def frontmatter(text):
    """Le coppie chiave: valore del blocco --- in testa. Niente PyYAML: non e'
    fra le dipendenze del progetto e non si aggiunge una dipendenza per un
    test."""
    if not text or not text.startswith('---'):
        return {}
    end = text.find('\n---', 3)
    if end < 0:
        return {}
    out = {}
    for line in text[3:end].splitlines():
        if ':' in line and not line.startswith(' '):
            key, _, value = line.partition(':')
            out[key.strip()] = value.strip()
    return out


def public(mod, *names):
    """I nomi mancanti fra quelli richiesti."""
    return [n for n in names if not callable(getattr(mod, n, None))]


def git_show(ref, relpath):
    """Il contenuto di un file a un ref, o None se il ref non si risolve."""
    try:
        proc = subprocess.run(['git', 'show', '{}:{}'.format(ref, relpath)],
                              cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.decode('utf-8', 'replace')


# ===========================================================================
# Sezione kb -- la base di conoscenza (fase-2)
# ===========================================================================

AGENTI_NUOVI = ['triage', 'planner', 'tasker', 'reviewer']
SKILLS = ['classify-issue', 'write-plan', 'split-tasks', 'run-phase', 'open-pr']
ISSUE_TEMPLATES = ['bug', 'feature', 'chore']
PLAN_MARKER = re.compile(r'^<!--\s*agent:plan\s+v(?:N|\d+)\s*-->$')
HEADERS_FASE = ['**Chi**', '**Dipende da**', '**Fatto quando**',
                '**File che puoi toccare**']


def check_kb(checker):
    checker.section('kb -- base di conoscenza (fase-2)')

    if read('docs', 'agentic', 'workflow.md') is None:
        checker.missing('2', 'manca docs/agentic/workflow.md (e con esso la base '
                             'di conoscenza degli agenti)')
        return

    for name in ['workflow.md', 'architecture.md', 'definition-of-done.md']:
        text = read('docs', 'agentic', name)
        checker.check('docs/agentic/{} esiste e non e\' vuoto'.format(name),
                      text is not None and len(text.strip()) > 200,
                      'assente o troppo corto per dire qualcosa')

    dod = read('docs', 'agentic', 'definition-of-done.md') or ''
    checker.check('definition-of-done.md rimanda a CLAUDE.md invece di ricopiarlo',
                  'CLAUDE.md' in dod,
                  'due copie delle stesse regole divergono in un mese')

    # I quattro profili nuovi: frontmatter completo e name == nome del file.
    problemi = []
    for name in AGENTI_NUOVI:
        text = read('.claude', 'agents', name + '.md')
        if text is None:
            problemi.append('{}.md manca'.format(name))
            continue
        fm = frontmatter(text)
        for key in ['name', 'description', 'tools', 'model']:
            if not fm.get(key):
                problemi.append('{}.md: frontmatter senza {}'.format(name, key))
        if fm.get('name') and fm['name'] != name:
            problemi.append('{}.md: name={} non coincide col nome del file'.format(
                name, fm['name']))
    checker.group('i 4 profili nuovi hanno frontmatter completo e name = nome del file',
                  problemi, len(AGENTI_NUOVI))

    checker.check('nessun profilo ps-agent-* nuovo (gli esecutori sono ps-py e ps-ui)',
                  not [f for f in os.listdir(path('.claude', 'agents'))
                       if f.startswith('ps-agent')],
                  'i nove profili di task chiusi sono la prova di dove porta l\'abitudine')

    # I profili esistenti non si toccano: il mandato sta nel file di fase.
    for name in ['ps-py', 'ps-ui']:
        rel = '.claude/agents/{}.md'.format(name)
        corrente = read('.claude', 'agents', name + '.md')
        checker.check('{} non nomina .github (il perimetro esteso sta nel file di fase)'.format(rel),
                      corrente is not None and '.github' not in corrente,
                      'la tentazione e\' aggiungere qui "puoi lavorare in .github/scripts/"')
        base = None
        for ref in ['origin/main', 'main']:
            base = git_show(ref, rel)
            if base is not None:
                checker.check('{} identico a {}'.format(rel, ref), base == corrente,
                              'il task29 non modifica i profili durevoli')
                break
        if base is None:
            checker.note('{}: baseline git non risolvibile (ne\' origin/main ne\' main), '
                         'resta il controllo di contenuto'.format(rel))

    mancanti = [s for s in SKILLS
                if read('.claude', 'skills', s, 'SKILL.md') is None]
    checker.group('le 5 skill hanno il loro SKILL.md', mancanti, len(SKILLS))

    # Il template del piano e il marker che il router usa per ritrovarlo.
    piano = read('.github', 'agent-templates', 'plan.md')
    checker.check('.github/agent-templates/plan.md esiste', piano is not None)
    if piano:
        prima = [l.strip() for l in piano.splitlines() if l.strip()]
        checker.check('la prima riga del template del piano e\' <!-- agent:plan vN -->',
                      bool(prima) and bool(PLAN_MARKER.match(prima[0])),
                      prima[0] if prima else 'template vuoto')
        sezioni = re.findall(r'^##\s+(.+?)\s*$', piano, re.M)
        checker.check('il template del piano ha almeno 3 sezioni', len(sezioni) >= 3,
                      sezioni)
        planner = read('.claude', 'agents', 'planner.md') or ''
        divergenti = [s for s in sezioni if s not in planner]
        checker.group('ogni sezione del template e\' promessa da planner.md '
                      '(template e profilo non divergono)', divergenti, len(sezioni))

    fase_tpl = read('.github', 'agent-templates', 'fase-N.md')
    checker.check('.github/agent-templates/fase-N.md esiste', fase_tpl is not None)
    if fase_tpl:
        assenti = [h for h in HEADERS_FASE if h not in fase_tpl]
        checker.group('il template di fase ha le 4 intestazioni che run_phases.py '
                      'parsera\'', assenti, len(HEADERS_FASE))

    # I template di issue: il campo da cui il triage legge la complessita'.
    problemi = []
    for name in ISSUE_TEMPLATES:
        text = (read('.github', 'ISSUE_TEMPLATE', name + '.yml')
                or read('.github', 'ISSUE_TEMPLATE', name + '.yaml'))
        if text is None:
            problemi.append('{}.yml manca'.format(name))
        elif not re.search(r'complessit', text, re.I):
            problemi.append('{}.yml non dichiara il campo della complessita\''.format(name))
    checker.group('i 3 template di issue dichiarano il campo della complessita\'',
                  problemi, len(ISSUE_TEMPLATES))

    # runs.md nasce con la sola intestazione: le righe le appende la fase-6.
    runs = read('docs', 'agentic', 'runs.md')
    checker.check('docs/agentic/runs.md esiste', runs is not None)
    if runs:
        header = runs_header(runs)
        checker.check('runs.md ha l\'intestazione della tabella', header is not None,
                      'serve per contare le colonne nella sezione metrics')
        if header:
            attese = ['issue', 'fase', 'profilo', 'modello', 'turni', 'tentativi',
                      'escalation', 'durat', 'esito', 'run']
            riga = '|'.join(header).lower()
            assenti = [a for a in attese if a not in riga]
            checker.group('l\'intestazione di runs.md ha le 10 colonne della fase-6',
                          assenti, len(attese))


def runs_header(text):
    """Le celle della prima riga di tabella Markdown, o None."""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('|') and not re.match(r'^\|[\s:|-]+\|$', line):
            return [c.strip() for c in line.strip('|').split('|')]
    return None


# ===========================================================================
# Sezione router -- la macchina a stati (fase-3)
# ===========================================================================

# La grammatica dei comandi (fasi/fase-3.md). None = non e' un comando.
COMANDI = [
    ('/approve', ('approve', None, '')),
    ('/revise sposta il filtro in alto', ('revise', None, 'sposta il filtro in alto')),
    ('/revise F3 usa il repository', ('revise', 'F3', 'usa il repository')),
    ('/revise f3 usa il repository', ('revise', 'F3', 'usa il repository')),
    ('/revise F03 usa il repository', ('revise', 'F3', 'usa il repository')),
    ('/run F3', ('run', 'F3', '')),
    ('/model sonnet', ('model', None, 'sonnet')),
    ('/model F3 sonnet', ('model', 'F3', 'sonnet')),
    ('/edit', ('edit', None, '')),
    ('/skip-tasks', ('skip-tasks', None, '')),
    ('/retry', ('retry', None, '')),
    ('/abort', ('abort', None, '')),
    ('/fix il 404 manca', ('fix', None, 'il 404 manca')),
    ('/run', None),
    ('/boh', None),
    ('per favore /approve', None),
    ('vedi sopra\n/approve', None),
    ('```\n/approve\n```', None),
    ('> /approve', None),
    ('', None),
]

# La tabella delle transizioni (fasi/fase-3.md). Dove la spec scrive
# "agent:planning -> agent:plan-review" lo stato atteso e' il TRANSITORIO:
# lo mette il dispatcher quando lancia il job, e il job lo sostituisce.
TRANSIZIONI = [
    (None, 'label:agent:go', 'agent:triaged', 'triage'),
    ('agent:triaged', '/approve', 'agent:planning', 'piano'),
    ('agent:triaged', '/revise rifai la classificazione', 'agent:triaged', 'triage'),
    ('agent:plan-review', '/approve', 'agent:tasking', 'task'),
    ('agent:plan-review', '/revise aggiungi i rischi', 'agent:planning', 'piano'),
    ('agent:plan-review', '/edit', 'agent:plan-review', None),
    ('agent:plan-review', '/skip-tasks', 'agent:tasking', 'task'),
    ('agent:tasks-review', '/approve', 'agent:implementing', 'fasi'),
    ('agent:tasks-review', '/revise rivedi la fase 2', 'agent:tasking', 'task'),
    ('agent:implementing', 'phases:green', 'agent:pr-review', 'pr-ready'),
    ('agent:implementing', 'phases:blocked', 'agent:blocked', None),
    ('agent:implementing', '/revise F3 usa il repository', 'agent:implementing', 'fasi'),
    ('agent:implementing', '/run F3', 'agent:implementing', 'fasi'),
    # Dalla issue #23 /fix e /run da pr-review vogliono la fase: senza, il job
    # partiva, trovava tutte le fasi in `fatte`, non ne eseguiva nessuna e
    # riportava verde.
    ('agent:pr-review', '/fix F1 manca il 404', 'agent:implementing', 'fasi'),
    ('agent:pr-review', '/run F1', 'agent:implementing', 'fasi'),
    ('agent:triaged', '/abort', 'agent:aborted', None),
    ('agent:implementing', '/abort', 'agent:aborted', None),
    ('agent:pr-review', '/abort', 'agent:aborted', None),
]

# Coppie che NON sono in tabella: (None, motivo), mai un'eccezione.
NON_IN_TABELLA = [
    (None, '/approve'),
    ('agent:triaged', '/fix F1 manca il 404'),
    # /fix senza fase non e' piu' una transizione: e' un rifiuto con il motivo.
    ('agent:pr-review', '/fix manca il 404'),
    ('agent:pr-review', '/fix'),
    ('agent:pr-review', '/run'),
    ('agent:triaged', '/boh'),
    ('agent:plan-review', '/run F3'),
    ('agent:implementing', '/approve'),
    ('agent:pr-review', '/approve'),
    ('agent:aborted', '/approve'),
]

VIETATI_NEL_ROUTER = ['subprocess', 'urllib', 'requests', 'anthropic', 'claude']


def _call(fn, *args):
    try:
        return fn(*args), None
    except Exception as exc:
        return None, '{}: {}'.format(type(exc).__name__, exc)


def _coppia(res):
    """Un risultato valido di next_state e' una coppia."""
    return isinstance(res, (tuple, list)) and len(res) == 2


def _payload_commento(body, labels=('agent:blocked',), numero=7):
    """Il payload minimo di un issue_comment, come lo manda GitHub."""
    return {'action': 'created',
            'sender': {'login': OWNER},
            'comment': {'body': body},
            'issue': {'number': numero,
                      'labels': [{'name': l} for l in labels]}}


def check_router(checker):
    checker.section('router -- dispatcher e macchina a stati (fase-3)')

    mod, errore = load('agent_router')
    if mod is None:
        checker.missing('3', 'manca o non si importa .github/scripts/agent_router.py',
                        errore)
        return

    assenti = public(mod, 'parse_command', 'next_state', 'active_state')
    checker.check('agent_router.py espone parse_command, next_state, active_state',
                  not assenti, 'mancano: {}'.format(', '.join(assenti)))
    if assenti:
        return

    # 1. La grammatica dei comandi.
    problemi = []
    for testo, atteso in COMANDI:
        got, errore = _call(mod.parse_command, testo)
        etichetta = repr(testo)
        if errore:
            problemi.append('{} -> {}'.format(etichetta, errore))
        elif atteso is None:
            if got is not None:
                problemi.append('{} doveva non essere un comando, ha dato {!r}'.format(
                    etichetta, got))
        elif tuple(got or ()) != atteso:
            problemi.append('{} -> {!r}, atteso {!r}'.format(etichetta, got, atteso))
    checker.group('parse_command rispetta la grammatica (comando in prima posizione, '
                  'niente comandi in blocchi di codice o citazioni, F<k> normalizzato)',
                  problemi, len(COMANDI))

    # 2. La tabella delle transizioni.
    problemi = []
    for stato, evento, atteso, job_atteso in TRANSIZIONI:
        res, errore = _call(mod.next_state, stato, evento, OWNER)
        etichetta = '({}, {})'.format(stato, evento)
        if errore:
            problemi.append('{} -> {}'.format(etichetta, errore))
            continue
        if not _coppia(res):
            problemi.append('{} -> {!r}, attesa una coppia (stato, job)'.format(
                etichetta, res))
            continue
        nuovo, job = res[0], res[1]
        if nuovo != atteso:
            problemi.append('{} -> stato {!r}, atteso {!r}'.format(etichetta, nuovo, atteso))
        elif job_atteso is None:
            if job and job not in ('report', 'nessuno'):
                problemi.append('{} -> job {!r}, non era previsto nessun job'.format(
                    etichetta, job))
        elif job != job_atteso:
            problemi.append('{} -> job {!r}, atteso {!r}'.format(etichetta, job, job_atteso))
    checker.group('next_state rispetta la tabella delle transizioni',
                  problemi, len(TRANSIZIONI))

    # 3. Le coppie non in tabella: rifiutate con un motivo, non in silenzio.
    problemi = []
    for stato, evento in NON_IN_TABELLA:
        res, errore = _call(mod.next_state, stato, evento, OWNER)
        etichetta = '({}, {})'.format(stato, evento)
        if errore:
            problemi.append('{} ha sollevato {}'.format(etichetta, errore))
        elif not _coppia(res) or res[0] is not None:
            problemi.append('{} -> {!r}, atteso (None, motivo)'.format(etichetta, res))
        elif not (isinstance(res[1], str) and res[1].strip()):
            problemi.append('{} rifiutata senza motivo'.format(etichetta))
    checker.group('ogni coppia non in tabella da\' (None, motivo) senza eccezioni',
                  problemi, len(NON_IN_TABELLA))

    # 4. La guardia sull'autore vale prima di tutte le altre righe, label compresa.
    problemi = []
    for stato, evento, _atteso, _job in TRANSIZIONI:
        res, errore = _call(mod.next_state, stato, evento, INTRUDER)
        etichetta = '({}, {})'.format(stato, evento)
        if errore:
            problemi.append('{} ha sollevato {}'.format(etichetta, errore))
        elif not _coppia(res) or res[0] is not None:
            problemi.append('{} con autore {} -> {!r}'.format(etichetta, INTRUDER, res))
    checker.group('con un autore diverso da {} nessun evento passa, '
                  'nemmeno la label agent:go'.format(OWNER),
                  problemi, len(TRANSIZIONI))

    # 5. /retry da agent:blocked non viene rifiutato: lo stato di ripartenza lo
    #    ricava il job, il router non lo conosce dalla sola firma.
    res, errore = _call(mod.next_state, 'agent:blocked', '/retry', OWNER)
    checker.check('/retry in agent:blocked non viene rifiutato',
                  not errore and _coppia(res) and res[0] is not None, errore or res)

    # 5b. /retry riporta al passo da cui si era bloccati, e il triage e' uno di
    #     quei passi: e' morto sulla issue #7 lasciandola su agent:triaged
    #     senza commento. La coppia (stato, job) deve combaciare, altrimenti e'
    #     rifiutata: un punto di ripartenza incoerente non si interpreta.
    RIPARTENZE = [('agent:triaged triage', 'triage'),
                  ('agent:planning piano', 'piano'),
                  ('agent:tasking task', 'task'),
                  ('agent:implementing fasi', 'fasi')]
    problemi = []
    for ripartenza, job in RIPARTENZE:
        out, errore = _call(mod.route, 'issue_comment', _payload_commento('/retry'),
                            None, ripartenza)
        if errore or not isinstance(out, dict):
            problemi.append('{}: {}'.format(ripartenza, errore))
        elif out.get('azione') != 'avvia' or out.get('job') != job:
            problemi.append('{} -> azione={} job={}'.format(
                ripartenza, out.get('azione'), out.get('job')))
    checker.group('/retry riparte da ognuno dei 4 passi che possono morire',
                  problemi, len(RIPARTENZE))
    problemi = []
    for ripartenza in ('agent:planning triage', 'agent:triaged fasi', '', 'spazzatura'):
        out, errore = _call(mod.route, 'issue_comment', _payload_commento('/retry'),
                            None, ripartenza)
        if errore or not isinstance(out, dict) or out.get('azione') != 'rifiuto':
            problemi.append('{!r} non rifiutato'.format(ripartenza))
    checker.group('/retry rifiuta un punto di ripartenza incoerente o assente',
                  problemi, 4)

    # 6. Un solo stato agent:* per volta.
    got, errore = _call(mod.active_state, ['bug', 'agent:triaged'])
    checker.check('active_state trova lo stato fra le label',
                  not errore and got == 'agent:triaged', errore or got)
    got, errore = _call(mod.active_state, ['bug', 'enhancement'])
    checker.check('active_state senza label agent:* da\' None',
                  not errore and got is None, errore or got)
    got, errore = _call(mod.active_state, ['agent:triaged', 'bug', 'agent:implementing'])
    rifiutato = bool(errore) or not isinstance(got, str)
    detta = '{} {}'.format(errore or '', got or '')
    checker.check('con due label agent:* active_state rifiuta e nomina entrambe '
                  '(non prende la prima)',
                  rifiutato and 'triaged' in detta and 'implementing' in detta,
                  errore or got)

    # 7. Nessuna transizione dipende da un modello: lo si verifica sul sorgente.
    sorgente = read(os.path.join(SCRIPTS, 'agent_router.py')) or ''
    trovati = [v for v in VIETATI_NEL_ROUTER
               if re.search(r'\b{}\b'.format(v), sorgente, re.I)]
    checker.check('il router non nomina {} (la transizione la decide il codice, '
                  'non l\'LLM)'.format('/'.join(VIETATI_NEL_ROUTER)),
                  not trovati, 'trovati: {}'.format(', '.join(trovati)))
    checker.check('il router conosce il marker <!-- agent:plan vN --> '
                  '(ritrova il proprio commento fra i tuoi)',
                  re.search(r'agent:plan\s+v', sorgente) is not None,
                  'agent:plan-review non conta: e\' il nome di uno stato')


# ===========================================================================
# Sezione security -- i workflow (fase-3, resta verde dopo la fase-5)
# ===========================================================================

CREDENZIALI = [
    r'sk-ant-[A-Za-z0-9_\-]{8,}',
    r'\bsk-[A-Za-z0-9]{16,}',
    r'\bghp_[A-Za-z0-9]{16,}',
    r'\bgho_[A-Za-z0-9]{16,}',
    r'(?i)oauth[_-]?token\s*[:=]\s*[\'"]?[A-Za-z0-9_\-]{16,}',
]
CHIAVE_SEGRETA = re.compile(
    r'^\s*-?\s*[\w.\-]*(?:token|api[_-]?key|secret|password)[\w.\-]*\s*:\s*(\S.*)$',
    re.I | re.M)


def workflow_files():
    """Tutti i workflow tranne deploy.yml, disabilitato (CLAUDE.md)."""
    if not os.path.isdir(WORKFLOWS):
        return []
    return sorted(f for f in os.listdir(WORKFLOWS)
                  if f.endswith(('.yml', '.yaml')) and f != 'deploy.yml')


def claude_invocations(text):
    """I segmenti che invocano il modello, uno per invocazione."""
    out = []
    for m in re.finditer(r'claude\s+(?:-p\b|--print\b)', text):
        resto = text[m.end():]
        fine = re.search(r'\n\s*-\s', resto)
        out.append(text[m.start():m.end() + (fine.start() if fine else 400)])
    if 'claude-code-action' in text:
        out.append(text)
    return out


def jobs_blocks(text):
    """I blocchi di primo livello di un workflow, come (nome, corpo).

    Spezza sulle chiavi a due spazi di indentazione, che in un workflow sono i
    job. Prende anche qualche chiave di `on:` e di `permissions:` globale, e va
    bene: chi la usa cerca una stringa che la' non c'e'. Serve perche' il metro
    gira col solo interprete di sistema, senza PyYAML.
    """
    return re.findall(r'^  ([A-Za-z][\w-]*):\n(.*?)(?=^  [A-Za-z][\w-]*:|\Z)',
                      text, re.M | re.S)


def check_security(checker):
    checker.section('security -- vincoli sui workflow (fase-3, resta verde dopo la fase-5)')

    files = workflow_files()
    if not files:
        checker.missing('3', 'in .github/workflows/ non c\'e\' nessun workflow '
                             'oltre a deploy.yml (manca agent.yml)')
        return

    checker.note('workflow sotto esame: {} (deploy.yml escluso: disabilitato)'.format(
        ', '.join(files)))

    for name in files:
        text = read(os.path.join(WORKFLOWS, name)) or ''
        etichetta = '.github/workflows/{}'.format(name)

        # Dalla issue #15 il nome dell'owner non sta piu' nel workflow: il
        # confronto e' con github.repository_owner, che GitHub conosce da se'
        # (un file non si puo' leggere prima del checkout), e la lista completa
        # degli autorizzati sta in owners nel config, dove la legge il router.
        # Il controllo che conta resta lo stesso: la guardia c'e' su ogni job,
        # perche' la label e' un ingresso quanto i commenti.
        checker.check('{}: guardia sull\'autore, senza nomi scritti a mano'.format(etichetta),
                      'github.event.sender.login' in text
                      and 'github.repository_owner' in text
                      and OWNER not in text,
                      'la label e\' l\'ingresso principale, non solo i commenti')
        checker.check('{}: permissions esplicito e mai write-all'.format(etichetta),
                      re.search(r'^\s*permissions:', text, re.M) is not None
                      and 'write-all' not in text)
        # L'unita' di lavoro non e' la stessa per tutti i workflow, e pretendere
        # la parola "issue" da chi non muove una issue costringe a scrivere una
        # chiave falsa per far passare un controllo. agent.yml muove lo stato di
        # una issue e deve nominarla; ci.yml lavora su una PR e nomina quella.
        conc = re.search(r'^\s*concurrency:(.*?)(?=\n\S|\Z)', text, re.M | re.S)
        gruppo = conc.group(1) if conc else ''
        if name == 'agent.yml':
            unita, chiave_giusta = 'la issue', 'issue' in gruppo
        else:
            unita = 'la PR (o il ref)'
            chiave_giusta = re.search(
                r'pull_request\.number|github\.event\.number|github\.ref|github\.head_ref',
                gruppo) is not None
        checker.check('{}: concurrency con {} nella chiave'.format(etichetta, unita),
                      conc is not None and chiave_giusta,
                      'due run sulla stessa unita\' di lavoro non si pestano')
        checker.check('{}: timeout-minutes'.format(etichetta),
                      re.search(r'^\s*timeout-minutes:\s*\d+', text, re.M) is not None,
                      'un run che si incarta non brucia la quota')
        checker.check('{}: nessun pull_request_target'.format(etichetta),
                      'pull_request_target' not in text,
                      'darebbe i segreti a codice di terzi')

        # claude-code-action chiede a GitHub un token OIDC prima di fare
        # qualunque cosa: senza id-token: write il job muore con "Could not
        # fetch an OIDC token" DOPO che route ha mosso la label, e la issue
        # resta in uno stato che dice "fatto" su un passo mai eseguito. E' il
        # difetto che ha fermato il primo pilota sulla issue #7, e il metro non
        # lo vedeva perche' guardava che permissions ci fosse, non cosa dicesse.
        con_action = [(n, c) for n, c in jobs_blocks(text)
                      if 'anthropics/claude-code-action' in c]
        if con_action:
            senza = [n for n, c in con_action
                     if re.search(r'^\s*id-token:\s*write\s*$', c, re.M) is None]
            checker.group('{}: i job che usano claude-code-action chiedono '
                          'id-token: write'.format(etichetta),
                          senza, len(con_action))
            # route muove la label PRIMA che il job parta: un job che muore in
            # silenzio lascia la issue in uno stato che dice "fatto" su un
            # passo mai eseguito. Ogni job che lancia un modello deve dire cosa
            # fa quando fallisce, e portare la issue in agent:blocked.
            muti = [n for n, c in con_action
                    if 'if: failure()' not in c or 'agent:blocked' not in c]
            checker.group('{}: ogni job con un modello si dichiara rotto in '
                          'agent:blocked se fallisce'.format(etichetta),
                          muti, len(con_action))
            # `gh issue view` da solo NON stampa i commenti. Il triage ci
            # scrive le sue domande, l'utente le risposte, e il piano e' un
            # commento: un job che legge la issue senza --comments pianifica su
            # una issue a cui sembra che nessuno abbia risposto, e lo fa in
            # silenzio. Verificato a mano: gh issue view 7 -> 0 occorrenze del
            # triage, gh issue view 7 --comments -> 1.
            leggono = [(n, c) for n, c in con_action if 'gh issue view' in c]
            ciechi = [n for n, c in leggono if '--comments' not in c]
            if leggono:
                checker.group('{}: chi legge la issue la legge con --comments'.format(
                    etichetta), ciechi, len(leggono))

        invocazioni = claude_invocations(text)
        if invocazioni:
            senza = [i for i, seg in enumerate(invocazioni, 1)
                     if '--max-turns' not in seg or '--allowedTools' not in seg]
            checker.group('{}: ogni invocazione di claude passa --max-turns e '
                          '--allowedTools'.format(etichetta),
                          ['invocazione {}'.format(i) for i in senza],
                          len(invocazioni))

        trovate = []
        for pattern in CREDENZIALI:
            trovate.extend(m.group(0)[:12] + '...' for m in re.finditer(pattern, text))
        for m in CHIAVE_SEGRETA.finditer(text):
            valore = m.group(1).strip()
            chiave = m.group(0).split(':')[0].strip().lstrip('- ').lower()
            # id-token e' uno scope di permissions, non una credenziale: il suo
            # valore e' write/read/none. Senza questa eccezione il controllo
            # boccia il permesso che claude-code-action richiede, e la via
            # breve per tornare verdi sarebbe togliere il permesso invece di
            # correggere il controllo.
            if chiave == 'id-token' and valore in ('write', 'read', 'none'):
                continue
            if '${{' not in valore and valore not in ('inherit', '{}'):
                trovate.append(m.group(0).strip()[:60])
        checker.check('{}: nessuna credenziale in chiaro (solo secrets.*)'.format(etichetta),
                      not trovate, trovate[:3])

        # Un job che chiama gh senza checkout non e' dentro un repo git, e gh
        # muore con "fatal: not a git repository". E' successo a pr-ready al
        # primo pilota, DOPO che le fasi erano verdi: il lavoro era fatto e il
        # passo che porta la PR a ready e' morto sulla riga piu' banale.
        # Il checkout va bene, -R <repo> va bene: quello che non va bene e'
        # nessuno dei due.
        orfane = []
        for nome_job, corpo in jobs_blocks(text):
            if 'actions/checkout' in corpo:
                continue
            for riga in corpo.splitlines():
                if re.search(r'\bgh\s+(pr|issue|api|run)\b', riga) and '-R' not in riga:
                    orfane.append('{}: {}'.format(nome_job, riga.strip()[:58]))
        checker.check('{}: nessun job chiama gh senza checkout e senza -R'.format(etichetta),
                      not orfane, orfane[:3])


# ===========================================================================
# Sezione phases -- l'esecutore delle fasi (fase-4)
# ===========================================================================

REGRESSIONE = ['test_task19_0.py', 'test_task22_0.py', 'test_task23_0.py',
               'test_task26_0.py']

INTESTAZIONE_INCOMPLETA = u"""# Fase 9 - prova

**Chi**: subagent **`ps-py`**.
**Dipende da**: Fase 3.
**File che puoi toccare**: `.github/scripts/niente.py`.
"""

# Il metro che l'utente scrive al gate: "Chi" e' l'agente principale, che non
# ha profilo in .claude/agents/ e non e' eseguibile da run_phases.py.
FASE_ZERO = u"""# Fase 0 - Metro di misura

**Chi**: agente principale
**Dipende da**: niente
**Fatto quando**: cd pyspendless && .venv/bin/python test/test_gh10.py
**File che puoi toccare**: `pyspendless/test/test_gh10.py` - **Nient'altro**
"""


def check_phases(checker):
    checker.section('phases -- esecutore delle fasi (fase-4)')

    mod, errore = load('run_phases')
    if mod is None:
        checker.missing('4', 'manca o non si importa .github/scripts/run_phases.py',
                        errore)
        return

    assenti = public(mod, 'parse_phase', 'order_phases', 'check_perimeter',
                     'next_attempt', 'commit_message', 'should_run')
    checker.check('run_phases.py espone parse_phase, order_phases, check_perimeter, '
                  'next_attempt, commit_message, should_run',
                  not assenti, 'mancano: {}'.format(', '.join(assenti)))
    if assenti:
        return

    # 1. Leggere un file di fase vero, quello di questo stesso task.
    got, errore = _call(mod.parse_phase, os.path.join(FASI, 'fase-3.md'))
    if errore or not isinstance(got, dict):
        checker.check('parse_phase legge fasi/fase-3.md', False, errore or got)
    else:
        checker.check('parse_phase: k = 3', got.get('k') == 3, got.get('k'))
        checker.check('parse_phase: chi = ps-py (dal campo Chi)',
                      got.get('chi') == 'ps-py', got.get('chi'))
        checker.check('parse_phase: modello = haiku (dal frontmatter del profilo, '
                      'non dall\'intestazione -- decisione D2)',
                      got.get('modello') == 'haiku', got.get('modello'))
        checker.check('parse_phase: dipende_da = [F0, F2] estratto dalla prosa',
                      sorted(got.get('dipende_da') or []) == ['F0', 'F2'],
                      got.get('dipende_da'))
        checker.check('parse_phase: fatto_quando non vuoto',
                      bool((got.get('fatto_quando') or '').strip()))
        perimetro = got.get('perimetro') or []
        checker.check('parse_phase: perimetro = i 2 file di fase-3.md',
                      sorted(perimetro) == ['.github/scripts/agent_router.py',
                                            '.github/workflows/agent.yml'],
                      perimetro)

    got, errore = _call(mod.parse_phase, os.path.join(FASI, 'fase-1.md'))
    if errore or not isinstance(got, dict):
        checker.check('parse_phase legge fasi/fase-1.md (nessuna dipendenza, '
                      'nessun file)', False, errore or got)
    else:
        checker.check('parse_phase: "niente" in Dipende da -> nessuna dipendenza',
                      got.get('dipende_da') == [], got.get('dipende_da'))

    # 2. Intestazione incompleta: errore che nomina il campo mancante.
    tmp = tempfile.mkdtemp(prefix='t29_')
    incompleta = os.path.join(tmp, 'fase-9.md')
    with io.open(incompleta, 'w', encoding='utf-8') as fh:
        fh.write(INTESTAZIONE_INCOMPLETA)
    got, errore = _call(mod.parse_phase, incompleta)
    checker.check('un\'intestazione senza "Fatto quando" solleva un errore che nomina '
                  'il campo mancante (mai un default silenzioso)',
                  bool(errore) and 'fatto quando' in errore.lower(),
                  errore or got)
    os.remove(incompleta)
    os.rmdir(tmp)

    # 3. Ordinamento topologico.
    catena = [{'k': 3, 'dipende_da': ['F2']},
              {'k': 1, 'dipende_da': []},
              {'k': 2, 'dipende_da': ['F1']}]
    got, errore = _call(mod.order_phases, catena)
    checker.check('order_phases ordina una catena F1 -> F2 -> F3',
                  not errore and [p['k'] for p in got or []] == [1, 2, 3],
                  errore or got)
    indipendenti = [{'k': 2, 'dipende_da': []}, {'k': 1, 'dipende_da': []}]
    got, errore = _call(mod.order_phases, indipendenti)
    checker.check('order_phases su fasi indipendenti e\' deterministico (per numero)',
                  not errore and [p['k'] for p in got or []] == [1, 2],
                  errore or got)
    ciclo = [{'k': 1, 'dipende_da': ['F2']}, {'k': 2, 'dipende_da': ['F1']}]
    got, errore = _call(mod.order_phases, ciclo)
    checker.check('un ciclo e\' un errore che nomina le fasi coinvolte, non un loop',
                  bool(errore) and 'F1' in errore and 'F2' in errore,
                  errore or got)

    # 4. Il perimetro. Due livelli, non uno: quello che un file di fase puo'
    #    concedere (e' il caso di .github/ in fase-3 e fase-5) e quello che
    #    nessuno puo' concedere -- il metro, la specifica approvata, CLAUDE.md.
    #    Chi e' misurato non tiene il metro, nemmeno con un permesso scritto.
    permessi = ['.github/scripts/agent_router.py', '.github/workflows/agent.yml']
    metro = 'pyspendless/test/test_task29_0.py'
    spec = 'backlog/task29-0-agentic-workflow/task29-spec.md'
    casi = [
        (permessi, ['.github/scripts/agent_router.py'], False),
        (permessi, ['.github/workflows/agent.yml'], False),   # concesso dal file di fase
        (permessi, ['.github/scripts/helper.py'], True),      # nuovo != autorizzato
        (permessi, ['pyspendless/app.py'], True),
        (permessi, ['docs/agentic/workflow.md'], True),
        (permessi, [metro], True),
        (permessi, ['CLAUDE.md'], True),
        (permessi + [metro], [metro], True),                  # nemmeno se dichiarato
        (permessi + ['CLAUDE.md'], ['CLAUDE.md'], True),
        (permessi + [spec], [spec], True),
    ]
    problemi = []
    for permessi_caso, modificati, atteso_fuori in casi:
        got, errore = _call(mod.check_perimeter, permessi_caso, modificati)
        etichetta = modificati[0]
        if modificati[0] in permessi_caso:
            etichetta += ' (dichiarato)'
        if errore:
            problemi.append('{} -> {}'.format(etichetta, errore))
            continue
        fuori = bool(got)
        if fuori != atteso_fuori:
            problemi.append('{} -> fuori perimetro={}, atteso {}'.format(
                etichetta, fuori, atteso_fuori))
    checker.group('check_perimeter accetta solo i file dichiarati, e rifiuta il metro, '
                  'la specifica e CLAUDE.md anche se dichiarati', problemi, len(casi))

    # 5. L'escalation: due tentativi col modello del profilo, uno con sonnet, stop.
    attesi = ['haiku', 'haiku', 'sonnet', 'blocked', 'blocked']
    problemi = []
    for tentativo, atteso in enumerate(attesi, 1):
        got, errore = _call(mod.next_attempt, 'haiku', tentativo)
        if errore or got != atteso:
            problemi.append('tentativo {} -> {!r}, atteso {!r}'.format(
                tentativo, errore or got, atteso))
    checker.group('next_attempt da\' haiku, haiku, sonnet, blocked (contatore per fase)',
                  problemi, len(attesi))
    got, errore = _call(mod.next_attempt, 'sonnet', 3)
    checker.check('con un profilo gia\' su sonnet non c\'e\' una seconda escalation',
                  not errore and got in ('sonnet', 'blocked'), errore or got)

    # 6. Il messaggio di commit.
    got, errore = _call(mod.commit_message, 42, 3, 'il router')
    checker.check('commit_message da\' [#42][F3] il router',
                  not errore and isinstance(got, str)
                  and re.match(r'^\[#42\]\[F3\]\s+il router', got),
                  errore or got)

    # 7. Idempotenza: una fase chiusa si salta, salvo /run o /revise espliciti.
    problemi = []
    for k, fatte, forzata, atteso in [(3, ['F1', 'F2'], False, True),
                                      (2, ['F1', 'F2'], False, False),
                                      (2, ['F1', 'F2'], True, True)]:
        got, errore = _call(mod.should_run, k, fatte, forzata)
        if errore or bool(got) != atteso:
            problemi.append('should_run({}, {}, forced={}) -> {!r}, atteso {}'.format(
                k, fatte, forzata, errore or got, atteso))
    checker.group('should_run salta le fasi gia\' chiuse e riesegue solo su richiesta '
                  'esplicita', problemi, 3)

    # 8. Le regressioni di CLAUDE.md, e test_task1_3.py che non ne fa parte.
    #    Si guarda l'elenco esposto dal modulo, non il sorgente: un commento che
    #    spiega perche' test_task1_3.py e' escluso e' corretto, e un controllo
    #    testuale lo boccerebbe.
    # Dalla issue #15 l'elenco non vive qui ma in `regression` del config, e le
    # voci sono COMANDI, non nomi di file: il modulo non deve piu' sapere con
    # quale interprete e da quale cartella si esegue una suite. Il controllo
    # cambia forma e non sostanza: le quattro suite di CLAUDE.md devono esserci
    # tutte, nominate dentro i comandi.
    elenchi = [v for v in vars(mod).values()
               if isinstance(v, (list, tuple)) and v
               and all(isinstance(x, str) for x in v)
               and any('test_task19_0.py' in x for x in v)]
    checker.check('run_phases.py espone le regressioni, prese dal config',
                  bool(elenchi),
                  'serve una sequenza a livello di modulo con i comandi di regression')
    if elenchi:
        suite = elenchi[0]
        unito = '\n'.join(suite)
        assenti = [s for s in REGRESSIONE if s not in unito]
        checker.group('le regressioni coprono le 4 suite di CLAUDE.md',
                      assenti, len(REGRESSIONE))
        checker.check('sono comandi eseguibili, non nomi di file (un nome obbliga il '
                      'codice a sapere com\'e\' fatto il progetto)',
                      all(' ' in x for x in suite), list(suite)[:1])
        checker.check('test_task1_3.py non c\'e\' (e\' gia\' rosso e non e\' '
                      'colpa di chi se lo trova davanti)',
                      'test_task1_3' not in unito, list(suite))
    sorgente = read(os.path.join(SCRIPTS, 'run_phases.py')) or ''
    checker.check('il perimetro si verifica con git diff --name-only, non con git status '
                  '(i file non tracciati vanno contati)',
                  'diff' in sorgente and '--name-only' in sorgente)

    # 9. La cartella delle fasi si RISOLVE dal numero della issue, non si cerca.
    #    Il glob su backlog/task*-0-*/fasi pretendeva di trovarne una sola: in
    #    questo repo ne trova una per task chiuso, e il job moriva prima della
    #    prima fase. Il numero della issue, invece, la pipeline lo ha sempre.
    carica = getattr(mod, '_carica_fasi', None)
    checker.check('run_phases.py ha _carica_fasi', carica is not None)
    if carica is not None:
        esito, errore = _call(carica, 99999)
        messaggio = str(errore or '')
        checker.check('_carica_fasi risolve issue/gh-<n>/fasi dal numero della issue',
                      'issue/gh-99999/fasi' in messaggio.replace(os.sep, '/'),
                      messaggio or esito)

    # 10. Il metro (F0) sta nel grafo ma non lo esegue il job. Il gate chiede
    #     all'utente di scrivere issue/gh-<n>/fasi/fase-0.md, il cui "Chi" e'
    #     l'agente principale: parse_phase gli lascia chi=None, e il controllo
    #     "profilo eseguibile" dentro il ciclo faceva morire il job alla PRIMA
    #     iterazione, prima di qualunque fase vera. Togliere fase-0 dal glob
    #     non e' la soluzione: fase-1 dipende da F0, e senza F0 nel grafo
    #     order_phases si rifiuta - ed e' giusto, perche' un'implementazione
    #     senza metro non deve partire.
    tmp0 = tempfile.mkdtemp(prefix='t29_f0_')
    f0 = os.path.join(tmp0, 'fase-0.md')
    with io.open(f0, 'w', encoding='utf-8') as fh:
        fh.write(FASE_ZERO)
    got, errore = _call(mod.parse_phase, f0)
    checker.check('parse_phase: un fase-0.md con "Chi: agente principale" resta '
                  'senza profilo (il metro non si delega)',
                  not errore and isinstance(got, dict)
                  and got.get('chi') is None and got.get('modello') is None,
                  errore or got)
    os.remove(f0)
    os.rmdir(tmp0)

    trovato = re.search(r'^def esegui\(.*?(?=^def )', sorgente, re.M | re.S)
    corpo = trovato.group(0) if trovato else ''
    checker.check('c\'e\' il corpo di esegui() da ispezionare', bool(corpo))
    if corpo:
        salto = re.search(r"\['k'\]\s*==\s*0", corpo)
        guardia = corpo.find('profilo eseguibile')
        checker.check('esegui() salta F0 PRIMA di pretendere un profilo eseguibile: '
                      'il metro del gate non deve fermare il job alla prima fase',
                      salto is not None and guardia != -1 and salto.start() < guardia,
                      'salto={} guardia={}'.format(salto and salto.start(), guardia))
    checker.check('il glob di _carica_fasi prende anche fase-0.md',
                  "'fase-*.md'" in sorgente,
                  'senza F0 nel grafo, "Dipende da: Fase 0" di fase-1 non risolve')
    orfano = [{'k': 1, 'dipende_da': ['F0']}]
    got, errore = _call(mod.order_phases, orfano)
    checker.check('senza fase-0.md il job non parte: order_phases nomina F0 '
                  'mancante (nessun metro, nessuna esecuzione)',
                  bool(errore) and 'F0' in str(errore),
                  errore or got)

    # 9. Il job che chiama esegui deve preparare il database, non solo nominarlo.
    #    _verifica rigira le quattro regressioni dopo OGNI fase, e
    #    test_task19_0.py legge il database invece di crearselo: senza seme la
    #    verifica fallisce per assenza di dati, l'escalation brucia i tre
    #    tentativi e la issue finisce in agent:blocked per un difetto che non e'
    #    dell'agente. Il controllo gemello su ci.yml sta nella sezione 'ci': li
    #    ho scritti in due fasi diverse, e questo mancava.
    agent = read('.github', 'workflows', 'agent.yml') or ''
    blocco = re.search(r'^  fasi:.*?(?=^  \w[\w-]*:|\Z)', agent, re.M | re.S)
    fasi_job = blocco.group(0) if blocco else ''
    checker.check('agent.yml ha un job fasi da ispezionare', bool(fasi_job))
    # Dalla issue #15 questi tre fatti non stanno piu' nel workflow ma nel
    # comando `setup` del config, che il job invoca e basta. Si controllano
    # dove sono finiti: il workflow deve chiamare il setup prima di eseguire, e
    # il setup deve fare le tre cose nell'ordine giusto.
    setup_sh = read('.agentic', 'setup.sh') or ''
    if fasi_job:
        posto_setup = fasi_job.find('agentic_config.py get setup')
        posto_esegui = fasi_job.find('run_phases.py esegui')
        checker.check('il job fasi prepara l\'ambiente prima di eseguire le fasi, '
                      'chiedendo il comando al config',
                      posto_setup != -1 and posto_esegui != -1
                      and posto_setup < posto_esegui,
                      'senza ambiente ogni fase e\' rossa per un difetto non suo')
        checker.check('il workflow non sa piu\' come si prepara questo progetto '
                      '(niente venv ne\' pip ne\' seme scritti nel job)',
                      'python3 -m venv' not in fasi_job
                      and 'pip install' not in fasi_job
                      and 'seed_ci_db' not in fasi_job)
    checker.check('il setup prepara un database usa-e-getta via DATABASE_URL',
                  'DATABASE_URL' in setup_sh,
                  'le regressioni di _verifica non devono toccare il DB di .env')
    posto_seme = setup_sh.find('seed_ci_db')
    posto_venv = setup_sh.find('-m venv')
    checker.check('il setup semina il database, e lo fa dopo aver creato il venv',
                  posto_seme != -1 and posto_venv != -1 and posto_venv < posto_seme,
                  'senza seme ogni fase e\' rossa su test_task19_0.py')
    # Qui il venv del progetto SI: il setup lo crea e ci installa le
    # dipendenze. In ci.yml no, e la sezione 'ci' controlla l'opposto.
    checker.check('il seme gira con l\'interprete del venv, dove stanno le dipendenze',
                  re.search(r'\.venv/bin/python\s+\.agentic/seed_ci_db\.py',
                            setup_sh) is not None,
                  'con python3 di sistema e\' ModuleNotFoundError: sqlalchemy')

    # 11. Il commit di una fase verde va sul branch SUBITO. Senza push il
    #     lavoro nasce sul runner e muore con lui, mentre lo stato lo registra
    #     fra le fasi "fatte": la pipeline dice fatto e il codice non esiste da
    #     nessuna parte. E' quello che e' successo al primo pilota reale, sulla
    #     issue #10: F1 verde al primo tentativo con haiku, app.py intatto sul
    #     branch, label agent:pr-review su una PR vuota.
    #
    #     Subito dopo ogni fase e non alla fine di tutte: se la terza di cinque
    #     si rompe, il lavoro delle prime due deve essere gia' al sicuro.
    chiamate = []

    def _git_finto(*args):
        chiamate.append(args)
        return ['agent/10-version-python'] if args and args[0] == 'rev-parse' else []

    vero_git = mod._git
    mod._git = _git_finto
    try:
        _, errore_commit = _call(mod._commit, 10, {'k': 1, 'titolo': 'prova'},
                                 ['pyspendless/app.py'])
        con_file = [' '.join(c) for c in chiamate]
        del chiamate[:]
        _call(mod._commit, 10, {'k': 1, 'titolo': 'prova'}, [])
        senza_file = [' '.join(c) for c in chiamate]
    finally:
        mod._git = vero_git

    checker.check('_commit non solleva con i finti git', not errore_commit,
                  errore_commit)
    i_commit = next((i for i, s in enumerate(con_file) if ' commit ' in ' ' + s + ' '), -1)
    i_push = next((i for i, s in enumerate(con_file) if s.startswith('push')), -1)
    checker.check('il commit di una fase verde si pusha, e dopo il commit: senza '
                  'push il lavoro muore col runner mentre lo stato lo registra '
                  'come fatto',
                  i_commit != -1 and i_push != -1 and i_push > i_commit,
                  ' | '.join(con_file) or 'nessuna chiamata a git')
    checker.check('il push nomina il branch della issue, non un HEAD al buio',
                  i_push != -1
                  and 'refs/heads/agent/10-version-python' in con_file[i_push],
                  con_file[i_push] if i_push != -1 else 'nessun push')
    checker.check('senza file modificati non si committa e non si pusha',
                  senza_file == [], senza_file)

    # 12. Il punto di ripartenza anche per i guasti di PREPARAZIONE. Sono i
    #     piu' ripetibili che ci sono - metro mancante, albero sporco, branch
    #     assente: l'utente corregge la causa e riprova - ed erano gli unici a
    #     non registrarlo, perche' le tre chiamate stavano fuori dal try.
    #     Risultato: /retry rifiutato con "non c'e' un punto di ripartenza",
    #     cioe' inutilizzabile proprio nei casi per cui esiste.
    salvati = []

    def _carica_che_fallisce(issue):
        raise RuntimeError('manca issue/gh-{}/fasi'.format(issue))

    sostituti = {'_controlla_albero': lambda: None,
                 '_vai_al_branch': lambda issue: None,
                 '_carica_fasi': _carica_che_fallisce,
                 'load_state': lambda issue: {'fatte': [], 'fasi': {}},
                 'save_state': lambda issue, fondi: salvati.append(fondi)}
    originali = dict((nome, getattr(mod, nome)) for nome in sostituti)
    for nome, finta in sostituti.items():
        setattr(mod, nome, finta)
    try:
        _, errore_esegui = _call(mod.esegui, 10)
    finally:
        for nome, vera in originali.items():
            setattr(mod, nome, vera)
    checker.check('un guasto nella preparazione resta un errore (non si ingoia)',
                  bool(errore_esegui), errore_esegui)
    checker.check('un guasto nella preparazione registra il punto di ripartenza: '
                  'senza, /retry non ha da dove ripartire',
                  any(d.get('stato') == 'agent:implementing' and d.get('job') == 'fasi'
                      for d in salvati),
                  salvati or 'save_state non e\' stato chiamato')


# ===========================================================================
# Sezione ci -- la CI della PR e i path protetti (fase-5)
# ===========================================================================

CODEOWNERS_PATHS = ['pyspendless/test/', 'backlog/', '.github/workflows/',
                    'CLAUDE.md', 'docs/agentic/']

# (percorso, bloccato dal perimetro di una fase, bloccato dal checker in CI).
# Le prime sette righe sono protette SEMPRE; .github/ e docs/agentic/ sono
# concedibili da un file di fase ma la CI li blocca comunque - asimmetria voluta.
PRESIDI = [
    ('pyspendless/test/test_task1_3.py',                True,  True),
    ('pyspendless/test/test_task29_0.py',               True,  True),
    ('pyspendless/test/test_gh12.py',                   True,  True),
    # Non un test, ma cio' su cui gira: i 116 casi di test_task26_0.py, il
    # cui totale atteso viene dalla fixture stessa. Svuotandola la suite dice
    # "OK (0/0 casi)" nove volte. Percio' si protegge pyspendless/test/ per
    # prefisso, come il commento del checker dichiarava gia' di fare.
    ('pyspendless/test/fixtures/labels_cases.json',     True,  True),
    ('pyspendless/test/aiuti_condivisi.py',             True,  True),
    ('backlog/task29-0-agentic-workflow/task29-spec.md', True,  True),
    ('backlog/task1-3-prova/task1-spec.md',             True,  True),
    ('issue/gh-12/spec.md',                             True,  True),
    ('CLAUDE.md',                                       True,  True),
    ('pyspendless/app.py',                              False, False),
    ('issue/gh-12/fasi/fase-1.md',                      False, False),
    ('.github/workflows/ci.yml',                        False, True),
    ('docs/agentic/workflow.md',                        False, True),
    ('docs/agentic/runs.md',                            False, False),
]

PROTETTI = [
    (['pyspendless/app.py'], False),
    (['pyspendless/repository.py', 'pyspendless/templates/ps-base.html'], False),
    (['pyspendless/test/test_task29_0.py'], True),
    (['backlog/task29-0-agentic-workflow/task29-spec.md'], True),
    (['issue/gh-12/spec.md'], True),            # lo spec approvato al gate
    (['pyspendless/test/test_gh12.py'], True),  # il metro del lavoro in corso
    (['pyspendless/test/fixtures/labels_cases.json'], True),  # i dati del metro
    (['issue/gh-12/fasi/fase-1.md'], False),    # il mandato si puo' chiarire
    (['.github/workflows/agent.yml'], True),
    (['.github/workflows/ci.yml'], True),
    (['CLAUDE.md'], True),
    (['docs/agentic/workflow.md'], True),
    (['docs/agentic/runs.md'], False),            # l'unica eccezione documentata
]


def check_ci(checker):
    checker.section('ci -- CI della PR e path protetti (fase-5)')

    ci = read('.github', 'workflows', 'ci.yml')
    if ci is None:
        checker.missing('5', 'manca .github/workflows/ci.yml')
        return

    checker.check('ci.yml scatta sulle PR verso main',
                  re.search(r'pull_request', ci) is not None
                  and re.search(r'^\s*-\s*main\s*$', ci, re.M) is not None,
                  'main, non master')
    checker.check('ci.yml non usa pytest (il progetto non lo usa)',
                  'pytest' not in ci)
    checker.check('ci.yml non usa ruff (nessun linter nel progetto)',
                  'ruff' not in ci)
    assenti = [s for s in REGRESSIONE if s not in ci]
    checker.group('ci.yml esegue le 4 suite di regressione di CLAUDE.md',
                  assenti, len(REGRESSIONE))
    # Il nome del branch e' la sorgente che conta: su un evento pull_request il
    # checkout e' il merge con la base, quindi una PR dell'agente che tocca solo
    # codice non mostra nessuna cartella nel diff e il metro non girerebbe.
    deriva_dal_branch = [l for l in ci.splitlines() if 'test_gh' in l and 'agent/' in l]
    checker.check('ci.yml ricava il metro dal nome del branch agent/<n>-<slug>',
                  '${{ github.head_ref }}' in ci and bool(deriva_dal_branch),
                  'dalla sola cartella toccata il metro di una PR di codice non gira')
    checker.check('ci.yml esegue anche il metro dei task scritti a mano',
                  'backlog/task' in ci and 'test_task' in ci,
                  'test_taskN_0.py per le PR che toccano backlog/taskN-0-*')

    # La derivazione si verifica ESEGUENDOLA, non cercando stringhe in ci.yml:
    # una stringa la trovi anche quando la riga fa un'altra cosa, ed e' gia'
    # successo (il controllo sul branch trovava head_ref nel job protetti).
    # Si estrae il blocco { ... } | sort -u e si esegue con HEAD_REF e
    # MODIFICATI dati a mano: niente git, niente rete, niente runner.
    blocco = re.search(r'\n(\s*\{\n.*?\}\s*\|\s*sort -u)', ci, re.S)
    checker.check('in ci.yml c\'e\' il blocco che deriva i metri da eseguire',
                  blocco is not None)
    if blocco is not None:
        # (branch, file toccati, metri attesi)
        CASI_METRO = [
            ('agent/10-version-python', ['pyspendless/app.py'],
             ['pyspendless/test/test_gh10.py']),
            ('fix/qualcosa', ['issue/gh-7/spec.md'],
             ['pyspendless/test/test_gh7.py']),
            ('fix/qualcosa', ['backlog/task26-0-labels/task26-spec.md'],
             ['pyspendless/test/test_task26_0.py']),
            # Le due sorgenti nuove: se la PR tocca un metro, quello E' il metro
            # da eseguire. Senza di queste, una PR che corregge test_task29_0.py
            # esce verde senza averlo mai eseguito - compresa quella che ha
            # introdotto questo controllo.
            ('fix/qualcosa', ['pyspendless/test/test_task29_0.py'],
             ['pyspendless/test/test_task29_0.py']),
            ('fix/qualcosa', ['pyspendless/test/test_gh9.py'],
             ['pyspendless/test/test_gh9.py']),
            # Un file sotto test/ che non e' un metro non inventa un metro.
            ('fix/qualcosa', ['pyspendless/test/fixtures/labels_cases.json'], []),
            ('fix/qualcosa', ['pyspendless/app.py', 'README.md'], []),
        ]
        problemi = []
        for head_ref, modificati, atteso in CASI_METRO:
            ambiente = dict(os.environ, HEAD_REF=head_ref,
                            MODIFICATI='\n'.join(modificati))
            try:
                uscita = subprocess.check_output(
                    ['bash', '-c', blocco.group(1)], env=ambiente,
                    stderr=subprocess.STDOUT).decode('utf-8', 'replace')
            except Exception as exc:                 # noqa: BLE001 - e' il dato
                problemi.append('{}: {}'.format(head_ref, exc))
                continue
            got = uscita.split()
            if got != atteso:
                problemi.append('{} + {} -> {}, atteso {}'.format(
                    head_ref, modificati, got, atteso))
        checker.group('la derivazione del metro, eseguita: nome del branch, '
                      'cartella della issue, task a mano, e il file di metro '
                      'toccato dalla PR', problemi, len(CASI_METRO))
    # 3.10 e non 3.9: il venv del progetto e il virtualenv del server
    # PythonAnywhere sono entrambi 3.10.12, verificati il 2026-12-10. La riga
    # di CLAUDE.md che dice 3.9.6 e' vecchia, ed e' quella che ha fatto nascere
    # questo controllo sbagliato.
    checker.check('ci.yml usa l\'interprete del progetto e del server (3.10)',
                  re.search(r"python-version:\s*'?3\.10'?", ci) is not None,
                  'su 3.10+ passerebbero annotazioni che in produzione si rompono')
    checker.check('ci.yml non usa .venv/bin/python (il venv non e\' nel repo)',
                  '.venv' not in ci,
                  'e\' l\'errore che rende rosso il primo run')
    # test_task19_0.py non usa SQLite in-memory: fa un _fake_login sul database
    # locale. Senza un database seminato la suite e' rossa in CI per assenza di
    # dati, e sembra un guasto del codice.
    checker.check('ci.yml prepara un database usa-e-getta via DATABASE_URL',
                  'DATABASE_URL' in ci,
                  'test_task19_0.py cerca il DB locale, e in CI non c\'e\'')
    checker.check('ci.yml semina il database prima delle suite',
                  'seed_ci_db' in ci and
                  ci.index('seed_ci_db') < ci.index('test_task19_0.py')
                  if 'seed_ci_db' in ci and 'test_task19_0.py' in ci else False,
                  'il seme va prima, e deve includere una RecurrentMovement')
    # Dalla issue #15 il seme sta in .agentic/, con il config e il setup: e'
    # codice DI PROGETTO (sa le tabelle e i dati di pyspendless), non codice
    # della pipeline. Tenerlo fra gli script della pipeline era l'unico motivo
    # per cui il grep dei riferimenti al progetto aveva bisogno di un'eccezione.
    checker.check('.agentic/seed_ci_db.py esiste ed e\' idempotente',
                  'RecurrentMovement' in (read('.agentic', 'seed_ci_db.py') or ''),
                  'senza una ricorrente il contratto DOM del task19-0 non passa')
    checker.check('il seme non sta piu\' fra gli script della pipeline',
                  not os.path.exists(os.path.join(SCRIPTS, 'seed_ci_db.py')))

    owners = read('CODEOWNERS') or read('.github', 'CODEOWNERS') or ''
    checker.check('CODEOWNERS esiste', bool(owners.strip()))
    if owners.strip():
        problemi = []
        for frammento in CODEOWNERS_PATHS:
            righe = [l for l in owners.splitlines()
                     if frammento in l and not l.strip().startswith('#')]
            if not righe:
                problemi.append('{} non coperto'.format(frammento))
            elif not any('@' + OWNER in l for l in righe):
                problemi.append('{} coperto senza @{}'.format(frammento, OWNER))
        checker.group('CODEOWNERS copre i path protetti con @{}'.format(OWNER),
                      problemi, len(CODEOWNERS_PATHS))

    mod, errore = load('check_protected_paths')
    if mod is None:
        checker.check('.github/scripts/check_protected_paths.py si carica', False, errore)
        return
    assenti = public(mod, 'protected_violations')
    checker.check('check_protected_paths.py espone protected_violations',
                  not assenti, 'mancano: {}'.format(', '.join(assenti)))
    if assenti:
        return

    problemi = []
    for modificati, atteso in PROTETTI:
        got, errore = _call(mod.protected_violations, modificati)
        if errore:
            problemi.append('{} -> {}'.format(modificati[0], errore))
        elif bool(got) != atteso:
            problemi.append('{} -> violazione={}, atteso {}'.format(
                modificati[0], bool(got), atteso))
    checker.group('protected_violations blocca i path protetti e lascia passare '
                  'docs/agentic/runs.md', problemi, len(PROTETTI))

    sorgente = read(os.path.join(SCRIPTS, 'check_protected_paths.py')) or ''
    checker.check('l\'eccezione su runs.md e\' dichiarata esplicitamente, non e\' un '
                  'effetto di un prefisso mal scritto',
                  'runs.md' in sorgente)

    # I due presidi devono dire la stessa cosa su cio' che e' protetto SEMPRE
    # (il metro, il contratto approvato, CLAUDE.md) e cose diverse su cio' che
    # un file di fase puo' concedere (.github/, docs/agentic/): e' il perimetro
    # a due livelli. Non possono condividere il codice - la CI legge il checker
    # dal branch di base con git show, quindi deve restare autonomo - percio'
    # l'allineamento lo tiene questa tabella.
    #
    # Il disaccordo che l'ha fatta nascere: il checker guardava
    # test_task\d+_0\.py e il perimetro test_task\d+_\d+\.py, quindi
    # test_task1_3.py era intoccabile per una fase e libero per la CI.
    rp, errore_rp = load('run_phases')
    if rp is None:
        checker.check('run_phases.py si carica (serve a confrontare i presidi)',
                      False, errore_rp)
    else:
        problemi = []
        for percorso, atteso_perimetro, atteso_ci in PRESIDI:
            per = bool(rp.check_perimeter([percorso], [percorso]))
            cci = bool(mod.protected_violations([percorso]))
            if (per, cci) != (atteso_perimetro, atteso_ci):
                problemi.append('{}: perimetro={} ci={} (atteso {}, {})'.format(
                    percorso, per, cci, atteso_perimetro, atteso_ci))
        checker.group('perimetro e checker della CI concordano su cos\'e\' il metro',
                      problemi, len(PRESIDI))

    # La protezione agisce per FASE, non sul diff intero della PR. Ogni commit
    # di fase porta la fase nel soggetto (run_phases.commit_message), quindi la
    # CI puo' giudicare commit per commit: all'esecutore nessun path protetto
    # mai, a chi non esegue (il tasker che CREA issue/gh-<n>/spec.md, l'utente
    # che scrive il metro al gate) l'aggiunta si' e la modifica no.
    #
    # Senza questa distinzione il presidio boccia la pipeline per i file che la
    # pipeline deve creare: verificato sul diff reale della PR #14 della issue
    # 10, dove issue/gh-10/spec.md risultava violazione.
    assenti = public(mod, 'is_phase_commit', 'judge_commit', 'parse_stream',
                     'stream_violations')
    checker.check('check_protected_paths.py espone is_phase_commit, judge_commit, '
                  'parse_stream e stream_violations',
                  not assenti, 'mancano: {}'.format(', '.join(assenti)))
    if not assenti and rp is not None:
        # L'allineamento col produttore del soggetto: se qualcuno cambia il
        # prefisso di commit_message, il presidio si spegnerebbe in silenzio.
        # Qui si vede, perche' il soggetto NON e' scritto a mano.
        soggetto_fase = rp.commit_message(10, 1, 'titolo della fase')
        checker.check('is_phase_commit riconosce il soggetto che scrive '
                      'run_phases.commit_message',
                      mod.is_phase_commit(soggetto_fase) is True, soggetto_fase)
        checker.check('il commit del tasker non e\' un commit di fase',
                      mod.is_phase_commit('gh-10: spec, fase 1 e voce MB-015')
                      is False)

        # (commit di fase?, riga 'STATUS\tpath', deve essere violazione)
        CASI = [
            (True,  'A\tpyspendless/test/test_gh10.py',     True),
            (True,  'A\tissue/gh-10/spec.md',               True),
            (True,  'M\tpyspendless/app.py',                False),
            (True,  'M\tissue/gh-10/fasi/fase-1.md',        False),
            (False, 'A\tissue/gh-10/spec.md',               False),
            (False, 'M\tissue/gh-10/spec.md',               True),
            (False, 'D\tissue/gh-10/spec.md',               True),
            (False, 'A\tpyspendless/test/test_gh10.py',     False),
            (False, 'M\tpyspendless/test/test_gh10.py',     True),
            (False, 'A\tpyspendless/test/test_task26_0.py', True),
            (False, 'A\t.github/workflows/nuovo.yml',       True),
            (False, 'A\tCLAUDE.md',                         True),
            # Riga senza stato: si giudica come modifica, non come aggiunta.
            # Un input che non si capisce non deve diventare un permesso.
            (False, 'pyspendless/test/test_gh10.py',         True),
        ]
        problemi = []
        for fase, riga, atteso in CASI:
            soggetto = soggetto_fase if fase else 'gh-10: niente fasi qui'
            got, errore = _call(mod.judge_commit, soggetto, [riga])
            if errore:
                problemi.append('{!r} -> {}'.format(riga, errore))
            elif bool(got) != atteso:
                problemi.append('fase={} {!r} -> violazione={}, atteso {}'.format(
                    fase, riga, bool(got), atteso))
        checker.group('judge_commit: all\'esecutore niente, al gate l\'aggiunta, '
                      'a nessuno la modifica', problemi, len(CASI))

        # Il flusso e' quello di: git log --format='commit %H %s' --name-status
        flusso = ['commit aaa111 ' + soggetto_fase,
                  '',
                  'M\tpyspendless/app.py',
                  'M\twiki/Home.md',
                  'commit bbb222 gh-10: spec, fase 1 e voce MB-015',
                  '',
                  'A\tissue/gh-10/spec.md',
                  'A\tissue/gh-10/fasi/fase-1.md',
                  'M\tbacklog/00-task-minor-bugfix.md']
        got, errore = _call(mod.parse_stream, flusso)
        checker.check('parse_stream separa i commit e tiene soggetto e file',
                      not errore and [(c[0], len(c[2])) for c in got or []]
                      == [('aaa111', 2), ('bbb222', 3)],
                      errore or got)
        got, errore = _call(mod.stream_violations, flusso)
        checker.check('il flusso reale della pipeline non ha violazioni: la fase '
                      'tocca app.py e il wiki, il tasker CREA spec e fasi',
                      not errore and got == [], errore or got)
        sporco = ['commit aaa111 ' + soggetto_fase, '',
                  'M\tpyspendless/test/test_gh10.py']
        got, errore = _call(mod.stream_violations, sporco)
        checker.check('una fase che riscrive il metro e\' una violazione che nomina '
                      'il commit e il file',
                      not errore and len(got or []) == 1
                      and got[0][0] == 'aaa111'
                      and got[0][2] == ['pyspendless/test/test_gh10.py'],
                      errore or got)

    # Il passo della CI deve passare i commit, non il diff appiattito: con un
    # diff unico la distinzione per fase non esiste piu'.
    passo = re.search(r'- name: Path protetti.*?(?=\n      - name:|\Z)', ci, re.S)
    passo = passo.group(0) if passo else ''
    checker.check('c\'e\' il passo "Path protetti" da ispezionare', bool(passo))
    if passo:
        checker.check('il passo passa i commit uno per uno (git log --name-status '
                      'col soggetto), non il diff appiattito',
                      'git log' in passo and '--name-status' in passo
                      and '%s' in passo,
                      'senza il soggetto non si sa quale commit e\' di una fase')
        checker.check('lo script si prende ancora dal branch di base con git show '
                      '(una PR non deve poter modificare il proprio controllo)',
                      'git show' in passo and 'BASE_REF' in passo)


# ===========================================================================
# Sezione metrics -- osservabilita' (fase-6)
# ===========================================================================

CAMPI_RECORD = ['issue', 'fase', 'profilo', 'modello', 'turni', 'tentativi',
                'escalation', 'durata_s', 'esito', 'run']


def check_metrics(checker):
    checker.section('metrics -- osservabilita\' (fase-6)')

    mod, errore = load('metrics')
    if mod is None:
        checker.missing('6', 'manca o non si importa .github/scripts/metrics.py', errore)
        return

    assenti = public(mod, 'build_record', 'to_table_row', 'aggregate')
    checker.check('metrics.py espone build_record, to_table_row, aggregate',
                  not assenti, 'mancano: {}'.format(', '.join(assenti)))
    if assenti:
        return

    # Il modello e' quello usato davvero, non quello del profilo: dopo
    # un'escalation sono diversi, ed e' il caso che si vuole misurare.
    rec, errore = _call(mod.build_record, 42, 'F3', 'ps-py', 'sonnet', 9, 3, True,
                        312, 'ok', '18273645')
    if errore or not isinstance(rec, dict):
        checker.check('build_record produce un record', False, errore or rec)
        return
    checker.check('il record ha esattamente i 10 campi della fase-6 (niente testo '
                  'della issue, del piano o dell\'agente)',
                  sorted(rec.keys()) == sorted(CAMPI_RECORD),
                  sorted(rec.keys()))
    checker.check('modello = quello usato davvero (sonnet), non quello del profilo',
                  rec.get('modello') == 'sonnet', rec.get('modello'))
    checker.check('tentativi e\' 1-based per fase', rec.get('tentativi') == 3,
                  rec.get('tentativi'))

    riga, errore = _call(mod.to_table_row, rec)
    checker.check('to_table_row produce una riga di tabella Markdown',
                  not errore and isinstance(riga, str) and riga.strip().startswith('|'),
                  errore or riga)
    runs = read('docs', 'agentic', 'runs.md')
    header = runs_header(runs) if runs else None
    if header is None:
        checker.check('runs.md ha un\'intestazione con cui confrontare le colonne',
                      False, 'docs/agentic/runs.md manca o non ha la tabella (fase-2)')
    elif isinstance(riga, str):
        celle = [c.strip() for c in riga.strip().strip('|').split('|')]
        checker.check('la riga ha le stesse colonne dell\'intestazione di runs.md '
                      '({} celle)'.format(len(header)),
                      len(celle) == len(header),
                      '{} celle contro {}'.format(len(celle), len(header)))

    records = [
        dict(zip(CAMPI_RECORD, [42, 'F2', 'ps-py', 'haiku', 5, 1, False, 100, 'ok', '1'])),
        dict(zip(CAMPI_RECORD, [42, 'F3', 'ps-py', 'haiku', 7, 2, False, 200, 'fail', '2'])),
        dict(zip(CAMPI_RECORD, [42, 'F3', 'ps-py', 'sonnet', 9, 3, True, 300, 'ok', '3'])),
    ]
    agg, errore = _call(mod.aggregate, records)
    if errore or not isinstance(agg, dict):
        checker.check('aggregate produce le due viste', False, errore or agg)
        return
    checker.check('aggregate risponde a due domande e solo due: per_fase e per_modello',
                  sorted(agg.keys()) == ['per_fase', 'per_modello'], sorted(agg.keys()))
    fase = (agg.get('per_fase') or {}).get('F3') or {}
    checker.check('per_fase[F3]: turni 16, tentativi 5, escalation 1',
                  fase.get('turni') == 16 and fase.get('tentativi') == 5
                  and fase.get('escalation') == 1, fase)
    haiku = (agg.get('per_modello') or {}).get('haiku') or {}
    sonnet = (agg.get('per_modello') or {}).get('sonnet') or {}
    checker.check('per_modello[haiku]: turni 12, chiuse 1, fallite 1',
                  haiku.get('turni') == 12 and haiku.get('chiuse') == 1
                  and haiku.get('fallite') == 1, haiku)
    checker.check('per_modello[sonnet]: turni 9, chiuse 1, fallite 0',
                  sonnet.get('turni') == 9 and sonnet.get('chiuse') == 1
                  and sonnet.get('fallite') == 0, sonnet)

    sorgente = read(os.path.join(SCRIPTS, 'metrics.py')) or ''
    checker.check('niente grafici e niente percentuali: righe e totali '
                  '(i grafici sono materiale da caso studio)',
                  not re.search(r'\b(chart|plot|matplotlib|percent)\b', sorgente, re.I))


# ===========================================================================

SECTIONS = {
    'kb': check_kb,
    'router': check_router,
    'security': check_security,
    'phases': check_phases,
    'ci': check_ci,
    'metrics': check_metrics,
}


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith('-')] or list(SECTIONS)
    unknown = [w for w in wanted if w not in SECTIONS]
    if unknown:
        print('Sezioni sconosciute: {}. Disponibili: {}'.format(
            ', '.join(unknown), ', '.join(SECTIONS)))
        sys.exit(2)

    checker = Checker()
    for name in wanted:
        SECTIONS[name](checker)
    sys.exit(checker.summary())


if __name__ == '__main__':
    main()
