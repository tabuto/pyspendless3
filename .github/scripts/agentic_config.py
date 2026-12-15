#!/usr/bin/env python3
"""Lettura di .agentic/config.json: la sola fonte dei dati di progetto (issue #15).

La pipeline agentica (task29-0) e' nata con i riferimenti a questo repo scritti
dentro il codice: l'owner in `agent_router.py`, `pyspendless` in
`run_phases.py`, le quattro suite di regressione in due posti, i path protetti
duplicati a mano fra `run_phases.py` e `check_protected_paths.py`. Qui stanno
in un file solo, e il codice non sa piu' di che progetto si tratta.

Solo libreria standard: come gli altri script della pipeline, questo modulo
deve girare con l'interprete di sistema, senza venv e senza installare niente.

**Da dove si legge il file.** In quest'ordine:

1. `$AGENTIC_CONFIG`, se valorizzata. Serve al presidio dei path protetti, che
   la CI estrae dal branch di base con `git show` e manda in esecuzione da
   `RUNNER_TEMP`, fuori dall'albero del repo: li' il percorso relativo non
   esiste e va passato esplicitamente.
2. La cartella `.agentic/` del repo, ricavata dalla posizione di questo file
   (`.github/scripts/` -> due livelli sopra).
3. `.agentic/config.json` nella directory corrente.

**Una chiave sconosciuta e' un errore, non un dato in piu'.** Un refuso come
`"regresion"` renderebbe vuota la lista delle regressioni, e una fase
passerebbe senza che nessuna suite abbia girato: esattamente il difetto che il
config dovrebbe impedire. Per lo stesso motivo nessuna chiave ha un valore di
default: se manca, si grida.
"""

import io
import json
import os
import re
import sys

NOME = os.path.join('.agentic', 'config.json')
HERE = os.path.dirname(os.path.abspath(__file__))

# Chiave -> (tipo, obbligatoria). Il tipo e' una funzione che valida e, dove
# serve, normalizza; solleva ErroreConfig con un messaggio che dice la chiave.
CHIAVI = ('version', 'owners', 'repo', 'package_dir', 'metro_pattern',
          'executors', 'agent_tools', 'max_turns', 'setup', 'regression',
          'protected')

CHIAVI_PROTECTED = ('always', 'ci_extra', 'exceptions', 'creatable')

VERSIONE_ATTESA = 1


class ErroreConfig(Exception):
    """Il config manca, non si legge, o dice qualcosa che non si puo' usare."""


def percorso(root=None):
    """Il percorso del config, nell'ordine documentato in testa al modulo."""
    da_ambiente = os.environ.get('AGENTIC_CONFIG')
    if da_ambiente:
        return da_ambiente
    if root:
        return os.path.join(root, NOME)
    candidato = os.path.join(os.path.dirname(os.path.dirname(HERE)), NOME)
    if os.path.exists(candidato):
        return candidato
    return NOME


def _stringa(valore, chiave):
    if not isinstance(valore, str) or not valore.strip():
        raise ErroreConfig('{}: mi aspettavo una stringa non vuota, trovato {!r}'.format(
            chiave, valore))
    return valore


def _lista_di_stringhe(valore, chiave, vuota_ammessa=False):
    if not isinstance(valore, list):
        raise ErroreConfig('{}: mi aspettavo una lista, trovato {!r}'.format(chiave, valore))
    if not valore and not vuota_ammessa:
        raise ErroreConfig('{}: la lista e\' vuota, e una lista vuota qui vuol dire '
                           '"non controllare niente"'.format(chiave))
    for v in valore:
        _stringa(v, chiave)
    return list(valore)


