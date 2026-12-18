#!/usr/bin/env python3
"""Esecutore delle fasi della pipeline agentica (task29-0, fase-4).

Prende la cartella issue/gh-<n>/fasi/ del branch agent/<n>-<slug> ed
esegue le fasi una per volta, nell'ordine delle dipendenze, fermandosi al primo
muro. Ogni fase e' il file stesso dato come prompt a `claude -p`, con il profilo
di "Chi" come system prompt. Il successo non e' il giudizio dell'agente: e' l'exit
code di "Fatto quando", delle quattro suite di regressione e del perimetro
(fasi/fase-4.md, sezioni 3 e 4).

Solo libreria standard, Python 3.9. Niente PyYAML e niente pytest: come
agent_router.py, il modulo deve girare con il solo interprete di sistema.

Sottocomandi, chiamati da .github/workflows/agent.yml, che non decide niente:

    run_phases.py esegui <issue> [F<k>]      (le istruzioni in AGENT_ISTRUZIONI)
    run_phases.py stato-blocco <issue> <stato> <job>
    run_phases.py ripartenza <issue>
    run_phases.py esito <issue> <success|failure>
    run_phases.py pr-pronta <issue>

Lo stato per issue (contatore dei tentativi, fasi chiuse, punto di ripartenza)
vive in un commento sulla issue, non nel repo: vedi fasi/fase-4.md, sezione 7.
"""

import datetime
import glob
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from subprocess import PIPE, STDOUT

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))      # .github/scripts -> repo
AGENTS = os.path.join(ROOT, '.claude', 'agents')

# Il config del progetto (issue #15): da qui vengono la cartella del pacchetto,
# le regressioni, i path protetti e gli strumenti dell'agente. Prima erano
# scritti qui dentro, e i protetti erano ricopiati a mano anche in
# check_protected_paths.py: due liste che dovevano dire la stessa cosa.
_SPEC_CFG = importlib.util.spec_from_file_location(
    'agentic_config', os.path.join(HERE, 'agentic_config.py'))
agentic_config = importlib.util.module_from_spec(_SPEC_CFG)
_SPEC_CFG.loader.exec_module(agentic_config)

CFG = agentic_config.carica(ROOT)
PKG = os.path.join(ROOT, CFG['package_dir'])

# Il router si carica per path dal file fratello, e lo si fa al momento
# dell'import: cosi' la versione usata e' quella del branch di default, letta
# prima che esegui() cambi branch. Con sys.path.insert il modulo si cercherebbe
# nella cartella sbagliata: e' l'errore per cui test_task1_3.py era rosso
# (rimosso il 2026-12-10, MB-014; la trappola resta).
_SPEC_ROUTER = importlib.util.spec_from_file_location(
    'agent_router', os.path.join(HERE, 'agent_router.py'))
router = importlib.util.module_from_spec(_SPEC_ROUTER)
_SPEC_ROUTER.loader.exec_module(router)

# Le regressioni che devono restare verdi dopo ogni fase. Sono COMANDI, non
# nomi di file: il nome di un file costringe questo modulo a sapere con quale
# interprete e da quale cartella si esegue, cioe' a sapere com'e' fatto il
# progetto. Il comando lo dice il config.
REGRESSIONE = list(CFG['regression'])

# Quello che l'agente puo' usare. Niente git commit: il commit lo fa lo script,
# dopo aver verificato il perimetro.
STRUMENTI_AGENTE = CFG['agent_tools']
MAX_TURNS = str(CFG['max_turns'])

# Il metro, la specifica approvata e CLAUDE.md non entrano mai nel perimetro,
# nemmeno se un file di fase li dichiara: chi e' misurato non tiene il metro.
# `protected.always` del config: cio' che non entra MAI nel perimetro, nemmeno
# se un file di fase lo dichiara. Vi sta dentro tutta la cartella dei test, non
# solo i file che si chiamano test_*: il metro sono anche i dati su cui gira,
# e svuotare una fixture rende una suite verde su zero casi. Il presidio in CI
# (check_protected_paths.py) legge la stessa chiave e vi aggiunge `ci_extra`.
PROTETTI = agentic_config.protetti(CFG)

CAMPI_OBBLIGATORI = ['Chi', 'Dipende da', 'Fatto quando', 'File che puoi toccare']

MARKER_STATO = '<!-- agent:state v1 -->'
# Il blocco che pr-ready scrive nel corpo della PR. Si sostituisce in place come
# il piano e lo stato, invece di accodarne uno nuovo a ogni giro; e si innesta
# nel corpo del tasker senza cancellarlo, perche' li' c'e' il `Closes #n`.
MARKER_PR = '<!-- agent:pr-ready v1 -->'
MSG_DIFETTO = "L'implementazione si e' fermata: vedi il log del run. Per riprovare, /retry."

# Identita' di chi committa le fasi. Il workflow puo' sovrascriverla con
# AGENT_GIT_NAME, senza che il codice debba sapere chi e' il titolare.
NOME_GIT = os.environ.get('AGENT_GIT_NAME', 'github-actions[bot]')
EMAIL_GIT = os.environ.get('AGENT_GIT_EMAIL',
                           '41898282+github-actions[bot]@users.noreply.github.com')


# ===========================================================================
# Lettura di un file di fase
# ===========================================================================

def _leggi(path):
    with io.open(path, encoding='utf-8') as fh:
        return fh.read()


