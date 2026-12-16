"""Router dei comandi della pipeline agentica (task29-0, fase-3).

Decide la transizione di stato di una issue a partire dall'evento. Non chiama
nessun modello: la transizione la decide il codice, perche' una macchina a
stati che dipende da un giudizio non si puo' verificare (task29-spec.md,
"Macchina a stati"). Il workflow .github/workflows/agent.yml chiama questo
modulo nel job route e applica quello che riceve; non decide nulla da solo.

Solo libreria standard, Python 3.9.
"""

import importlib.util
import json
import os
import re
import sys
import uuid

# Il config si carica per path dal file fratello, non con un import normale:
# questo modulo viene eseguito dal workflow con `python3 .github/scripts/...`,
# e in quel caso la cartella dello script e' gia' in sys.path, ma quando lo
# carica run_phases.py (per path, dal branch di default) non lo e'. Caricarlo
# per path funziona in tutti e due i casi.
_SPEC_CFG = importlib.util.spec_from_file_location(
    'agentic_config', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'agentic_config.py'))
agentic_config = importlib.util.module_from_spec(_SPEC_CFG)
_SPEC_CFG.loader.exec_module(agentic_config)

CFG = agentic_config.carica()

# Chi puo' muovere la pipeline: `owners` del config (issue #15). La guardia e'
# qui e nel workflow, perche' la label e' un ingresso quanto i commenti. Nel
# workflow il confronto e' con il proprietario del repo, che GitHub conosce da
# se': un file non si puo' leggere prima del checkout.
OWNERS = list(CFG['owners'])

# Marker del commento di piano. Il piano viene aggiornato in place (D7): il
# numero di versione nel marker serve a datarlo e a ritrovarlo fra i commenti.
PLAN_MARKER = '<!-- agent:plan v{} -->'

LABEL_GO = 'agent:go'
STATO_BLOCCATO = 'agent:blocked'
STATO_CHIUSO = 'agent:aborted'

# Gli stati transitori li mette il dispatcher quando lancia il job e li
# sostituisce il job quando finisce: da qui la mappa di completamento.
STATI_TRANSITORI = {
    'agent:planning': 'agent:plan-review',
    'agent:tasking': 'agent:tasks-review',
}

# Stati da cui /abort e' ammesso ("qualsiasi", ma non uno stato gia' chiuso).
STATI_APERTI = [
    'agent:triaged', 'agent:planning', 'agent:plan-review', 'agent:tasking',
    'agent:tasks-review', 'agent:implementing', 'agent:pr-review',
    STATO_BLOCCATO,
]

COMANDI = {'approve', 'revise', 'run', 'model', 'edit', 'skip-tasks',
           'retry', 'abort', 'fix'}

# Prima riga del commento: la sola parte che puo' essere un comando.
RIGA_COMANDO = re.compile(r'^/([a-z][a-z-]*)(?:[ \t]+(.*))?$')
# F<k>: F piu' un intero, accettato anche in minuscolo e con zeri (f3, F03).
TOKEN_FASE = re.compile(r'^[Ff](\d+)(?:\s+|$)(.*)$', re.S)

# Transizioni (stato corrente, comando) -> (stato dopo, job). Le righe della
# tabella in task29-spec.md / fasi/fase-3.md; i job sono quelli di agent.yml.
TRANSIZIONI = {
    ('agent:triaged', 'approve'): ('agent:planning', 'piano'),
    ('agent:triaged', 'revise'): ('agent:triaged', 'triage'),
    ('agent:plan-review', 'approve'): ('agent:tasking', 'task'),
    ('agent:plan-review', 'revise'): ('agent:planning', 'piano'),
    ('agent:plan-review', 'edit'): ('agent:plan-review', None),
    ('agent:plan-review', 'skip-tasks'): ('agent:tasking', 'task'),
    ('agent:tasks-review', 'approve'): ('agent:implementing', 'fasi'),
    ('agent:tasks-review', 'revise'): ('agent:tasking', 'task'),
    ('agent:implementing', 'revise'): ('agent:implementing', 'fasi'),
    ('agent:implementing', 'run'): ('agent:implementing', 'fasi'),
    ('agent:pr-review', 'fix'): ('agent:implementing', 'fasi'),
    # Dopo una PR verde, rieseguire UNA fase e' l'operazione piu' naturale che
    # ci sia, e fino al 2026-12-15 non c'era: /run veniva rifiutato proprio
    # dallo stato in cui serve (issue #23, difetto 5). La differenza con /fix e'
    # solo il testo: /run riesegue il mandato com'e', /fix lo riesegue con
    # istruzioni in piu'.
    ('agent:pr-review', 'run'): ('agent:implementing', 'fasi'),
    # Lo stato da cui si era bloccati non e' deducibile dalla sola firma: lo
    # ricava il job 'retry'. Qui la transizione resta bloccata.
    (STATO_BLOCCATO, 'retry'): (STATO_BLOCCATO, 'retry'),
}