def _regex(valore, chiave, vuota_ammessa=False):
    """Come _lista_di_stringhe, ma ogni voce deve compilare ed essere ancorata.

    Senza `^` una regex di path protetto prenderebbe anche in mezzo al percorso:
    `pacchetto/test/` matcherebbe `docs/pacchetto/test/`, e soprattutto
    un'ancora dimenticata rende il presidio piu' largo del previsto in silenzio.
    """
    voci = _lista_di_stringhe(valore, chiave, vuota_ammessa)
    for v in voci:
        try:
            re.compile(v)
        except re.error as e:
            raise ErroreConfig('{}: {!r} non e\' una regex valida ({})'.format(chiave, v, e))
        if not v.startswith('^'):
            raise ErroreConfig('{}: {!r} non e\' ancorata a inizio percorso (manca ^)'.format(
                chiave, v))
    return voci


def _valida(dati, da_dove):
    if not isinstance(dati, dict):
        raise ErroreConfig('{}: il contenuto non e\' un oggetto JSON'.format(da_dove))

    ignote = [k for k in dati if k not in CHIAVI]
    if ignote:
        raise ErroreConfig('{}: chiavi sconosciute {} (un refuso qui spegne un '
                           'controllo in silenzio)'.format(da_dove, ', '.join(sorted(ignote))))
    mancanti = [k for k in CHIAVI if k not in dati]
    if mancanti:
        raise ErroreConfig('{}: mancano le chiavi {}'.format(da_dove, ', '.join(mancanti)))

    if dati['version'] != VERSIONE_ATTESA:
        raise ErroreConfig('{}: version {!r}, questo codice legge la {}'.format(
            da_dove, dati['version'], VERSIONE_ATTESA))

    _lista_di_stringhe(dati['owners'], 'owners')
    repo = _stringa(dati['repo'], 'repo')
    if not re.match(r'^[^/\s]+/[^/\s]+$', repo):
        raise ErroreConfig('repo: mi aspettavo "proprietario/nome", trovato {!r}'.format(repo))

    pacchetto = _stringa(dati['package_dir'], 'package_dir')
    if pacchetto.startswith('/') or '..' in pacchetto.split('/'):
        raise ErroreConfig('package_dir: {!r} deve essere un percorso relativo dentro '
                           'il repo'.format(pacchetto))

    metro = _stringa(dati['metro_pattern'], 'metro_pattern')
    if '{n}' not in metro:
        raise ErroreConfig('metro_pattern: {!r} non contiene {{n}}, quindi il numero '
                           'della issue non ha dove andare'.format(metro))

    _lista_di_stringhe(dati['executors'], 'executors')
    _stringa(dati['agent_tools'], 'agent_tools')
    if not isinstance(dati['max_turns'], int) or isinstance(dati['max_turns'], bool) \
            or dati['max_turns'] <= 0:
        raise ErroreConfig('max_turns: mi aspettavo un intero positivo, trovato {!r}'.format(
            dati['max_turns']))
    _stringa(dati['setup'], 'setup')
    _lista_di_stringhe(dati['regression'], 'regression')

    protetti = dati['protected']
    if not isinstance(protetti, dict):
        raise ErroreConfig('protected: mi aspettavo un oggetto con le chiavi {}'.format(
            ', '.join(CHIAVI_PROTECTED)))
    ignote = [k for k in protetti if k not in CHIAVI_PROTECTED]
    if ignote:
        raise ErroreConfig('protected: chiavi sconosciute {}'.format(', '.join(sorted(ignote))))
    mancanti = [k for k in CHIAVI_PROTECTED if k not in protetti]
    if mancanti:
        raise ErroreConfig('protected: mancano le chiavi {}'.format(', '.join(mancanti)))
    _regex(protetti['always'], 'protected.always')
    _regex(protetti['ci_extra'], 'protected.ci_extra', vuota_ammessa=True)
    _lista_di_stringhe(protetti['exceptions'], 'protected.exceptions', vuota_ammessa=True)
    _regex(protetti['creatable'], 'protected.creatable', vuota_ammessa=True)
    return dati


