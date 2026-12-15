# Fase 0 — Metro di misura

**Chi**: agente principale (non si delega: chi è misurato non tiene il metro)
**Dipende da**: niente
**Fatto quando**: cd pyspendless && .venv/bin/python test/test_gh20.py
**File che puoi toccare**: `pyspendless/test/test_gh20.py` — **Nient'altro**

Questa fase non la esegue il job: `run_phases.py` carica F0, la tiene nel grafo
delle dipendenze e salta la sua esecuzione. Il metro lo eseguono i "Fatto
quando" delle fasi e la CI della PR.

## Perché è a sezioni

Questo metro misura cose che diventano verdi in momenti diversi, e una sola
corsa monolitica non saprebbe dirlo. Le sezioni si scelgono sulla riga di
comando; senza argomenti girano tutte, ed è la corsa che fa la CI della PR.

| Sezione | Quando diventa verde | Chi la usa |
|---|---|---|
| `scan` | con lo script di F1 | **unico "Fatto quando" di F1** |
| `refuse` | con lo script di F1 (scarica lo zip) | la corsa completa, in CI |
| `css` | dopo **U1** (rigenerazione dell'utente) | la CI della PR, prima del merge |
| `files` | dopo **U2** (cancellazione del `.woff`) | idem |

`refuse` resta **fuori** dal "Fatto quando" di F1 di proposito: ha bisogno della
rete, e una verifica che fallisce per l'infrastruttura brucia i tre tentativi
dell'escalation accusando l'agente di un guasto che non ha commesso. È la
lezione già scritta in `.github/workflows/agent.yml:285-292` per il seme del
database.

## Cosa misura

### `scan` — 10 controlli, il gate di F1

| # | Controllo | Perché |
|---|---|---|
| 1 | il censimento del metro trova **60** classi | misura di oggi, non una legge: chi aggiunge un'icona aggiorna la riga e rigenera |
| 2 | `bi-hash` è fra le classi censite | è l'icona della issue: un censimento che la perde rende la guardia inutile |
| 3 | `tools/build-icons.py` esiste | — |
| 4 | `fontTools`/`brotli` **non** sono importati in testa al file | il venv del job ha solo `requirements.txt` (`agent.yml:283`): un import in testa fa fallire `--censisci` prima di eseguire una riga |
| 5 | `--censisci` esce `0` | — |
| 6 | stampa una classe per riga, niente altro | l'output è un dato, non un rapporto |
| 7 | il censimento dello script è **esattamente** quello del metro | è il confronto che conta: due definizioni indipendenti che devono coincidere |
| 8 | una classe piantata **solo** dentro una `classList.add` compare nell'output | fissa il "cerca ovunque, non solo in `class=`" di `fase-1.md` |
| 9 | il file temporaneo del controllo 8 è stato tolto | il metro non lascia sporcizia nell'albero |
| 10 | dopo `--censisci` `git status` è come prima | prova che il censimento non scarica niente, senza fidarsi del codice |

### `refuse` — 6 controlli

| # | Controllo | Perché |
|---|---|---|
| 1 | lo script esiste | — |
| 2 | `--controlla bi-hash` esce `0` | la classe esiste davvero a monte (U+F40A) |
| 3 | `--controlla` di una classe inesistente esce **1 senza traceback** | un crash esce 1 come un rifiuto: si pretende un errore *deciso*, non subito |
| 4 | il messaggio nomina la classe rifiutata | chi sbaglia un'icona deve leggere quale |
| 5 | una sola classe inesistente in un elenco buono fa fallire | il controllo non è "almeno una va bene" |
| 6 | lo zip scaricato non compare in `git status` | sta in un percorso ignorato, come `tools/tailwindcss` (D1) |

### `css` — 4 controlli, la guardia che vale per sempre

| # | Controllo | Perché |
|---|---|---|
| 1 | ogni `bi-*` usata ha la sua regola `::before` nel CSS | senza regola il glifo non si disegna, e non c'è nessun 404: è il difetto della issue |
| 2 | `bi-hash` punta a `\f40a` | il codepoint viene da due fonti: `726cd6f` nella storia git e `bootstrap-icons.json` upstream |
| 3 | il `src:` non cita più `ps-icons.woff` | MB-009 punto 1 |
| 4 | il `src:` cita il `woff2` | non si butta via il fallback giusto insieme a quello morto |

Questa sezione non contiene numeri: è l'unica che resta valida quando il
progetto aggiunge icone.

### `files` — 3 controlli

| # | Controllo | Perché |
|---|---|---|
| 1 | `ps-icons.woff` non esiste più | 180.288 byte di set completo che nessun browser scarica |
| 2 | `ps-icons.woff2` esiste | — |
| 3 | pesa fra 1 KB e 60 KB | distingue un subset (5.220 byte) dal font intero in woff2 (134.044) e da un output vuoto |

## L'interfaccia che il metro fissa per `tools/build-icons.py`

Due modalità, e sono le sole che il metro usa:

```
build-icons.py --censisci                 una classe per riga, exit 0.
                                          Niente rete, niente fonttools/brotli.
build-icons.py --controlla CLASSE...      exit 0 se esistono tutte a monte,
                                          exit 1 con messaggio se una manca.
```

La generazione vera (`build-icons.py` senza argomenti) non la esercita nessun
controllo automatico: la esegue l'utente a U1, perché produce un binario e
richiede `fonttools` e `brotli`, che nel job non ci sono.

## Stato al gate

**Rosso: 6 superati, 6 falliti.** `scan` si ferma al controllo 3 (lo script non
esiste), `refuse` al suo primo; `css` fallisce su `bi-hash` mancante, sul
codepoint e sul `src:` che cita ancora il `.woff`; `files` sul `.woff` che
c'è ancora. I verdi sono quelli che devono **restare** verdi: il censimento a
60, `bi-hash` fra le classi usate, l'esistenza del CSS, il `src:` che cita il
`woff2`, il `woff2` presente e di peso giusto.

`scan` da solo: **exit 1**, un controllo fallito su tre eseguiti.

## Come è stato provato

Il metro non è stato consegnato sulla fiducia: è stato eseguito contro
un'implementazione di riferimento usa-e-getta (mai committata, cancellata
dopo), che lo porta a **16 su 16** su `scan` + `refuse`. Poi quattro mutazioni,
tutte bocciate:

| Mutazione | Esito |
|---|---|
| `--censisci` stampa un elenco fisso, uguale a quello di oggi | **bocciata** dal controllo 8 di `scan` |
| il censimento cerca solo dentro `class="..."` | **bocciata** dal controllo 8 (senza quell'innesto sarebbe invisibile: oggi i due censimenti danno lo stesso insieme) |
| `from fontTools.ttLib import TTFont` in testa al file | **bocciata** dal controllo 4 |
| `--controlla` esce sempre `0` | **bocciata** dai controlli 3 e 4 di `refuse` |