# Dove il comando richiede (o vieta) la fase F<k> nel testo.
#
# /fix e /run da agent:pr-review la richiedono per lo stesso motivo per cui la
# richiede /revise: senza, il job parte, trova tutte le fasi gia' in `fatte`,
# non ne esegue NESSUNA e riporta verde - la pipeline dice di aver corretto
# qualcosa che non ha toccato (issue #23, difetto 1). Per far rieseguire una
# fase bisognava modificare a mano il commento di stato.
COMANDI_CON_FASE = {('agent:implementing', 'revise'), ('agent:implementing', 'run'),
                    ('agent:pr-review', 'fix'), ('agent:pr-review', 'run')}

# Eventi che non sono commenti: li manda run_phases.py a fine esecuzione.
EVENTI_FASI = {
    'phases:green': ('agent:pr-review', 'pr-ready'),
    'phases:blocked': (STATO_BLOCCATO, 'report'),
}

# Come si scrive ogni comando nei messaggi di rifiuto.
# I backtick non sono decorazione: GitHub rende <istruzioni>, <k>, <testo> e
# <modello> come tag HTML e NON li mostra. Il 2026-12-15 il rifiuto di un /fix
# senza argomento e' arrivato cosi': "/fix non e' un comando valido. Comandi
# validi in agent:pr-review: /fix , /abort" - cioe' "/fix non e' valido, i
# comandi validi sono /fix" (issue #23, difetto 6).
FIRMA = {
    'approve': '`/approve`',
    'revise': '`/revise F<k> <istruzioni>`',
    'run': '`/run F<k>`',
    'model': '`/model [F<k>] <modello>`',
    'edit': '`/edit`',
    'skip-tasks': '`/skip-tasks`',
    'retry': '`/retry`',
    'abort': '`/abort`',
    'fix': '`/fix F<k> <testo>`',
}

# Comandi che vogliono un argomento oltre al nome, e come si chiama l'argomento
# nel messaggio di rifiuto. Senza questa tabella un comando giusto a cui manca
# un pezzo veniva chiamato "non valido": parse_command restituiva None e il
# motivo si perdeva (issue #23, difetto 6).
ARGOMENTO = {
    'revise': 'le istruzioni',
    'fix': 'il testo che dice cosa correggere',
    'model': 'il modello',
}


def parse_command(text):
    """Il comando del commento, come (comando, fase|None, resto), o None.

    Il comando e' la prima cosa della prima riga: una frase che lo contiene a
    meta' non e' un comando, e neanche una riga di citazione o un blocco di
    codice, che non cominciano con '/'.
    """
    if not text:
        return None
    righe = text.split('\n')
    m = RIGA_COMANDO.match(righe[0].rstrip())
    if not m or m.group(1) not in COMANDI:
        return None
    cmd = m.group(1)
    resto = '\n'.join([(m.group(2) or '').strip()] + [r.rstrip() for r in righe[1:]])
    resto = resto.strip()

    fase = None
    if cmd in ('revise', 'run', 'model', 'fix'):
        f = TOKEN_FASE.match(resto)
        if f:
            fase = 'F{}'.format(int(f.group(1)))
            resto = f.group(2).strip()

    # Forme che richiedono un argomento: senza, non e' un comando.
    if cmd == 'run' and (fase is None or resto):
        return None
    if cmd in ARGOMENTO and not resto:
        return None
    return cmd, fase, resto


