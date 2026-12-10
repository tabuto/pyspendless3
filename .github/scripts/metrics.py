#!/usr/bin/env python3
"""Metriche della pipeline agentica (task29-0, fase 6).

Una riga per esecuzione di fase, non per run e non per issue: altrimenti
l'escalation a sonnet si perde nella media. Il modulo e' puro: costruisce il
record, lo rende come riga Markdown, aggrega per fase e per modello. Chi lo
scrive (run_phases.py) sta fuori da questo file, di proposito: si collega
quando la fase e' verde.

Il record ha esattamente dieci campi e nessun testo libero della issue, del
piano o dell'output dell'agente. Sono metriche, e docs/agentic/runs.md viene
versionato: il testo non ci deve finire per sbaglio.
"""

# L'ordine dei campi e' anche l'ordine delle colonne di docs/agentic/runs.md.
CAMPI = ('issue', 'fase', 'profilo', 'modello', 'turni', 'tentativi',
         'escalation', 'durata_s', 'esito', 'run')

ESITI = ('ok', 'fail', 'blocked')


def build_record(issue, fase, profilo, modello, turni, tentativi, escalation,
                 durata_s, esito, run):
    """Il record di una esecuzione di fase.

    `modello` dev'essere quello usato davvero per questo tentativo, non quello
    dichiarato dal profilo: dopo un'escalation sono diversi, ed e' il caso che
    queste metriche esistono per misurare. `tentativi` e' 1-based per fase.

    Un `esito` fuori dall'elenco e' un errore di chi chiama: si rifiuta invece
    di scrivere una riga che nessuna vista saprebbe leggere.
    """
    if esito not in ESITI:
        raise ValueError('esito sconosciuto: {!r}'.format(esito))
    return dict(zip(CAMPI, (issue, fase, profilo, modello, turni, tentativi,
                            escalation, durata_s, esito, run)))


def _cella(valore):
    testo = str(valore)
    # Un '|' nel valore spezzerebbe la riga in piu' celle di quelle
    # dell'intestazione: lo si escapa come vuole il Markdown (GFM). I campi
    # sono corti e controllati, quindi non dovrebbe mai capitare.
    return testo.replace('|', '\\|').replace('\n', ' ')


def to_table_row(record):
    """La riga Markdown del record, con le stesse celle dell'intestazione."""
    celle = []
    for campo in CAMPI:
        valore = record[campo]
        if campo == 'escalation':
            # Minuscolo, come nell'esempio del mandato di fase: 'true' e 'false'.
            valore = 'true' if valore else 'false'
        celle.append(_cella(valore))
    return '| ' + ' | '.join(celle) + ' |'


def aggregate(records):
    """Due sole viste, righe e totali, niente percentuali.

    per_fase:    turni e tentativi sommati, numero di escalation.
    per_modello: turni sommati, fasi chiuse (esito ok) e fallite.
    'fallite' conta sia 'fail' sia 'blocked': sono entrambe fasi non chiuse, e
    tenere 'blocked' fuori da tutte e due lo farebbe sparire dalla vista. Un
    blocco arriva dopo l'escalation, quindi si concentra su sonnet: non
    contarlo direbbe che sonnet non sbaglia mai, che e' proprio la conclusione
    sbagliata che queste metriche devono evitare.
    """
    per_fase = {}
    per_modello = {}
    for rec in records:
        f = per_fase.setdefault(rec['fase'],
                                {'turni': 0, 'tentativi': 0, 'escalation': 0})
        f['turni'] += rec['turni']
        f['tentativi'] += rec['tentativi']
        if rec['escalation']:
            f['escalation'] += 1

        m = per_modello.setdefault(rec['modello'],
                                   {'turni': 0, 'chiuse': 0, 'fallite': 0})
        m['turni'] += rec['turni']
        if rec['esito'] == 'ok':
            m['chiuse'] += 1
        elif rec['esito'] in ('fail', 'blocked'):
            m['fallite'] += 1
    return {'per_fase': per_fase, 'per_modello': per_modello}