def _frontmatter(testo, chiave):
    """Il valore di una chiave nel blocco --- in testa al profilo, o None."""
    if not testo.startswith('---'):
        return None
    fine = testo.find('\n---', 3)
    if fine < 0:
        return None
    for riga in testo[3:fine].splitlines():
        if riga.startswith(chiave + ':'):
            return riga.split(':', 1)[1].strip()
    return None


def _corpo_profilo(testo):
    """Il profilo senza il frontmatter: e' il system prompt dell'agente."""
    if not testo.startswith('---'):
        return testo
    fine = testo.find('\n---', 3)
    return testo[fine + 4:].lstrip('\n') if fine >= 0 else testo


def _campi(testo):
    """I campi **Nome**: dell'intestazione, cioe' prima del primo '## '.

    Un campo continua fino al campo successivo. Il mandato sta sotto '## ' e
    non si legge: se una riga in fondo somiglia a un campo, non e' nell'intestazione.
    """
    m = re.search(r'^## ', testo, re.M)
    intestazione = testo[:m.start()] if m else testo
    campi = {}
    corrente = None
    for riga in intestazione.splitlines():
        m = re.match(r'^\*\*([^*]+)\*\*:\s*(.*)$', riga)
        if m:
            corrente = m.group(1).strip()
            campi[corrente] = [m.group(2)]
        elif corrente is not None:
            campi[corrente].append(riga)
    return {nome: '\n'.join(righe).strip() for nome, righe in campi.items()}


def parse_phase(path):
    """Il dizionario di una fase, letto dalla sua intestazione.

    Un'intestazione incompleta e' un errore che nomina il campo mancante: mai
    un default. Una fase senza perimetro sarebbe una fase che puo' toccare tutto.
    """
    nome = os.path.basename(path)
    m = re.match(r'^fase-(\d+)\.md$', nome)
    if not m:
        raise ValueError('{}: il nome non e\' fase-<N>.md'.format(nome))
    k = int(m.group(1))
    testo = _leggi(path)
    campi = _campi(testo)
    for campo in CAMPI_OBBLIGATORI:
        if not campi.get(campo):
            raise ValueError('{}: manca il campo **{}** nell\'intestazione'.format(nome, campo))

    titolo = re.search(r'^#\s*Fase\s+\d+\s*[—–-]\s*(.+)$', testo, re.M)
    if not titolo:
        raise ValueError('{}: manca il titolo "# Fase {} — ..."'.format(nome, k))

    # Chi: il primo profilo nominato fra i backtick. "agente principale" non
    # ha profilo e non e' eseguibile da questo script.
    m = re.search(r'`([a-z][a-z0-9-]*)`', campi['Chi'])
    chi = m.group(1) if m else None
    modello = None
    if chi and os.path.exists(os.path.join(AGENTS, chi + '.md')):
        modello = _frontmatter(_leggi(os.path.join(AGENTS, chi + '.md')), 'model')

    # Dipende da e' prosa: si estraggono i riferimenti a "Fase N" e basta.
    dip = campi['Dipende da']
    if re.match(r'^niente\b', dip, re.I):
        dipende = []
    else:
        numeri = sorted({int(n) for n in re.findall(r'\bFase\s+(\d+)\b', dip)})
        if not numeri:
            raise ValueError('{}: "Dipende da" non nomina nessuna fase e non dice "niente"'
                             .format(nome))
        dipende = ['F{}'.format(n) for n in numeri]

    # Il perimetro finisce a **Nient'altro**: dopo, ci sono le esclusioni, che
    # sono prosa con backtick e non devono autorizzare niente.
    campo_file = campi['File che puoi toccare']
    fine = re.search(r"\*\*Nient'altro", campo_file)
    parte = campo_file[:fine.start()] if fine else campo_file
    perimetro = re.findall(r'`([^`\s]+)`', parte)

    return {'k': k, 'titolo': titolo.group(1).strip(), 'chi': chi,
            'modello': modello, 'dipende_da': dipende,
            'fatto_quando': campi['Fatto quando'], 'perimetro': perimetro,
            'path': path}


# ===========================================================================
# Ordine, perimetro, tentativi, messaggio, idempotenza
# ===========================================================================

def order_phases(phases):
    """Ordinamento topologico su 'dipende_da'; a parita' vince il numero.

    Un ciclo e' un errore che nomina le fasi coinvolte, non un loop.
    """
    per_k = {}
    for fase in phases:
        if fase['k'] in per_k:
            raise ValueError('fase F{} presente due volte'.format(fase['k']))
        per_k[fase['k']] = fase
    dipendenze = {}
    for fase in phases:
        dd = []
        for d in fase['dipende_da']:
            if not re.match(r'^F\d+$', d):
                raise ValueError('dipendenza non valida: {}'.format(d))
            n = int(d[1:])
            if n not in per_k:
                raise ValueError('F{} dipende da F{}, che non esiste'.format(fase['k'], n))
            dd.append(n)
        dipendenze[fase['k']] = set(dd)

    risultato = []
    fatte = set()
    residue = set(per_k)
    while residue:
        pronte = sorted(k for k in residue if dipendenze[k] <= fatte)
        if not pronte:
            raise ValueError('ciclo fra le fasi: {}'.format(
                ', '.join('F{}'.format(k) for k in sorted(residue))))
        k = pronte[0]
        risultato.append(per_k[k])
        fatte.add(k)
        residue.discard(k)
    return risultato