def motivo_incompleto(text):
    """Perche' una prima riga che SEMBRA un comando non lo e', o None.

    `parse_command` qui restituisce None e il motivo si perdeva: un comando
    scritto bene a cui mancava un pezzo veniva chiamato "non valido" (issue #23,
    difetto 6). Due casi: l'argomento che manca, e /run senza la fase.
    """
    if not text:
        return None
    m = RIGA_COMANDO.match(text.split('\n')[0].rstrip())
    if not m or m.group(1) not in COMANDI:
        return None
    cmd = m.group(1)
    resto = '\n'.join([(m.group(2) or '').strip()]
                      + [r.rstrip() for r in text.split('\n')[1:]]).strip()
    ha_fase = TOKEN_FASE.match(resto)
    if ha_fase:
        resto = ha_fase.group(2).strip()

    if cmd == 'run':
        if not ha_fase:
            return '`/run` vuole la fase e nient\'altro: {}.'.format(FIRMA['run'])
        if resto:
            return ('`/run` vuole la sola fase: il testo dopo non va da nessuna '
                    'parte. Per rieseguire con istruzioni in piu\' usa {}.'.format(
                        FIRMA['fix']))
        return None
    if cmd in ARGOMENTO and not resto:
        return '`/{}` vuole {}: scrivilo dopo il comando, sulla stessa riga o in ' \
               'quelle sotto. La forma e\' {}.'.format(cmd, ARGOMENTO[cmd], FIRMA[cmd])
    return None


def is_command(text):
    """La prima riga del commento comincia con '/': e' un tentativo di comando.

    Serve al workflow per tacere sui commenti normali e rispondere ai
    tentativi sbagliati (un comando ignorato in silenzio fa pensare che la
    pipeline sia rotta).
    """
    return bool(text) and text.split('\n')[0].startswith('/')


def comandi_validi(state):
    """I comandi che lo stato corrente accetta: il messaggio di rifiuto li elenca."""
    if state is None:
        return ['label `agent:go` (la mette il titolare)']
    if state == STATO_CHIUSO:
        return ['nessuno: la pipeline e\' chiusa']
    if state in STATI_TRANSITORI:
        return ['nessuno: il job e\' in corso']
    firme = []
    for stato, cmd in sorted(TRANSIZIONI):
        if stato == state:
            firme.append(FIRMA[cmd])

    if state in STATI_APERTI:
        firme.append(FIRMA['abort'])
    return firme


def active_state(labels):
    """Lo stato agent:* della issue, o None se non ce n'e'.

    Con due stati insieme rifiuta e li nomina entrambi: non ne prende uno a
    caso. `agent:go` e' l'ingresso della pipeline, non uno stato.
    """
    stati = sorted(l for l in labels if l.startswith('agent:') and l != LABEL_GO)
    if not stati:
        return None
    if len(stati) > 1:
        raise ValueError('due stati agent:* insieme ({}): la issue e\' in '
                         'uno stato solo; togline uno a mano'.format(
                             ' e '.join(stati)))
    return stati[0]


def next_state(state, event, actor):
    """La transizione: (stato_dopo, job), oppure (None, motivo) se rifiutata.

    `event` e' una delle forme in fasi/fase-3.md, 3b: 'label:agent:go',
    il testo di un comando, 'phases:green' o 'phases:blocked'.
    """
    if actor not in OWNERS:
        return None, 'autore non autorizzato ({}): la pipeline la muovono solo {}'.format(
            actor, ', '.join(OWNERS))

    if event.startswith('label:'):
        if event != 'label:' + LABEL_GO:
            return None, 'label {} non gestita dalla pipeline'.format(event[len('label:'):])
        if state is not None:
            return None, ('la issue e\' gia\' nello stato {}: la label {} non riavvia '
                          'la pipeline'.format(state, LABEL_GO))
        return 'agent:triaged', 'triage'

    if event in EVENTI_FASI:
        if state != 'agent:implementing':
            return None, '{} arriva solo da agent:implementing, non da {}'.format(
                event, state)
        return EVENTI_FASI[event]

    comando = parse_command(event)
    if comando is None:
        motivo = motivo_incompleto(event)
        if motivo:
            return None, motivo
        return None, ('{} non e\' un comando valido. Comandi validi in {}: {}'.format(
            _prima_riga(event), state or 'nessuno stato', ', '.join(comandi_validi(state))))
    cmd, fase, _resto = comando

    if state is None:
        return None, ('nessuna pipeline attiva su questa issue: per avviarla metti la '
                      'label {}'.format(LABEL_GO))
    if cmd == 'abort':
        if state in STATI_APERTI:
            return STATO_CHIUSO, None
        return None, 'la pipeline e\' gia\' chiusa ({})'.format(state)
    if state == STATO_CHIUSO:
        return None, 'la pipeline e\' chiusa ({}): nessun comando la riapre'.format(state)
    if state in STATI_TRANSITORI:
        return None, '{} e\' in corso: aspetta che il job finisca'.format(state)

    if (state, cmd) not in TRANSIZIONI:
        return None, '`/{}` non e\' ammesso in {}. Comandi validi: {}'.format(
            cmd, state, ', '.join(comandi_validi(state)))
    if (state, cmd) in COMANDI_CON_FASE and fase is None:
        return None, '`/{}` in {} vuole la fase, per esempio {}'.format(
            cmd, state, FIRMA[cmd].replace('<k>', '3').replace('<istruzioni>', '...')
                                  .replace('<testo>', '...'))
    if (state, cmd) not in COMANDI_CON_FASE and fase is not None:
        return None, '`/{}` in {} non si applica a una singola fase'.format(cmd, state)
    return TRANSIZIONI[(state, cmd)]


