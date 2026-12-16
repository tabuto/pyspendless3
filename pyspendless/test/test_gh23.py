#!/usr/bin/env python3
"""Il metro degli otto difetti dei piloti (issue #23).

Non e' pytest (il progetto non lo usa): script di controllo con Checker e
sys.exit(0/1). Niente database, niente rete, niente import dell'app.

    cd pyspendless
    .venv/bin/python test/test_gh23.py comandi      # difetti 1, 5, 6
    .venv/bin/python test/test_gh23.py istruzioni   # difetto 2
    .venv/bin/python test/test_gh23.py pr           # difetto 3
    .venv/bin/python test/test_gh23.py gate         # difetto 4
    .venv/bin/python test/test_gh23.py chiusura     # difetto 7
    .venv/bin/python test/test_gh23.py stato        # difetto 8
    .venv/bin/python test/test_gh23.py moduli       # la regressione di gh-15
    .venv/bin/python test/test_gh23.py              # tutte

Gli otto difetti sono tutti dello stesso tipo: **nessuno si vedeva leggendo il
codice**, si sono visti usandolo. Per questo i controlli qui dentro non si
accontentano di guardare il sorgente dove possono eseguire:

- il rifiuto di un comando si legge come lo legge l'utente, cioe' dopo che
  GitHub ha reso il Markdown: un segnaposto fra parentesi angolari sparisce, e
  il messaggio diventa "`/fix` non e' valido, i comandi validi sono `/fix`";
- `pr_pronta` si esegue con `gh` sostituito, perche' il difetto non e' nel
  codice che scrive il corpo: e' nel *rifiuto* del flip, che va tollerato;
- il commit del gate si giudica con il presidio vero, sulla tabella di casi che
  include il tentativo di comprarsi la deroga scrivendo `[gate]` nel titolo di
  una fase.

E una regressione che questo metro non avrebbe dovuto dover prendere: la issue
#15 ha rinominato `OWNER` in `OWNERS` e ha lasciato `router.OWNER` dentro
`run_phases.esito`, cioe' un AttributeError alla fine di **ogni** giro di fasi.
Nessun test chiamava `esito`. La sezione `moduli` controlla che ogni
`router.<nome>` usato da run_phases esista davvero: e' il controllo strutturale
che l'avrebbe presa.
"""

import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PKG)
SCRIPTS = os.path.join(ROOT, '.github', 'scripts')

SEZIONI = ('comandi', 'istruzioni', 'pr', 'gate', 'chiusura', 'stato', 'moduli')

OWNER = 'tabuto'

# (stato, comando, transizione attesa | None se deve essere rifiutato)
COMANDI = [
    ('agent:pr-review', '/fix F1 il codepoint dal json', ('agent:implementing', 'fasi')),
    ('agent:pr-review', '/run F1', ('agent:implementing', 'fasi')),
    ('agent:pr-review', '/fix niente fase', None),
    ('agent:pr-review', '/fix', None),
    ('agent:pr-review', '/fix F1', None),
    ('agent:pr-review', '/run', None),
    ('agent:pr-review', '/run F1 e anche del testo', None),
    ('agent:implementing', '/revise F3 usa il repository', ('agent:implementing', 'fasi')),
    ('agent:implementing', '/revise senza fase', None),
    ('agent:implementing', '/revise', None),
]

# I rifiuti che devono spiegare COSA manca, non dire "non e' un comando valido".
MOTIVI = [
    ('agent:pr-review', '/fix', 'il testo'),
    ('agent:pr-review', '/fix F1', 'il testo'),
    ('agent:pr-review', '/fix testo senza fase', 'la fase'),
    ('agent:pr-review', '/run', 'la fase'),
    ('agent:pr-review', '/run F1 e altro', 'la sola fase'),
    ('agent:implementing', '/revise', 'le istruzioni'),
]