def _norm(path):
    path = path.replace('\\', '/')
    while path.startswith('./'):
        path = path[2:]
    return path


def protetto(path):
    """Vero se il path e' fuori dalla portata di qualunque fase."""
    return any(re.match(p, path) for p in PROTETTI)


def check_perimeter(allowed, changed):
    """I file modificati che sono fuori perimetro. Lista vuota = perimetro rispettato.

    Due livelli: un file deve essere dichiarato dalla fase, e non deve essere
    protetto. Il secondo non lo concede nessuno, nemmeno un file di fase.
    """
    # Una voce che finisce con '/' e' una cartella: ci sta dentro tutto. Non e'
    # un glob: le graffe e i caratteri jolly non si espandono, e il file resta
    # fuori finche' la fase non lo dichiara per nome.
    permessi = set(_norm(f) for f in allowed if not f.endswith('/'))
    cartelle = [_norm(f) for f in allowed if f.endswith('/')]
    fuori = []
    for f in changed:
        f = _norm(f)
        dentro = f in permessi or any(f.startswith(c) for c in cartelle)
        if protetto(f) or not dentro:
            fuori.append(f)
    return sorted(set(fuori))


def next_attempt(modello, tentativo):
    """Il modello del tentativo (1-based): due col profilo, uno con sonnet, poi basta.

    Il contatore e' per fase e sopravvive ai run (sta nello stato sulla issue),
    quindi un /run successivo parte gia' dall'escalation.
    """
    if tentativo < 1:
        raise ValueError('il tentativo parte da 1')
    if tentativo <= 2:
        return modello
    if tentativo == 3:
        return 'sonnet'
    return 'blocked'


def commit_message(issue, k, testo):
    return '[#{}][F{}] {}'.format(issue, k, testo)


def should_run(k, fatte, forced=False):
    """Una fase gia' chiusa si salta; si riesegue solo con /run o /revise espliciti."""
    if forced:
        return True
    return 'F{}'.format(k) not in fatte


# ===========================================================================
# Stato per issue: un solo commento, aggiornato in place
# ===========================================================================

def _stato_vuoto():
    return {'job': None, 'stato': None, 'fatte': [], 'fasi': {}, 'aggiornato': None}


def parse_state(testo):
    """Il dizionario di stato dal corpo del commento.

    Assente o illeggibile vale come stato vuoto: non e' un errore fatale.
    """
    if not testo or MARKER_STATO not in testo:
        return _stato_vuoto()
    m = re.search(r'```json\s*(.*?)```', testo, re.S)
    if not m:
        return _stato_vuoto()
    try:
        dati = json.loads(m.group(1))
    except ValueError:
        return _stato_vuoto()
    if not isinstance(dati, dict):
        return _stato_vuoto()
    out = _stato_vuoto()
    out.update(dati)
    if not isinstance(out['fatte'], list):
        out['fatte'] = []
    if not isinstance(out['fasi'], dict):
        out['fasi'] = {}
    return out


def render_state(stato):
    """Il corpo del commento di stato: intestazione visibile, poi il JSON.

    L'intestazione non e' decorazione. Questo commento e' l'unico oggetto della
    pipeline che l'utente deve saper trovare e, in certi casi, modificare a
    mano; il marker che lo identifica e' un commento HTML, quindi invisibile, e
    senza titolo nel thread resta un blocco JSON capitato li'. Il 2026-12-15
    non si e' trovato (issue #23, difetto 8).
    """
    corpo = json.dumps(stato, sort_keys=True, ensure_ascii=False, indent=1)
    return (
        '{marker}\n'
        '### Stato della pipeline\n\n'
        'Lo scrive il workflow e lo riscrive **in questo stesso commento** a ogni '
        'passo: `fatte` sono le fasi chiuse, `fasi` i tentativi e il modello di '
        'ciascuna, `stato`/`job` il punto da cui riparte `/retry`.\n\n'
        '```json\n{corpo}\n```'
    ).format(marker=MARKER_STATO, corpo=corpo)


def _fondi(attuale, fondi):
    """Unisce gli aggiornamenti allo stato letto ora: 'fasi' per chiave, 'fatte' in unione."""
    out = dict(attuale)
    for chiave, valore in fondi.items():
        if chiave == 'fasi':
            fasi = dict(out.get('fasi') or {})
            for f, dati in valore.items():
                fasi[f] = dict(fasi.get(f) or {}, **dati)
            out['fasi'] = fasi
        elif chiave == 'fatte':
            fatte = list(out.get('fatte') or [])
            for f in valore:
                if f not in fatte:
                    fatte.append(f)
            out['fatte'] = fatte
        else:
            out[chiave] = valore
    return out


# ===========================================================================
# Parla con GitHub (gh) e con git: qui e solo qui
# ===========================================================================

def _repo():
    return os.environ.get('GITHUB_REPOSITORY') or ':owner/:repo'


