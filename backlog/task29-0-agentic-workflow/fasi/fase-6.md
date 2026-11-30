# Fase 6 — Osservabilità e metriche

**Chi**: subagent **`ps-py`** (haiku), perimetro esteso a `.github/scripts/`
**per questa fase** (vedi `fase-3.md`).
**Dipende da**: Fase 4 (`phases` verde: le metriche descrivono le fasi
eseguite), Fase 5 (`check_protected_paths.py` conosce l'eccezione su `runs.md`).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_task29_0.py metrics`
esce con **exit code 0**, **tutte** le altre sezioni restano verdi, e le quattro
suite di regressione di `CLAUDE.md` restano verdi.
**File che puoi toccare**: `.github/scripts/metrics.py`. **Nient'altro** — non
`run_phases.py` (chiuso in Fase 4; se serve un aggancio, la funzione la esponi
qui e lo si collega quando questa fase è verde), non `docs/agentic/runs.md`
(l'intestazione l'ha scritta la Fase 2; le righe le appende la pipeline a
runtime, non questa fase), non il test.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 5 —
Osservabilità".

## Il mandato

Un file. Serve a rispondere a due domande dopo i pilota: **quale fase costa** e
**quale modello basta**. Senza questi numeri la decisione D2 ("tendenzialmente
haiku") resta un'opinione.

### 0. L'API pubblica, fissata dal metro

| Funzione | Restituisce |
|---|---|
| `build_record(issue, fase, profilo, modello, turni, tentativi, escalation, durata_s, esito, run)` | il record: **esattamente** quei 10 campi, con quei nomi |
| `to_table_row(record)` | la riga Markdown, 10 celle |
| `aggregate(records)` | `{'per_fase': …, 'per_modello': …}` |

Le chiavi delle due viste: `turni`, `tentativi`, `escalation` per fase;
`turni`, `chiuse`, `fallite` per modello. Il test verifica che nel record non ci
sia **nessun campo in più** — è così che si garantisce che non ci finisca testo
della issue.

### 1. Il record

Una riga per **esecuzione di fase** — non per run e non per issue, altrimenti
l'escalation si perde nella media:

| Campo | Esempio | Nota |
|---|---|---|
| `issue` | `42` | |
| `fase` | `F3` | |
| `profilo` | `ps-py` | da **Chi** |
| `modello` | `haiku` | quello usato **davvero**, non quello del profilo: dopo un'escalation sono diversi |
| `turni` | `14` | |
| `tentativi` | `2` | 1-based, per fase |
| `escalation` | `true` | il tentativo è girato su `sonnet` |
| `durata_s` | `312` | |
| `esito` | `ok` \| `fail` \| `blocked` | |
| `run` | `18273645` | id del run di Actions, per risalire al log |

`modello` e `tentativi` sono i due campi che danno senso al resto: una fase
verde al terzo tentativo su `sonnet` e una verde al primo su `haiku` hanno lo
stesso `esito` e non costano la stessa cosa.

**Nel record non entra testo della issue, né del piano, né dell'output
dell'agente.** Sono metriche. Serve a tenere `runs.md` leggibile, e a non
versionare per sbaglio il contenuto di una issue dentro la documentazione.

### 2. Dove va

Tre destinazioni, la stessa funzione:

- **Commento nella issue**, breve, uno per fase: fase, durata, turni,
  tentativi, modello, link al log. Non un commento per tentativo.
- **Job summary** della Action: il prompt usato e la versione della skill, per
  capire a posteriori *con cosa* è stato ottenuto quel numero.
- **`docs/agentic/runs.md`**: una riga appesa alla tabella. Stesso numero di
  colonne dell'intestazione scritta in Fase 2 — il test lo verifica contando le
  pipe, perché una tabella Markdown con una colonna in più non si rompe, si
  rende male, e nessuno se ne accorge.

### 3. L'aggregazione

Due viste, e solo due:

```
per fase    -> F0..FN: turni totali, tentativi totali, quante escalation
per modello -> haiku / sonnet: turni totali, fasi chiuse, fasi fallite
```

Niente grafici, niente percentuali: righe e totali. I grafici sono materiale da
caso studio (sezione di roadmap "Fase 7 — Vetrina"), fuori dal perimetro.

## Trappole

- **Registrare il modello del profilo invece di quello usato.** Dopo
  un'escalation sono diversi, ed è esattamente il caso che si vuole misurare.
  È il guasto più facile da introdurre e il più difficile da notare: i numeri
  restano plausibili.
- **Appendere a `runs.md` da dentro il perimetro di un'altra fase.** `runs.md`
  è scrivibile dalla pipeline, non da un esecutore che sta lavorando a un task
  dell'applicazione. La scrittura la fa `run_phases.py` chiamando questa
  funzione, dopo che la fase è chiusa.
- **Una riga per tentativo nella issue.** Tre tentativi fanno tre commenti e la
  issue diventa illeggibile. Un commento per fase, con il numero di tentativi
  dentro.
- **Contare la durata del job invece della fase.** Il job include il checkout,
  l'installazione delle dipendenze e le regressioni: una fase da 30 secondi
  sembrerebbe da tre minuti.