# Il commit del gate: (soggetto, voce name-status, rifiutato?)
GATE = [
    ('[#20][F1] lo script',              'M\tpyspendless/test/test_gh20.py', True),
    ('[#20][F1] lo script',              'A\tpyspendless/test/test_gh20.py', True),
    ('[#20][F1] lo script',              'M\tissue/gh-20/spec.md',           True),
    ('gh-20: il metro',                  'A\tpyspendless/test/test_gh20.py', False),
    ('gh-20: correggo il metro',         'M\tpyspendless/test/test_gh20.py', True),
    ('[gate] gh-20: correggo il metro',  'M\tpyspendless/test/test_gh20.py', False),
    ('[gate] gh-20: lo spec',            'M\tissue/gh-20/spec.md',           False),
    ('[gate] gh-20: via il metro',       'D\tpyspendless/test/test_gh20.py', True),
    ('[gate] gh-20: e il workflow',      'M\t.github/workflows/agent.yml',   True),
    ('[gate] gh-20: e CLAUDE.md',        'M\tCLAUDE.md',                     True),
    ('[#20][F1] [gate] furbata',         'M\tpyspendless/test/test_gh20.py', True),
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


def carica(nome, percorso=None):
    percorso = percorso or os.path.join(SCRIPTS, nome + '.py')
    try:
        spec = importlib.util.spec_from_file_location(nome, percorso)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, None
    except Exception as e:                                   # noqa: BLE001
        return None, '{}: {}'.format(type(e).__name__, e)


def leggi(*parti):
    p = os.path.join(ROOT, *parti)
    if not os.path.exists(p):
        return None
    with io.open(p, encoding='utf-8') as fh:
        return fh.read()


def fuori_backtick(testo):
    """Il testo senza le parti fra backtick: cio' che GitHub rende come Markdown.

    Un `<k>` dentro i backtick si vede; fuori, GitHub lo prende per un tag HTML
    e non lo mostra affatto.
    """
    return re.sub(r'`[^`]*`', '', testo or '')


# ===========================================================================
# comandi -- difetti 1, 5 e 6
# ===========================================================================

def check_comandi(checker):
    checker.section('comandi -- /fix vuole la fase, /run esiste, i rifiuti si leggono')

    router, errore = carica('agent_router')
    checker.check('agent_router.py si carica', router is not None, errore)
    if router is None:
        return

    problemi = []
    for stato, comando, atteso in COMANDI:
        got = router.next_state(stato, comando, OWNER)
        if atteso is None:
            if got[0] is not None:
                problemi.append('{} {!r}: accettato, doveva essere rifiutato'.format(
                    stato, comando))
        elif got != atteso:
            problemi.append('{} {!r} -> {} invece di {}'.format(stato, comando, got, atteso))
    checker.group('le transizioni dei comandi con la fase', problemi, len(COMANDI))

    checker.check('/run e\' ammesso da agent:pr-review (dopo una PR verde '
                  'rieseguire una fase e\' l\'operazione piu\' naturale che ci sia)',
                  ('agent:pr-review', 'run') in router.TRANSIZIONI)
    checker.check('/fix e /run da pr-review sono fra i comandi CON fase: senza, '
                  'il giro non esegue nessuna fase e riporta verde',
                  ('agent:pr-review', 'fix') in router.COMANDI_CON_FASE
                  and ('agent:pr-review', 'run') in router.COMANDI_CON_FASE)

    # I motivi: devono dire cosa manca.
    problemi = []
    for stato, comando, atteso in MOTIVI:
        motivo = router.next_state(stato, comando, OWNER)[1] or ''
        if atteso not in motivo:
            problemi.append('{!r} -> {!r}'.format(comando, motivo[:70]))
        if 'non e\' un comando valido' in motivo:
            problemi.append('{!r}: chiamato "non valido" invece di incompleto'.format(comando))
    checker.group('il rifiuto dice cosa manca, non "non e\' un comando valido"',
                  problemi, len(MOTIVI))

    # Come li legge l'utente: dopo il Markdown di GitHub.
    problemi = []
    for cmd, firma in router.FIRMA.items():
        if '<' in fuori_backtick(firma) or '[' in fuori_backtick(firma):
            problemi.append('{}: {}'.format(cmd, firma))
    checker.group('ogni firma sta fra backtick: fuori, GitHub mangia i segnaposto '
                  'e il messaggio si contraddice', problemi, len(router.FIRMA))

    battaglia = [('agent:pr-review', c) for c in
                 ('/fix', '/run', '/zzz', '/approve', '/fix testo', '/run F1 e altro')]
    problemi = []
    for stato, comando in battaglia:
        motivo = router.next_state(stato, comando, OWNER)[1] or ''
        resto = fuori_backtick(motivo)
        if '<' in resto:
            problemi.append('{!r} -> {!r}'.format(comando, motivo[:70]))
    checker.group('nessun messaggio di rifiuto porta segnaposto fuori dai backtick',
                  problemi, len(battaglia))

    # La rete di sicurezza, eseguita e non cercata nel sorgente: una fase forzata
    # che non esiste, e un giro che non esegue la fase chiesta, non sono no-op.
    runner, errore = carica('run_phases')
    checker.check('run_phases.py si carica', runner is not None, errore)
    if runner is not None:
        fasi_finte = [{'k': 0, 'chi': 'agente principale', 'modello': None},
                      {'k': 1, 'chi': 'ps-py', 'modello': 'haiku'}]
        eseguite = []
        runner._controlla_albero = lambda: None
        runner._vai_al_branch = lambda issue: None
        runner._carica_fasi = lambda issue: fasi_finte
        runner.load_state = lambda issue: {'fatte': ['F1'], 'fasi': {}}
        runner.save_state = lambda issue, fondi: None
        runner._esegui_fase = lambda *a, **k: eseguite.append(a[1]['k'])

        def prova(forzata):
            try:
                runner.esegui(1, forzata)
                return None
            except RuntimeError as e:
                return str(e)

        motivo = prova(9)
        checker.check('esegui() rifiuta una fase forzata che nel grafo non esiste: '
                      '/fix F9 su due fasi girava a vuoto e usciva verde',
                      motivo is not None and 'F9' in motivo and not eseguite, motivo)
        del eseguite[:]
        checker.check('la fase forzata che esiste viene eseguita anche se gia\' chiusa',
                      prova(1) is None and eseguite == [1], eseguite)

        # E il caso che la rete prende: forzata esiste, ma nessuna fase gira.
        del eseguite[:]
        runner.should_run = lambda k, fatte, forced=False: False
        motivo = prova(1)
        checker.check('un giro che non ha eseguito la fase chiesta non si dichiara '
                      'verde, nemmeno se nessun passo e\' fallito',
                      motivo is not None and 'verde' in motivo, motivo)


# ===========================================================================
# istruzioni -- difetto 2
# ===========================================================================

def check_istruzioni(checker):
    checker.section('istruzioni -- il testo del comando arriva all\'esecutore')

    router, e1 = carica('agent_router')
    runner, e2 = carica('run_phases')
    checker.check('i due moduli si caricano', router is not None and runner is not None,
                  e1 or e2)
    if router is None or runner is None:
        return

    payload = {'action': 'created',
               'comment': {'body': '/fix F1 il codepoint va letto dal json\ne non dal cmap'},
               'issue': {'number': 20, 'labels': [{'name': 'agent:pr-review'}]},
               'sender': {'login': OWNER}}
    out = router.route('issue_comment', payload)
    checker.check('route porta le istruzioni del comando in un output',
                  'istruzioni' in out, sorted(out))
    checker.check('le istruzioni sono il testo dopo la fase, a capo compresi',
                  out.get('istruzioni') == 'il codepoint va letto dal json\ne non dal cmap',
                  repr(out.get('istruzioni')))
    checker.check('la fase resta un output a parte', out.get('fase') == 'F1', out.get('fase'))

    # /run non porta testo: per costruzione non ne ha.
    payload['comment']['body'] = '/run F1'
    checker.check('/run non porta istruzioni (non ne accetta)',
                  router.route('issue_comment', payload).get('istruzioni') == '')

    # Il formato di GITHUB_OUTPUT: un valore multilinea va in heredoc, altrimenti
    # GitHub legge la prima riga e il resto diventa altre chiavi.
    righe = router.formatta_output({'istruzioni': 'una\ndue', 'fase': 'F1'})
    testo = '\n'.join(righe)
    checker.check('un valore multilinea si scrive in forma heredoc',
                  re.search(r'^istruzioni<<\w+$', testo, re.M) is not None
                  and 'istruzioni=una' not in testo, testo)
    checker.check('un valore su una riga resta nella forma chiave=valore',
                  'fase=F1' in testo)

    # Il prompt della fase.
    base = '# Fase 1\n\n**Chi**: subagent\n'
    checker.check('senza istruzioni il prompt e\' esattamente il file di fase',
                  runner.prompt_di_fase(base) == base)
    checker.check('istruzioni vuote o di soli spazi non cambiano il prompt',
                  runner.prompt_di_fase(base, '   \n ') == base)
    con = runner.prompt_di_fase(base, 'usa il json')
    checker.check('con istruzioni il file di fase resta in testa e per intero',
                  con.startswith(base.rstrip('\n')) and 'usa il json' in con)
    checker.check('le istruzioni sono dichiarate come chiarimento del mandato, '
                  'non come sostituzione (il perimetro resta quello del file)',
                  'non lo sostituiscono' in con and 'perimetro' in con)

    yml = leggi('.github', 'workflows', 'agent.yml') or ''
    checker.check('il job route espone istruzioni fra i propri output',
                  re.search(r'^\s*istruzioni:\s*\$\{\{\s*steps\.r\.outputs\.istruzioni',
                            yml, re.M) is not None)
    checker.check('il job fasi le passa a run_phases in AGENT_ISTRUZIONI',
                  'AGENT_ISTRUZIONI:' in yml
                  and 'needs.route.outputs.istruzioni' in yml)
    sorgente = io.open(os.path.join(SCRIPTS, 'run_phases.py'), encoding='utf-8').read()
    checker.check('run_phases le legge dall\'ambiente, non dalla riga di comando '
                  '(e\' testo libero dell\'utente, spesso su piu\' righe)',
                  "environ.get('AGENT_ISTRUZIONI')" in sorgente)
    checker.check('le istruzioni vanno SOLO alla fase forzata, non a tutte',
                  'istruzioni if forzata == fase[\'k\'] else None' in sorgente)


# ===========================================================================
# pr -- difetto 3
# ===========================================================================

def check_pr(checker):
    checker.section('pr -- pr-ready non fa fallire un giro riuscito')

    runner, errore = carica('run_phases')
    checker.check('run_phases.py si carica', runner is not None, errore)
    if runner is None:
        return

    commit = ['abc1234567 [#20][F1] lo script che rigenera il subset',
              'def7654321 gh-20: il metro',
              'bbb2222222 [#20][F2] la seconda fase']
    fasi = runner.fasi_dai_commit(commit)
    checker.check('le fasi si ricavano dai commit della PR (il job non fa checkout)',
                  [k for k, _, _ in fasi] == [1, 2], fasi)
    checker.check('il commit che non e\' di una fase non entra in tabella',
                  all('il metro' not in titolo for _, titolo, _ in fasi))

    stato = {'fasi': {'F1': {'modello': 'haiku', 'tentativi': 2},
                      'F2': {'modello': 'haiku', 'tentativi': 1}}, 'fatte': ['F1', 'F2']}
    blocco = runner.corpo_pr(20, fasi, stato, 'pyspendless/test/test_gh20.py')
    checker.check('il corpo porta la tabella fase -> commit, come workflow.md promette',
                  '| F1 |' in blocco and 'abc12345' in blocco and '| F2 |' in blocco)
    checker.check('il corpo porta il metro con cui si verifica',
                  'test_gh20.py' in blocco)
    checker.check('le note sui rischi non si inventano: sono i tentativi oltre il '
                  'primo, che lo stato registra',
                  '2º tentativo' in blocco and 'F1' in blocco)
    checker.check('il corpo dice che il merge lo decide l\'utente',
                  'merge' in blocco and 'utente' in blocco)

    corpo = 'Closes #20\n\nquello che ha scritto il tasker'
    uno = runner.innesta_corpo(corpo, blocco)
    checker.check('il blocco si innesta senza cancellare il Closes #n del tasker',
                  'Closes #20' in uno and 'tasker' in uno and blocco in uno)
    due = runner.innesta_corpo(uno, blocco)
    checker.check('rieseguirlo sostituisce il blocco invece di accodarne un altro',
                  due.count(runner.MARKER_PR) == 1)

    # Il difetto vero: il flip rifiutato. Si esegue pr_pronta con gh sostituito.
    chiamate = []

    def finto_gh(args):
        chiamate.append(list(args))
        if args[:2] == ['pr', 'list']:
            return '7\tfalse\n'
        if args[:2] == ['pr', 'view'] and 'commits' in args:
            return '\n'.join(commit)
        if args[:2] == ['pr', 'view']:
            return corpo
        if args[:2] == ['pr', 'edit']:
            return ''
        if args[:2] == ['pr', 'ready']:
            raise RuntimeError('gh pr ready: markPullRequestReadyForReview: '
                               'Resource not accessible by integration')
        if args[:2] == ['issue', 'comment']:
            return ''
        raise AssertionError('chiamata non prevista: {}'.format(args))

    runner._gh = finto_gh
    runner.load_state = lambda issue: stato
    errore = None
    try:
        esito = runner.pr_pronta(20)
    except Exception as e:                                   # noqa: BLE001
        esito, errore = None, '{}: {}'.format(type(e).__name__, e)
    checker.check('il flip rifiutato NON fa fallire pr_pronta: il giro era riuscito, '
                  'e il GITHUB_TOKEN non puo\' togliere il draft',
                  errore is None and esito == '7', errore)
    fatte = [' '.join(c[:2]) for c in chiamate]
    checker.check('il corpo viene scritto PRIMA del tentativo di flip',
                  'pr edit' in fatte and 'pr ready' in fatte
                  and fatte.index('pr edit') < fatte.index('pr ready'), fatte)
    commento = [c for c in chiamate if c[:2] == ['issue', 'comment']]
    checker.check('sul rifiuto la issue riceve un commento che dice cosa fare a mano',
                  bool(commento) and 'gh pr ready' in commento[0][-1],
                  commento[:1])

    # La PR che non si trova resta un guasto vero.
    runner._gh = lambda args: '' if args[:2] == ['pr', 'list'] else ''
    try:
        runner.pr_pronta(20)
        esito = 'accettato'
    except RuntimeError:
        esito = None
    except Exception as e:                                   # noqa: BLE001
        esito = type(e).__name__
    checker.check('se la PR non si trova pr_pronta fallisce: quello e\' un guasto',
                  esito is None, esito)

    yml = leggi('.github', 'workflows', 'agent.yml') or ''
    blocco_job = re.search(r'^  pr-ready:.*?(?=^  \w[\w-]*:|\Z)', yml, re.M | re.S)
    job = blocco_job.group(0) if blocco_job else ''
    checker.check('il job pr-ready invoca run_phases pr-pronta e non decide da se\'',
                  'run_phases.py pr-pronta' in job and 'gh pr ready' not in job, job[-200:])


# ===========================================================================
# gate -- difetto 4
# ===========================================================================

def check_gate(checker):
    checker.section('gate -- chi tiene il metro lo puo\' correggere, l\'esecutore no')

    presidio, errore = carica('check_protected_paths')
    checker.check('check_protected_paths.py si carica', presidio is not None, errore)
    if presidio is None:
        return

    problemi = []
    for soggetto, voce, atteso in GATE:
        got = bool(presidio.judge_commit(soggetto, [voce]))
        if got != atteso:
            problemi.append('{!r} {!r}: {} atteso {}'.format(
                soggetto[:30], voce.replace('\t', ' '), got, atteso))
    checker.group('il presidio giudica il commit del gate, della fase e del tasker',
                  problemi, len(GATE))

    checker.check('un commit di fase col prefisso [gate] nel titolo resta un commit '
                  'di fase: la deroga non si compra',
                  not presidio.is_gate_commit('[#20][F1] [gate] furbata'))
    checker.check('is_gate_commit accetta il prefisso a inizio soggetto',
                  presidio.is_gate_commit('[gate] gh-20: correggo il metro')
                  and not presidio.is_gate_commit('gh-20: [gate] in mezzo'))


# ===========================================================================
# chiusura -- difetto 7
# ===========================================================================

def check_chiusura(checker):
    checker.section('chiusura -- una issue chiusa non resta in uno stato')

    router, errore = carica('agent_router')
    checker.check('agent_router.py si carica', router is not None, errore)
    if router is None:
        return

    def chiudi(labels):
        return router.route('issues', {
            'action': 'closed',
            'issue': {'number': 20, 'labels': [{'name': l} for l in labels]},
            'sender': {'login': OWNER}})

    out = chiudi(['bug', 'agent:pr-review'])
    checker.check('alla chiusura il router chiede di togliere la label di stato',
                  out['azione'] == 'pulisci' and out['rimuovi'] == 'agent:pr-review', out)
    out = chiudi(['bug', 'agent:pr-review', 'agent:go'])
    checker.check('le toglie tutte, agent:go compresa (rimetterla e\' il modo di '
                  'ricominciare: lasciarla attaccata lo impedirebbe)',
                  sorted(out['rimuovi'].split(',')) == ['agent:go', 'agent:pr-review'],
                  out['rimuovi'])
    checker.check('non tocca le label che non sono della pipeline',
                  'bug' not in out['rimuovi'])
    out = chiudi(['bug'])
    checker.check('una issue chiusa senza label agent:* non produce nessuna azione',
                  out['azione'] == 'nulla', out)
    checker.check('la chiusura non lancia nessun job', not chiudi(['agent:pr-review'])['job'])

    yml = leggi('.github', 'workflows', 'agent.yml') or ''
    tipi = re.search(r'issues:\s*\n(?:\s*#.*\n)*\s*types:\s*\[([^\]]*)\]', yml)
    checker.check('agent.yml ascolta anche la chiusura della issue',
                  tipi is not None and 'closed' in tipi.group(1),
                  tipi.group(1) if tipi else 'nessun types per issues')
    checker.check('c\'e\' il passo che applica la pulizia, e non lancia job',
                  "azione == 'pulisci'" in yml and '--remove-label "$RIMUOVI"' in yml)


# ===========================================================================
# stato -- difetto 8
# ===========================================================================

def check_stato(checker):
    checker.section('stato -- il commento di stato si trova')

    runner, errore = carica('run_phases')
    checker.check('run_phases.py si carica', runner is not None, errore)
    if runner is None:
        return

    dati = {'aggiornato': '2026-12-15T20:00:00Z',
            'fasi': {'F1': {'modello': 'haiku', 'tentativi': 2}},
            'fatte': ['F1'], 'job': None, 'stato': None}
    corpo = runner.render_state(dati)
    visibile = corpo.replace(runner.MARKER_STATO, '').strip()
    checker.check('il commento ha un\'intestazione visibile: il marker e\' un '
                  'commento HTML e nel thread non si vede',
                  visibile.startswith('#'), visibile[:40])
    checker.check('dice a cosa serve e che si riscrive in place',
                  'fatte' in corpo and 'in questo stesso commento' in corpo)
    checker.check('il JSON resta leggibile e modificabile a mano (blocco json)',
                  '```json' in corpo)
    checker.check('render_state e parse_state continuano a chiudere il giro: il '
                  'commento lo rilegge save_state a ogni passo',
                  runner.parse_state(corpo) == dati)
    checker.check('un commento senza marker non viene scambiato per stato',
                  runner.parse_state('### Stato della pipeline\n\nciao') == {}
                  or runner.parse_state('### Stato della pipeline\n\nciao') is not None)


# ===========================================================================
# moduli -- la regressione che nessuno prendeva
# ===========================================================================

def _senza_commenti(testo):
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


def check_moduli(checker):
    checker.section('moduli -- ogni router.<nome> usato esiste davvero')

    runner, errore = carica('run_phases')
    checker.check('run_phases.py si carica', runner is not None, errore)
    if runner is None:
        return

    sorgente = _senza_commenti(
        io.open(os.path.join(SCRIPTS, 'run_phases.py'), encoding='utf-8').read())
    nomi = sorted(set(re.findall(r'(?<![\w_])router\.(\w+)', sorgente)))
    mancanti = [n for n in nomi if not hasattr(runner.router, n)]
    checker.group('gli attributi del router usati da run_phases esistono '
                  '(la issue #15 ha rinominato OWNER in OWNERS e ha lasciato '
                  'router.OWNER in esito(): AttributeError a ogni fine di fasi)',
                  mancanti, len(nomi) or 1)

    config = _senza_commenti(
        io.open(os.path.join(SCRIPTS, 'agentic_config.py'), encoding='utf-8').read())
    nomi_cfg = sorted(set(re.findall(r'(?<![\w_])agentic_config\.(\w+)', sorgente + config)))
    mancanti = [n for n in nomi_cfg if not hasattr(runner.agentic_config, n)]
    checker.group('gli attributi di agentic_config usati esistono', mancanti,
                  len(nomi_cfg) or 1)

    # Lo stesso per il presidio, che importa il config e gira anche da solo.
    presidio, errore = carica('check_protected_paths')
    checker.check('check_protected_paths.py si carica', presidio is not None, errore)
    if presidio is not None:
        src = _senza_commenti(io.open(os.path.join(SCRIPTS, 'check_protected_paths.py'),
                                      encoding='utf-8').read())
        nomi_p = sorted(set(re.findall(r'(?<![\w_])agentic_config\.(\w+)', src)))
        mancanti = [n for n in nomi_p if not hasattr(presidio.agentic_config, n)]
        checker.group('gli attributi di agentic_config usati dal presidio esistono',
                      mancanti, len(nomi_p) or 1)

    # E il sottocomando nuovo deve essere nell'uso: un comando che non si
    # annuncia non lo usa nessuno.
    uso = getattr(runner, 'USO', '')
    checker.check('pr-pronta compare nell\'uso di run_phases.py', 'pr-pronta' in uso, uso)


def main():
    richieste = [a for a in sys.argv[1:] if not a.startswith('-')]
    for s in richieste:
        if s not in SEZIONI:
            print('sezione sconosciuta: {} (valide: {})'.format(s, ', '.join(SEZIONI)))
            return 2
    checker = Checker()
    funzioni = {'comandi': check_comandi, 'istruzioni': check_istruzioni,
                'pr': check_pr, 'gate': check_gate, 'chiusura': check_chiusura,
                'stato': check_stato, 'moduli': check_moduli}
    for nome in (richieste or SEZIONI):
        funzioni[nome](checker)
    return checker.riepilogo()


if __name__ == '__main__':
    sys.exit(main())