def _gh(args):
    # Su CI lo script gira da una copia fuori dal checkout (vedi agent.yml): la
    # directory non e' il repo, quindi il repository va dichiarato. Senza la
    # variabile resta il comportamento locale, con cwd nel repo.
    repo = os.environ.get('GITHUB_REPOSITORY')
    if repo and args[0] in ('issue', 'pr'):
        args = args + ['--repo', repo]
    proc = subprocess.run(['gh'] + args, cwd=None if repo else ROOT,
                          stdout=PIPE, stderr=PIPE)
    if proc.returncode != 0:
        raise RuntimeError('gh {}: {}'.format(' '.join(args[:2]),
                                              proc.stderr.decode('utf-8', 'replace').strip()))
    return proc.stdout.decode('utf-8')


def _git(*args):
    proc = subprocess.run(['git'] + list(args), cwd=ROOT, stdout=PIPE, stderr=PIPE)
    if proc.returncode != 0:
        raise RuntimeError('git {}: {}'.format(' '.join(args[:2]),
                                               proc.stderr.decode('utf-8', 'replace').strip()))
    return proc.stdout.decode('utf-8').splitlines()


def _decodi_sequenza(testo):
    """`gh api --paginate` stampa piu' array di seguito, non un JSON solo."""
    dec = json.JSONDecoder()
    testo = testo.strip()
    pos = 0
    out = []
    while pos < len(testo):
        obj, pos = dec.raw_decode(testo, pos)
        if isinstance(obj, list):
            out.extend(obj)
        else:
            out.append(obj)
        while pos < len(testo) and testo[pos].isspace():
            pos += 1
    return out


def _commento_stato(issue):
    """(id, corpo) del commento di stato, o (None, None).

    Se ce ne sono due, vince il primo: l'avviso serve a notare la situazione,
    non a scegliere in silenzio.
    """
    testo = _gh(['api', '--paginate',
                 'repos/{}/issues/{}/comments?per_page=100'.format(_repo(), issue)])
    trovati = [c for c in _decodi_sequenza(testo)
               if MARKER_STATO in (c.get('body') or '')]
    if not trovati:
        return None, None
    if len(trovati) > 1:
        print('attenzione: {} commenti di stato sulla issue #{}; conta il primo'.format(
            len(trovati), issue), file=sys.stderr)
    return trovati[0]['id'], trovati[0]['body']


def load_state(issue):
    _, corpo = _commento_stato(issue)
    return parse_state(corpo or '')


def save_state(issue, fondi):
    """Rilegge lo stato, lo fonde con 'fondi' e riscrive LO STESSO commento."""
    commento_id, corpo = _commento_stato(issue)
    nuovo = _fondi(parse_state(corpo or ''), fondi)
    nuovo['aggiornato'] = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
    testo = render_state(nuovo)
    if commento_id is None:
        _gh(['api', '-X', 'POST', 'repos/{}/issues/{}/comments'.format(_repo(), issue),
             '-f', 'body=' + testo])
    else:
        _gh(['api', '-X', 'PATCH',
             'repos/{}/issues/comments/{}'.format(_repo(), commento_id),
             '-f', 'body=' + testo])


def _labels(issue):
    return _gh(['issue', 'view', str(issue), '--json', 'labels',
                '--jq', '.labels[].name']).split()


def _scrivi_output(righe):
    destinazione = os.environ.get('GITHUB_OUTPUT')
    for riga in righe:
        print(riga)
    if destinazione:
        with io.open(destinazione, 'a', encoding='utf-8') as fh:
            fh.write('\n'.join(righe) + '\n')


# ===========================================================================
# Esecuzione
# ===========================================================================

def _comandi(fatto_quando):
    """I comandi eseguibili in "Fatto quando": i backtick che sono shell, non prosa."""
    spans = [s.strip() for s in re.findall(r'`([^`]+)`', fatto_quando)]
    return [s for s in spans if re.match(r'^(cd |\.venv/|python3? )', s)]


def _shell(comandi):
    """Esegue i comandi in sequenza; vale il loro exit code, non l'output."""
    if not comandi:
        return False, 'Fatto quando non contiene un comando eseguibile'
    proc = subprocess.run(['bash', '-c', ' && '.join(comandi)], cwd=ROOT,
                          stdout=PIPE, stderr=STDOUT)
    testo = proc.stdout.decode('utf-8', 'replace')
    if proc.returncode == 0:
        return True, ''
    return False, 'exit {}\n{}'.format(proc.returncode, testo[-1500:])


def _regressioni():
    """I comandi di `regression`, in sequenza: vale l'exit code, non l'output.

    Il comando compare nel messaggio di errore perche' un ambiente mancante
    (il venv non creato, una dipendenza assente) esce 127 senza dire da dove:
    senza il comando in chiaro, il motivo sembrerebbe un difetto della fase.
    """
    for comando in REGRESSIONE:
        proc = subprocess.run(['bash', '-c', comando], cwd=ROOT,
                              stdout=PIPE, stderr=STDOUT)
        if proc.returncode != 0:
            return False, 'regressione "{}" rossa (exit {})\n{}'.format(
                comando, proc.returncode, proc.stdout.decode('utf-8', 'replace')[-1500:])
    return True, ''


def _modificati():
    """Tracciati e non tracciati: un file nuovo fuori perimetro conta quanto un altro."""
    return sorted(set(_git('diff', '--name-only', 'HEAD') +
                      _git('ls-files', '--others', '--exclude-standard')))


def _pulisci():
    """Riporta l'albero a HEAD fra un tentativo e l'altro; l'ignorato (.venv) resta."""
    _git('reset', '--hard', 'HEAD')
    _git('clean', '-fd')