def carica(root=None):
    """Il config, validato. Solleva ErroreConfig: non si prosegue a meta'."""
    p = percorso(root)
    try:
        with io.open(p, encoding='utf-8') as fh:
            testo = fh.read()
    except IOError as e:
        raise ErroreConfig('non trovo il config in {}: {}. La pipeline non sa su quale '
                           'progetto sta girando.'.format(p, e.strerror))
    try:
        dati = json.loads(testo)
    except ValueError as e:
        raise ErroreConfig('{} non e\' JSON valido: {}'.format(p, e))
    return _valida(dati, p)


# ===========================================================================
# Viste sul config: il resto della pipeline chiama queste, non le chiavi
# ===========================================================================

def metro(numero, cfg=None):
    """Il percorso del metro della issue <numero>, dal metro_pattern."""
    cfg = cfg or carica()
    return cfg['metro_pattern'].replace('{n}', str(numero))


def metro_regex(cfg=None):
    """La regex che riconosce un file di metro, ricavata dal metro_pattern.

    Si costruisce dal pattern invece di scriverla a mano: due forme della stessa
    cosa divergono, e qui la divergenza vorrebbe dire che il presidio non
    riconosce piu' il file che deve proteggere.
    """
    cfg = cfg or carica()
    prima, _, dopo = cfg['metro_pattern'].partition('{n}')
    return '^{}\\d+{}$'.format(re.escape(prima), re.escape(dopo))


def creabili(cfg=None):
    """I path protetti che un commit FUORI fase puo' comunque aggiungere.

    Sono i file che la pipeline deve creare da se': il contratto che scrive il
    tasker e il metro che l'utente scrive al gate. Il metro non si riscrive qui
    dentro: viene da `metro_pattern`, cosi' il percorso del metro e' detto in un
    posto solo. Aggiungere si', modificare o cancellare no: lo decide
    judge_commit in check_protected_paths.py.
    """
    cfg = cfg or carica()
    return list(cfg['protected']['creatable']) + [metro_regex(cfg)]


def protetti(cfg=None, ci=False):
    """Le regex dei path protetti.

    `ci=False` e' il perimetro di una fase: cio' che non si puo' toccare MAI,
    nemmeno se un file di fase lo dichiara (il metro, il contratto approvato,
    CLAUDE.md, il config stesso). `ci=True` e' il presidio in CI, che aggiunge
    i percorsi che un mandato potrebbe concedere ma che una PR dell'agente non
    deve portare comunque (`.github/workflows/`, `docs/agentic/`). La
    differenza e' voluta: vedi la tabella in test_task29_0.py, sezione `ci`.
    """
    cfg = cfg or carica()
    voci = list(cfg['protected']['always'])
    if ci:
        voci += list(cfg['protected']['ci_extra'])
    return voci


def main(argv):
    """CLI per i workflow, che non sanno leggere JSON senza jq.

        agentic_config.py get <chiave>      valore, o una riga per elemento
        agentic_config.py metro <n>         il percorso del metro della issue
        agentic_config.py verifica          exit 0 se il config e' valido
    """
    if not argv:
        print(main.__doc__.strip(), file=sys.stderr)
        return 2
    comando = argv[0]
    try:
        cfg = carica()
        if comando == 'verifica':
            print('config valido: {}'.format(percorso()))
            return 0
        if comando == 'metro':
            if len(argv) < 2:
                raise ErroreConfig('metro vuole il numero della issue')
            print(metro(argv[1], cfg))
            return 0
        if comando == 'get':
            if len(argv) < 2:
                raise ErroreConfig('get vuole il nome di una chiave')
            chiave = argv[1]
            valore = cfg
            for pezzo in chiave.split('.'):
                if not isinstance(valore, dict) or pezzo not in valore:
                    raise ErroreConfig('chiave {} inesistente'.format(chiave))
                valore = valore[pezzo]
            if isinstance(valore, list):
                for v in valore:
                    print(v)
            elif isinstance(valore, dict):
                print(json.dumps(valore, ensure_ascii=False))
            else:
                print(valore)
            return 0
        raise ErroreConfig('comando sconosciuto: {}'.format(comando))
    except ErroreConfig as e:
        print('ERRORE di configurazione: {}'.format(e), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