def complete(transitional):
    """Lo stato in cui il job lascia la issue, a partire dallo stato transitorio."""
    if transitional not in STATI_TRANSITORI:
        raise ValueError('{} non e\' uno stato transitorio'.format(transitional))
    return STATI_TRANSITORI[transitional]


def route(event_name, payload, issue_di_pr=None, ripartenza=None):
    """Dall'evento GitHub alla decisione, come dizionario di stringhe.

    `ripartenza` e' il dato di stato letto dalla issue ("<stato> <job>", o None):
    lo serve solo il ramo /retry, che senza non sa da dove riprendere.

    Lo stato sta sulla issue, mai sulla PR. Per gli eventi di una PR la issue
    viene dal ramo agent/<n>-<slug>: il workflow la risolve e la passa in
    `issue_di_pr` come (numero, [label]). Senza, la PR non e' della pipeline
    e il router tace.

    azione: 'nulla' (silenzio), 'rifiuto' (il workflow commenta il motivo),
    'avvia' (il workflow tocca le label e lancia il job), 'pulisci' (il workflow
    toglie le label e basta: nessun job).
    """
    out = {'azione': 'nulla', 'numero': '', 'stato': '', 'rimuovi': '',
           'aggiungi': '', 'job': '', 'fase': '', 'istruzioni': '', 'motivo': ''}

    if event_name == 'issues':
        # Issue chiusa: la pipeline e' finita, e le label agent:* se ne vanno.
        # Una issue chiusa che dichiara agent:pr-review e' uno stato che mente,
        # ed e' anche il modo piu' facile di non accorgersi che una pipeline e'
        # rimasta aperta davvero (issue #23, difetto 7: #10 e #20 sono rimaste
        # cosi'). Si tolgono tutte, agent:go compreso: rimetterla e' il modo di
        # ricominciare, e lasciarla attaccata lo impedirebbe.
        if payload.get('action') == 'closed':
            out['numero'] = str(payload['issue']['number'])
            da_togliere = [l['name'] for l in payload['issue'].get('labels', [])
                           if l['name'].startswith('agent:')]
            if not da_togliere:
                return out
            out.update(azione='pulisci', rimuovi=','.join(sorted(da_togliere)))
            return out
        if payload.get('action') != 'labeled':
            return out
        if payload['label']['name'] != LABEL_GO:
            return out
        evento = 'label:' + LABEL_GO
        numero = payload['issue']['number']
        labels = [l['name'] for l in payload['issue'].get('labels', [])]
    elif event_name in ('issue_comment', 'pull_request_review_comment'):
        if payload.get('action') != 'created':
            return out
        if not is_command(payload['comment']['body']):
            return out
        evento = payload['comment']['body']
        if event_name == 'issue_comment' and 'pull_request' not in payload['issue']:
            numero = payload['issue']['number']
            labels = [l['name'] for l in payload['issue'].get('labels', [])]
        else:
            if issue_di_pr is None:
                return out
            numero, labels = issue_di_pr
    elif event_name == 'pull_request_review':
        if payload.get('action') != 'submitted':
            return out
        if payload['review']['state'].lower() != 'changes_requested':
            return out
        evento = '/fix ' + (payload['review'].get('body') or '').strip()
        if issue_di_pr is None:
            return out
        numero, labels = issue_di_pr
    else:
        return out

    out['numero'] = str(numero)
    actor = payload['sender']['login']

    try:
        stato = active_state(labels)
    except ValueError as exc:
        out.update(azione='rifiuto', motivo=str(exc))
        return out
    out['stato'] = stato or ''

    nuovo, job_o_motivo = next_state(stato, evento, actor)
    if nuovo is None:
        out.update(azione='rifiuto', motivo=job_o_motivo)
        return out

    if job_o_motivo == 'retry':
        # Lo stato da cui si era bloccati non e' deducibile dal comando: lo porta
        # il dato di ripartenza. Stato e job devono corrispondere come nella
        # tabella dei passi, altrimenti il dato non e' affidabile e si rifiuta.
        stato_ripreso, _, job_ripreso = (ripartenza or '').rpartition(' ')
        ripresi = {'triage': 'agent:triaged', 'piano': 'agent:planning',
                   'task': 'agent:tasking', 'fasi': 'agent:implementing'}
        if not ripartenza or ripresi.get(job_ripreso) != stato_ripreso:
            out.update(azione='rifiuto', motivo='/retry: non c\'e\' un punto di ripartenza '
                                                'registrato su questa issue')
            return out
        out.update(azione='avvia', job=job_ripreso, rimuovi=stato,
                   aggiungi=stato_ripreso)
        return out

    comando = parse_command(evento)
    out['fase'] = (comando[1] or '') if comando else ''
    # Il testo del comando va all'esecutore: fino al 2026-12-15 veniva letto,
    # validato e buttato, mentre workflow.md prometteva "riesegue la fase k con
    # istruzioni in piu'" (issue #23, difetto 2). Solo per i comandi che un
    # testo lo chiedono: per /run il resto non esiste per costruzione.
    if comando and comando[0] in ('revise', 'fix'):
        out['istruzioni'] = comando[2] or ''
    out['job'] = job_o_motivo or ''
    out['azione'] = 'avvia' if job_o_motivo else 'nulla'
    if evento.startswith('label:'):
        out['rimuovi'] = LABEL_GO
    elif stato != nuovo:
        out['rimuovi'] = stato or ''
    out['aggiungi'] = nuovo if nuovo != stato else ''
    return out