def _verifica(fase, chiuse):
    """Il giudizio dell'esecutore: tutto deve passare, nell'ordine del mandato."""
    for altra in chiuse + [fase]:
        ok, dettaglio = _shell(_comandi(altra['fatto_quando']))
        if not ok:
            return False, 'Fatto quando di F{} non passa: {}'.format(altra['k'], dettaglio)
    ok, dettaglio = _regressioni()
    if not ok:
        return False, dettaglio
    fuori = check_perimeter(fase['perimetro'], _modificati())
    if fuori:
        return False, 'fuori perimetro: {}'.format(', '.join(fuori))
    return True, ''


def _lancia_agente(modello, profilo, prompt):
    """Un tentativo: il file di fase come prompt, il profilo come system prompt."""
    cmd = ['claude', '-p', '--model', modello, '--max-turns', MAX_TURNS,
           '--append-system-prompt', profilo, '--allowedTools', STRUMENTI_AGENTE]
    proc = subprocess.run(cmd, cwd=ROOT, input=prompt.encode('utf-8'),
                          stdout=PIPE, stderr=STDOUT)
    return proc.returncode, proc.stdout.decode('utf-8', 'replace')


def _commit(issue, fase, modificati):
    if not modificati:
        print('   nessuna modifica: la fase non produce commit')
        return
    _git('add', '-A', '--', *modificati)
    _git('-c', 'user.name=' + NOME_GIT, '-c', 'user.email=' + EMAIL_GIT,
         'commit', '-m', commit_message(issue, fase['k'], fase['titolo']))
    # Subito, non alla fine di tutte le fasi. Senza questo push il lavoro di
    # una fase verde nasce sul runner e muore con lui, mentre lo stato lo
    # registra fra le "fatte": la pipeline dice fatto, la label passa a
    # agent:pr-review e il codice non esiste da nessuna parte (issue #10,
    # primo pilota reale). E se la terza fase di cinque si rompe, il lavoro
    # delle prime due e' comunque al sicuro sul branch.
    nomi = _git('rev-parse', '--abbrev-ref', 'HEAD')
    branch = (nomi[0] if nomi else '').strip()
    if not branch or branch == 'HEAD':
        raise RuntimeError('F{}: HEAD staccata, non so su quale branch pushare'.format(
            fase['k']))
    _git('push', 'origin', 'HEAD:refs/heads/' + branch)


def prompt_di_fase(testo_fase, istruzioni=None):
    """Il prompt dell'esecutore: il file di fase, piu' le istruzioni del comando.

    Le istruzioni di `/revise F<k> ...` e `/fix F<k> ...` arrivavano al router,
    venivano validate e buttate (issue #23, difetto 2). Si accodano in fondo,
    dichiarate per quello che sono: chiariscono il mandato, non lo sostituiscono
    - il perimetro, il "Fatto quando" e i divieti restano quelli del file, che
    e' il contratto approvato al gate.
    """
    if not (istruzioni or '').strip():
        return testo_fase
    return (
        '{}\n\n'
        '---\n\n'
        '## Istruzioni aggiuntive per questa riesecuzione\n\n'
        'Le ha scritte l\'utente nel comando che ha rilanciato questa fase.\n'
        'Chiariscono il mandato qui sopra, **non lo sostituiscono**: il perimetro,\n'
        'il "Fatto quando" e i "Cosa NON fare" restano quelli del file di fase.\n'
        'Se le istruzioni chiedessero di uscire dal perimetro, fermati e dillo.\n\n'
        '{}\n'
    ).format(testo_fase.rstrip('\n'), istruzioni.strip())


def _esegui_fase(issue, fase, chiuse, istruzioni=None):
    chiave = 'F{}'.format(fase['k'])
    profilo_path = os.path.join(AGENTS, fase['chi'] + '.md')
    profilo = _corpo_profilo(_leggi(profilo_path))
    prompt = prompt_di_fase(_leggi(fase['path']), istruzioni)
    while True:
        tentativo = int((load_state(issue)['fasi'].get(chiave) or {}).get('tentativi', 0)) + 1
        modello = next_attempt(fase['modello'], tentativo)
        if modello == 'blocked':
            raise RuntimeError('{}: tentativi esauriti, la fase si ferma'.format(chiave))
        save_state(issue, {'fasi': {chiave: {'tentativi': tentativo, 'modello': modello}}})
        print('== {} tentativo {} con {}'.format(chiave, tentativo, modello))
        _pulisci()
        code, testo = _lancia_agente(modello, profilo, prompt)
        if code != 0:
            motivo = 'claude -p ha restituito {}\n{}'.format(code, testo[-1500:])
        else:
            ok, motivo = _verifica(fase, chiuse)
            if ok:
                break
        print('   fallito: {}'.format(motivo))
    _commit(issue, fase, _modificati())
    save_state(issue, {'fatte': [chiave]})
    _spunta_checklist(issue, fase['k'])


