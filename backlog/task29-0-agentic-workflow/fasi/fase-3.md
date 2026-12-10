# Fase 3 — Il dispatcher e il router

**Chi**: subagent **`ps-py`** (haiku), con il perimetro esteso a
`.github/` **per questa fase**. Il profilo parla di `models.py`,
`repository.py`, `app.py` e moduli puri; il mandato sta qui, non nel profilo
(`CLAUDE.md` → "Delega a subagent"), e qui dice: Python puro, stdlib, nessuna
rotta Flask.
**Dipende da**: Fase 0 (`router` e `security` rosse con un messaggio),
Fase 2 (i template degli output esistono: il router ne dipende per il marker).
**Fatto quando**: `cd pyspendless` e
`.venv/bin/python test/test_task29_0.py router` **e**
`.venv/bin/python test/test_task29_0.py security` escono con **exit code 0**,
`kb` resta verde, e le quattro suite di regressione di `CLAUDE.md` restano
verdi.
**File che puoi toccare**: `.github/workflows/agent.yml`,
`.github/scripts/agent_router.py`. **Nient'altro** — non `run_phases.py`
(Fase 4), non `ci.yml` né `CODEOWNERS` (Fase 5), non `metrics.py` (Fase 6), non
`deploy.yml`, non il test, non un file sotto `pyspendless/`.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 2 — Workflow per
step" (stati) e "Fase 3 — Comandi di steering".

## Il mandato

Due file: un workflow unico (D6) e lo script che decide. **Il workflow non
decide niente**: legge l'evento, chiama il router, e in base a quello che il
router risponde lancia un job o non fa nulla.

### 1. `agent_router.py` — la logica, senza rete e senza LLM

Modulo puro, importabile, stdlib. Tre funzioni pubbliche:

```python
parse_command(text)             -> (comando, fase|None, resto) | None
next_state(state, event, actor) -> (nuovo_stato, job) | (None, motivo)
active_state(labels)            -> 'agent:…' | None   # errore se ce ne sono due
```

**Nel modulo non compare** `subprocess`, `urllib`, `requests`, `anthropic` né la
stringa `claude`: la transizione la decide il codice, non il modello. È il punto
della spec — *"la transizione la fa uno script deterministico, non l'LLM"* — e
il test lo verifica leggendo il sorgente.

### 2. La grammatica dei comandi

| Forma | `parse_command` restituisce |
|---|---|
| `/approve` | `('approve', None, '')` |
| `/revise sposta il filtro in alto` | `('revise', None, 'sposta il filtro in alto')` |
| `/revise F3 usa il repository` | `('revise', 'F3', 'usa il repository')` |
| `/run F3` | `('run', 'F3', '')` |
| `/model sonnet` | `('model', None, 'sonnet')` |
| `/model F3 sonnet` | `('model', 'F3', 'sonnet')` |
| `/edit`, `/skip-tasks`, `/retry`, `/abort` | `(comando, None, '')` |
| `/fix il 404 manca` | `('fix', None, 'il 404 manca')` |
| `/run` senza fase | `None` — la fase è obbligatoria |
| `/boh` | `None` |

Tre regole che valgono per tutte:

1. Il comando è **la prima cosa della prima riga** del commento. Una frase che
   lo contiene a metà non è un comando.
2. Un comando dentro un blocco di codice (``` ```…``` ```) o una riga di
   citazione (`>`) **non è un comando**. Serve a far sì che si possa discutere
   della pipeline dentro una issue senza azionarla, ed è la stessa ragione per
   cui il testo della issue è un dato e non un'istruzione.
3. `F<k>` è `F` più un intero; `f3` e `F03` si accettano e si normalizzano a
   `F3`.

### 3. La tabella delle transizioni

`actor` diverso da `tabuto` → **sempre** `(None, 'autore non autorizzato')`,
compresa l'aggiunta della label. Questa riga vale prima di tutte le altre.

| Stato corrente | Evento | Stato dopo | Job |
|---|---|---|---|
| nessuno `agent:*` | label `agent:go` | `agent:triaged` | triage |
| `agent:triaged` | `/approve` | `agent:planning` → `agent:plan-review` | piano |
| `agent:triaged` | `/revise <istr>` | `agent:triaged` | triage (rigenera) |
| `agent:plan-review` | `/approve` | `agent:tasking` → `agent:tasks-review` | task: branch `agent/<n>-<slug>` + PR draft |
| `agent:plan-review` | `/revise <istr>` | `agent:planning` → `agent:plan-review` | piano (rigenera, stesso commento) |
| `agent:plan-review` | `/edit` | `agent:plan-review` | nessuno: il piano corrente è il tuo |
| `agent:plan-review` | `/skip-tasks` | `agent:tasking` → `agent:tasks-review` | task, percorso S forzato |
| `agent:tasks-review` | `/approve` | `agent:implementing` | esecuzione fasi |
| `agent:tasks-review` | `/revise <istr>` | `agent:tasking` → `agent:tasks-review` | task (rigenera) |
| `agent:implementing` | tutte le fasi verdi | `agent:pr-review` | PR da draft a ready |
| `agent:implementing` | escalation esaurita | `agent:blocked` | nessuno: commenta il report |
| `agent:implementing` | `/revise F<k> <istr>` | `agent:implementing` | riesegue la fase `k` |
| `agent:implementing` | `/run F<k>` | `agent:implementing` | esegue solo la fase `k` |
| `agent:pr-review` | `/fix <testo>` | `agent:implementing` | itera sullo stesso branch |
| `agent:blocked` | `/retry` | lo stato da cui si era bloccato | rilancia quello step |
| qualsiasi | `/abort` | `agent:aborted` | nessuno: lascia branch e PR draft |