def _prima_riga(text):
    return (text or '').split('\n')[0][:80]


def formatta_output(coppie):
    """Le righe per GITHUB_OUTPUT, con la forma heredoc dove serve.

    Un valore su piu' righe (le istruzioni di /fix e /revise) non si puo'
    scrivere come `chiave=valore`: GitHub legge solo la prima riga e il resto
    diventa spazzatura, o peggio altre chiavi. La forma documentata e'
    `chiave<<DELIMITATORE`. Il delimitatore e' lungo e casuale perche' un testo
    che contenesse proprio quella riga chiuderebbe il blocco in anticipo.
    """
    righe = []
    for chiave, valore in sorted(coppie.items()):
        valore = '' if valore is None else str(valore)
        if '\n' not in valore:
            righe.append('{}={}'.format(chiave, valore))
            continue
        delimitatore = 'EOF_{}'.format(uuid.uuid4().hex)
        while delimitatore in valore:                      # non succede, ma e' gratis
            delimitatore = 'EOF_{}'.format(uuid.uuid4().hex)
        righe.append('{}<<{}'.format(chiave, delimitatore))
        righe.append(valore)
        righe.append(delimitatore)
    return righe


def _scrivi_output(righe):
    """Scrive le righe gia' formattate su GITHUB_OUTPUT (e su stdout, per il log)."""
    destinazione = os.environ.get('GITHUB_OUTPUT')
    for riga in righe:
        print(riga)
    if destinazione:
        with open(destinazione, 'a', encoding='utf-8') as fh:
            fh.write('\n'.join(righe) + '\n')


def main(argv):
    if len(argv) >= 2 and argv[1] == 'route':
        with open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8') as fh:
            payload = json.load(fh)
        # Il workflow risolve la issue di una PR prima di chiamare il router:
        # qui si legge soltanto, niente rete.
        issue_di_pr = None
        if os.environ.get('AGENT_ISSUE'):
            etichette = [l for l in os.environ.get('AGENT_ISSUE_LABELS', '').split(',') if l]
            issue_di_pr = (int(os.environ['AGENT_ISSUE']), etichette)
        # Il dato di ripartenza lo scrive lo step del workflow che lo legge dalla
        # issue (run_phases.py ripartenza). Qui si legge e basta.
        ripartenza = os.environ.get('AGENT_RIPARTENZA') or None
        out = route(os.environ['GITHUB_EVENT_NAME'], payload, issue_di_pr, ripartenza)
        _scrivi_output(formatta_output(out))
        return 0
    if len(argv) == 3 and argv[1] == 'complete':
        try:
            print(complete(argv[2]))
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        return 0
    print('uso: agent_router.py route | complete <stato-transitorio>', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