def _spunta_checklist(issue, k):
    """Spunta in checklist la voce della fase, nel corpo della issue principale.

    Il formato della voce non e' fissato: si cerca una riga "- [ ]" che nomini
    fase-<k>.md o F<k>. Se non c'e' nessuna voce, si avvisa e la fase resta
    verde: una checklist scritta in un modo non previsto non la fa fallire.
    """
    try:
        corpo = _gh(['issue', 'view', str(issue), '--json', 'body', '--jq', '.body'])
        if corpo.endswith('\n'):
            corpo = corpo[:-1]
        riferimento = re.compile(r'fase-{0}\.md(?!\d)|(?<![\w]){1}(?!\d)'.format(
            k, 'F{}'.format(k)))
        righe = corpo.split('\n')
        toccate = 0
        for i, riga in enumerate(righe):
            if re.match(r'^\s*[-*]\s+\[ \]', riga) and riferimento.search(riga):
                righe[i] = re.sub(r'\[ \]', '[x]', riga, count=1)
                toccate += 1
        if not toccate:
            print('attenzione: nessuna voce "- [ ]" della checklist nomina F{} '
                  '(fase-{}.md): la checklist non e\' spuntata'.format(k, k), file=sys.stderr)
            return
        fd, nome = tempfile.mkstemp(suffix='.md')
        try:
            with io.open(fd, 'w', encoding='utf-8') as fh:
                fh.write('\n'.join(righe) + '\n')
            _gh(['issue', 'edit', str(issue), '--body-file', nome])
        finally:
            os.remove(nome)
    except RuntimeError as exc:
        print('attenzione: checklist non aggiornata per F{}: {}'.format(k, exc),
              file=sys.stderr)


def _controlla_albero():
    if _git('status', '--porcelain'):
        raise RuntimeError('l\'albero di lavoro non e\' pulito: non parto su modifiche altrui')


def _vai_al_branch(issue):
    """Il branch agent/<n>-<slug>: e' l'unico che contiene la cartella delle fasi."""
    candidati = []
    for riga in _git('ls-remote', '--heads', 'origin'):
        nome = riga.split('\t')[-1].replace('refs/heads/', '', 1)
        if re.match(r'^agent/{}-'.format(int(issue)), nome):
            candidati.append(nome)
    if len(candidati) != 1:
        raise RuntimeError('atteso un solo branch agent/{}-*, trovati {}'.format(
            issue, len(candidati)))
    branch = candidati[0]
    _git('fetch', 'origin', '+refs/heads/{0}:refs/remotes/origin/{0}'.format(branch))
    _git('checkout', '-B', branch, 'origin/' + branch)


def _carica_fasi(issue):
    """Le fasi della issue: issue/gh-<n>/fasi/fase-*.md, risolte dal numero.

    Il numero della issue e' l'unico identificatore che la pipeline porta da
    capo a fondo: il branch e' agent/<n>-<slug>, lo stato vive in un commento
    della issue <n>, e la cartella delle fasi e' issue/gh-<n>. Prima si cercava
    backlog/task*-0-*/fasi con un glob, pretendendo di trovarne una sola: in un
    repo con una storia ne trova una per ogni task chiuso (qui cinque), e il
    job moriva prima della prima fase. Un dato che la pipeline conosce non si
    indovina.
    """
    cartella = os.path.join(ROOT, 'issue', 'gh-{}'.format(int(issue)), 'fasi')
    relativa = os.path.relpath(cartella, ROOT)
    if not os.path.isdir(cartella):
        raise RuntimeError('manca {}: il passo task non l\'ha creata, oppure il '
                           'branch non e\' quello della issue'.format(relativa))
    percorsi = sorted(glob.glob(os.path.join(cartella, 'fase-*.md')))
    if not percorsi:
        raise RuntimeError('{} non contiene nessun fase-*.md'.format(relativa))
    return order_phases([parse_phase(p) for p in percorsi])


def esegui(issue, forzata=None, istruzioni=None):
    """Esegue le fasi del branch dell'issue. Su errore, lo stato dice da dove ripartire."""
    # La preparazione sta DENTRO il try: i suoi guasti - albero sporco, branch
    # assente, metro mancante - sono i piu' ripetibili che ci sono, perche'
    # l'utente corregge la causa e riprova. Stando fuori non registravano il
    # punto di ripartenza, e /retry rispondeva "non c'e' un punto di
    # ripartenza registrato": inutilizzabile proprio nei casi per cui esiste.
    try:
        _controlla_albero()
        _vai_al_branch(issue)
        fasi = _carica_fasi(issue)
        # Una fase forzata che nel grafo non esiste non e' un no-op: e' un
        # comando che non ha fatto quello che diceva. Senza questo controllo
        # `/fix F9` su una issue di due fasi girava a vuoto e riportava verde
        # (issue #23, difetto 1).
        if forzata is not None and forzata not in [f['k'] for f in fasi]:
            raise RuntimeError('F{} non esiste in questa issue: le fasi sono {}'.format(
                forzata, ', '.join('F{}'.format(f['k']) for f in fasi) or 'nessuna'))
        eseguite = 0
        for fase in fasi:
            if fase['k'] == 0:
                # Il metro non lo esegue il job: lo scrive l'utente al gate e
                # lo eseguono i "Fatto quando" delle fasi e la CI della PR.
                # Resta nel grafo perche' fase-1 dipende da lui: toglierlo dal
                # glob farebbe fallire order_phases su una dipendenza orfana.
                # Senza questo salto il job moriva qui, alla prima iterazione,
                # perche' "Chi" del metro e' l'agente principale e non ha
                # profilo - cioe' la pipeline non poteva eseguire nessuna issue.
                print('== F0 e\' il metro: non si esegue, lo tiene l\'utente')
                continue
            if fase['chi'] is None or fase['modello'] is None:
                raise RuntimeError('F{}: "Chi" non nomina un profilo eseguibile'.format(fase['k']))
            fatte = load_state(issue)['fatte']
            if not should_run(fase['k'], fatte, forced=(forzata == fase['k'])):
                print('== F{} gia\' chiusa: si salta'.format(fase['k']))
                continue
            chiuse = [p for p in fasi if p['k'] != fase['k'] and 'F{}'.format(p['k']) in fatte]
            _esegui_fase(issue, fase, chiuse,
                         istruzioni if forzata == fase['k'] else None)
            eseguite += 1
    except Exception:
        # Lo stato dice a /retry da dove ripartire. Se anche questo fallisce, il
        # job resta rosso: non si perde l'errore originale.
        try:
            save_state(issue, {'stato': 'agent:implementing', 'job': 'fasi'})
        except RuntimeError as exc:
            print('stato di ripartenza non salvato: {}'.format(exc), file=sys.stderr)
        raise
    save_state(issue, {'stato': None, 'job': None})
    if forzata is not None and not eseguite:
        raise RuntimeError('F{} non e\' stata eseguita: il giro non ha toccato '
                           'nessuna fase e non si puo\' dire verde'.format(forzata))
    print('tutte le fasi verdi ({} eseguite in questo giro)'.format(eseguite))