Gli stati `agent:planning` e `agent:tasking` sono **transitori**: li mette il job
quando parte e li sostituisce quando finisce. Se un run muore a metà, la issue
resta su uno dei due — ed è il segnale che serve un `/retry`.

Due righe della tabella **non si chiudono qui**, e non è una dimenticanza. Lo
stato da cui si era bloccati e il contatore dei tentativi non esistono finché
non esiste un posto dove scriverli: la memoria per issue arriva con la Fase 4
(`fase-4.md` §7), che per questo ha `agent.yml` nel perimetro e il solo ramo
`retry` di `route()`. In questa fase `/retry` deve essere **accettato** da
`next_state` e rifiutato da `route()` con un motivo leggibile — non ignorato in
silenzio. Stessa cosa per `phases:green` e `phases:blocked`: il router li sa
tradurre, chi li emette nasce in Fase 4.

Ogni coppia non in tabella → `(None, motivo)`, e il workflow commenta il motivo
elencando i comandi validi **nello stato corrente**. Non fa nulla di silenzioso:
un comando ignorato senza spiegazione è il modo più sicuro di far pensare che la
pipeline sia rotta.

### 3b. Il vocabolario, fissato dal metro

`next_state` riceve l'evento come **stringa**. Le forme sono tre, e la sezione
`router` del test usa esattamente queste:

| Evento | Da dove arriva |
|---|---|
| `label:agent:go` | la label messa sulla issue |
| il testo del comando (`/approve`, `/revise F3 …`) | un commento |
| `phases:green`, `phases:blocked` | `run_phases.py`, a fine esecuzione |

I nomi dei job, quelli che `agent.yml` confronta in
`if: needs.route.outputs.job == '…'`: `triage`, `piano`, `task`, `fasi`,
`pr-ready`. Dove la tabella dice "nessuno", il job è `None` (o `report` sul
blocco).

Dove la tabella scrive `agent:planning → agent:plan-review`, `next_state`
restituisce lo stato **transitorio** (`agent:planning`): lo mette il dispatcher
quando lancia il job, e il job lo sostituisce quando finisce.

### 4. `agent.yml` — il dispatcher

Un workflow, i trigger `issues` (`labeled`), `issue_comment` (`created`),
`pull_request_review` e `pull_request_review_comment`. Un primo job `route` che
chiama il router e pubblica in output `stato`, `job` e `fase`; poi un job per
ogni valore possibile di `job`, ognuno con `if: needs.route.outputs.job == '…'`.

Vincoli che la sezione `security` del test verifica su **ogni** workflow tranne
`deploy.yml`:

| Vincolo | Perché |
|---|---|
| `github.event.sender.login == 'tabuto'` | la guardia sull'autore, anche sulla label |
| `permissions:` esplicito, mai `write-all` | `issues: write` e `pull-requests: write` solo nei job che scrivono |
| `concurrency:` con la issue nella chiave | due comandi sulla stessa issue non si pestano |
| `timeout-minutes:` | un run che si incarta non brucia la quota |
| `--max-turns` e `--allowedTools` su ogni `claude` | limita costi, loop e strumenti; D5 condivide la quota con il lavoro interattivo |
| nessuna credenziale in chiaro | i valori arrivano solo da `secrets.*` |

## Trappole

- **Chiamare il modello per decidere lo stato.** Comodo e sbagliato: la
  macchina a stati smette di essere verificabile. Se una transizione sembra
  richiedere un giudizio, è la tabella che è incompleta — fermati e dillo.
- **La guardia sull'autore solo sui commenti.** La label è l'ingresso
  principale. Il test controlla entrambe le strade.
- **`pull_request_target`.** Non serve qui e dà al workflow i segreti su codice
  di terzi. Il trigger è `pull_request_review` sul repo, non su un fork.
- **Dare per scontato che le label arrivino ordinate.** `active_state` riceve la
  lista com'è e deve rifiutare il caso con due `agent:*`, non prendere il primo.
- **Python 3.9.** Il test gira con il venv del progetto e importa questo
  modulo: niente `match`, niente `str | None` nelle annotazioni.