def esito(issue, outcome):
    """Applica la transizione di phases:green / phases:blocked con il router."""
    evento = 'phases:green' if outcome == 'success' else 'phases:blocked'
    stato = router.active_state(_labels(issue))
    # OWNERS[0] e non un nome: qui l'attore non e' una persona, e' la pipeline
    # che chiude il proprio giro. La guardia sull'autore e' gia' passata a monte
    # (il job gira solo per il proprietario del repo), ma next_state la vuole
    # comunque, e darle un owner vero e' piu' onesto che allargarne la firma.
    # Fino al 2026-12-15 questa riga diceva router.OWNER, che la issue #15 ha
    # rinominato in OWNERS: AttributeError a ogni fine di `fasi`.
    nuovo, job = router.next_state(stato, evento, router.OWNERS[0])
    if nuovo is None:
        raise RuntimeError(job)
    args = ['issue', 'edit', str(issue)]
    if stato is not None and stato != nuovo:
        args += ['--remove-label', stato]
    if nuovo != stato:
        args += ['--add-label', nuovo]
    _gh(args)
    if evento == 'phases:blocked':
        _gh(['issue', 'comment', str(issue), '--body', MSG_DIFETTO])
    _scrivi_output(['esito={}'.format(evento), 'job={}'.format(job)])


def fasi_dai_commit(commit):
    """[(F<k>, titolo, sha)] dai commit di fase della PR, in ordine di fase.

    Si legge dai commit e non dai file di fase perche' il job pr-ready non fa
    checkout: del repo non ha bisogno, gli serve solo l'API.
    """
    trovate = {}
    for riga in commit:
        sha, _, soggetto = riga.strip().partition(' ')
        m = re.match(r'^\[#\d+\]\[F(\d+)\]\s*(.*)$', soggetto)
        if not m:
            continue
        k = int(m.group(1))
        trovate.setdefault(k, (m.group(2).strip(), sha[:8]))
    return [(k, trovate[k][0], trovate[k][1]) for k in sorted(trovate)]


def corpo_pr(issue, fasi, stato, metro):
    """Il blocco che la PR porta quando passa a ready.

    `docs/agentic/workflow.md` prometteva da sempre che la PR ready portasse la
    tabella fase -> commit, l'esito dei test e le note sui rischi; pr-ready
    faceva solo `gh pr ready`, e quel corpo l'ho scritto a mano su tutte e due
    le PR dei piloti (issue #23, difetto 3). I dati ci sono gia' tutti: i commit
    stanno sulla PR, i tentativi e i modelli nello stato della issue.
    """
    righe = [MARKER_PR, '', '### Le fasi', '',
             '| Fase | Titolo | Modello | Tentativi | Commit |',
             '|---|---|---|---|---|']
    dati_fasi = stato.get('fasi') or {}
    for k, titolo, sha in fasi:
        d = dati_fasi.get('F{}'.format(k)) or {}
        righe.append('| F{} | {} | {} | {} | `{}` |'.format(
            k, titolo or '—', d.get('modello') or '—', d.get('tentativi') or '—', sha))
    if not fasi:
        righe.append('| — | nessun commit di fase su questa PR | — | — | — |')

    righe += ['', '### Come si verifica', '',
              'Il metro di questa issue e\' `{}`. Ogni fase ha chiuso il proprio'.format(metro),
              '"Fatto quando" e, dopo ognuna, le regressioni sono state rieseguite:',
              'e\' la condizione senza la quale il commit della fase non sarebbe',
              'stato scritto.', '']

    # Le note sui rischi non si inventano: sono i tentativi oltre il primo e le
    # escalation di modello, che lo stato registra per fase.
    note = []
    for k, _titolo, _sha in fasi:
        d = dati_fasi.get('F{}'.format(k)) or {}
        tentativi = int(d.get('tentativi') or 0)
        if tentativi > 1:
            note.append('- **F{}** ha chiuso al {}º tentativo (modello `{}`): '
                        'il primo mandato non bastava, vale la pena guardare '
                        'cosa e\' cambiato.'.format(k, tentativi, d.get('modello') or '—'))
    righe += ['### Note sui rischi', '']
    righe += note or ['- Nessuna fase ha avuto bisogno di piu\' di un tentativo.']
    righe += ['',
              '> Il merge e il tag li decide l\'utente: la pipeline non li fa.']
    return '\n'.join(righe)


def innesta_corpo(corpo, blocco):
    """Mette il blocco nel corpo della PR, sostituendo quello vecchio se c'e'.

    Non si riscrive tutto il corpo: quello che il tasker ha scritto contiene il
    `Closes #n`, che e' cio' che chiude la issue al merge.
    """
    corpo = corpo or ''
    if MARKER_PR in corpo:
        return corpo[:corpo.index(MARKER_PR)].rstrip('\n') + '\n\n' + blocco
    return (corpo.rstrip('\n') + '\n\n' + blocco) if corpo.strip() else blocco


def pr_pronta(issue):
    """Scrive il corpo della PR dell'issue e la porta da draft a ready.

    Il flip puo' essere rifiutato: `markPullRequestReadyForReview: Resource not
    accessible by integration` e' un limite del GITHUB_TOKEN, non un permesso
    mancante, ed e' successo su tutte e due le PR dei piloti. Un giro riuscito
    non deve diventare rosso per questo: si commenta la issue e si esce 0. Resta
    fatale il caso in cui la PR non si trovi, che invece e' un guasto vero.
    """
    prefisso = 'agent/{}-'.format(issue)
    trovate = _gh(['pr', 'list', '--state', 'open', '--json',
                   'number,headRefName,isDraft,body', '--jq',
                   '.[] | select(.headRefName | startswith("{}")) | '
                   '[.number, (.isDraft|tostring)] | @tsv'.format(prefisso)]).split('\n')
    trovate = [r for r in trovate if r.strip()]
    if not trovate:
        raise RuntimeError('nessuna PR aperta sul branch {}*'.format(prefisso))
    numero_pr = trovate[0].split('\t')[0]

    commit = _gh(['pr', 'view', numero_pr, '--json', 'commits', '--jq',
                  '.commits[] | .oid + " " + .messageHeadline']).split('\n')
    corpo = _gh(['pr', 'view', numero_pr, '--json', 'body', '--jq', '.body'])
    stato = load_state(issue)
    blocco = corpo_pr(issue, fasi_dai_commit(commit), stato,
                      agentic_config.metro(issue, CFG))
    nuovo = innesta_corpo(corpo.rstrip('\n'), blocco)
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False,
                                     encoding='utf-8') as fh:
        fh.write(nuovo)
        percorso = fh.name
    try:
        _gh(['pr', 'edit', numero_pr, '--body-file', percorso])
    finally:
        os.remove(percorso)

    try:
        _gh(['pr', 'ready', numero_pr])
    except RuntimeError as exc:
        print('la PR resta draft: {}'.format(exc), file=sys.stderr)
        _gh(['issue', 'comment', str(issue), '--body',
             'Le fasi sono verdi e il corpo della PR #{} e\' aggiornato, ma non '
             'riesco a toglierle il draft: il `GITHUB_TOKEN` di Actions non puo\' '
             'farlo (`Resource not accessible by integration`). **Toglilo tu** con '
             '`gh pr ready {}` o dal pulsante su GitHub.'.format(numero_pr, numero_pr)])
    return numero_pr


def ripartenza(issue):
    stato = load_state(issue)
    if stato.get('stato') and stato.get('job'):
        return '{} {}'.format(stato['stato'], stato['job'])
    return ''


def _numero(testo):
    if not re.match(r'^\d+$', testo):
        raise ValueError('numero di issue non valido: {}'.format(testo))
    return int(testo)


def _fase(testo):
    m = re.match(r'^[Ff](\d+)$', testo)
    if not m:
        raise ValueError('fase non valida: {} (atteso F<k>)'.format(testo))
    return int(m.group(1))


USO = ('uso: run_phases.py esegui <issue> [F<k>] | stato-blocco <issue> <stato> <job> | '
       'ripartenza <issue> | esito <issue> <success|failure> | pr-pronta <issue>')


def main(argv):
    if len(argv) < 3:
        print(USO, file=sys.stderr)
        return 2
    try:
        cmd = argv[1]
        issue = _numero(argv[2])
        if cmd == 'esegui' and len(argv) in (3, 4, 5):
            # Le istruzioni arrivano dall'ambiente, non da argv: sono testo
            # libero dell'utente, spesso su piu' righe, e passarle sulla riga di
            # comando vorrebbe dire farle attraversare lo shell del workflow.
            esegui(issue,
                   _fase(argv[3]) if len(argv) >= 4 and argv[3] else None,
                   os.environ.get('AGENT_ISTRUZIONI') or None)
        elif cmd == 'stato-blocco' and len(argv) == 5:
            save_state(issue, {'stato': argv[3], 'job': argv[4]})
        elif cmd == 'ripartenza' and len(argv) == 3:
            dato = ripartenza(issue)
            if dato:
                print(dato)
        elif cmd == 'esito' and len(argv) == 4:
            esito(issue, argv[3])
        elif cmd == 'pr-pronta' and len(argv) == 3:
            print(pr_pronta(issue))
        else:
            print(USO, file=sys.stderr)
            return 2
    except (ValueError, RuntimeError) as exc:
        print('run_phases: {}'.format(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
