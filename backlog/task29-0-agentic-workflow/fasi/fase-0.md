# Fase 0 — Il metro di misura

**Chi**: **agente principale**. **Non si delega.**
**Dipende da**: niente.
**Fatto quando**: `pyspendless/test/test_task29_0.py` esiste,
`cd pyspendless && .venv/bin/python test/test_task29_0.py` gira e stampa
`0 controlli superati, N falliti` — con **una riga** per ogni controllo, non uno
stack trace.
**File che puoi toccare**: `pyspendless/test/test_task29_0.py`. **Nient'altro.**
**Vincolo cardine**: **nessun file della pipeline viene creato in questa fase.**
Se qui nasce un `.github/workflows/agent.yml`, un `agent_router.py` o un profilo
in `.claude/agents/`, la fase è sbagliata.
**Riferimento**: [task29-spec.md](../task29-spec.md).

## Perché non si delega

Qui si scrive il criterio con cui si valuteranno le sei fasi successive.
Delegare a un subagent la scrittura del proprio metro è il modo più diretto di
ottenere un metro che dice sempre "fatto".

## Due numerazioni: non confonderle

La specifica è organizzata in **sezioni di roadmap** ("Fase 0 — Prerequisiti",
"Fase 1 — Base di conoscenza", …). I file di questa cartella sono le **fasi di
consegna**, e seguono la convenzione del repo: la fase 0 è sempre il metro di
misura e non si delega (`CLAUDE.md`, "Delega a subagent"). Le due numerazioni
quindi **non coincidono**. La mappa:

| Fase di consegna | Sezione di roadmap nella spec | Sezione di test |
|---|---|---|
| `fase-0` — metro di misura | — | (la scrive) |
| `fase-1` — prerequisiti lato GitHub | Fase 0 — Prerequisiti e sicurezza | nessuna (configurazione fuori dal repo) |
| `fase-2` — base di conoscenza | Fase 1 — Base di conoscenza | `kb` |
| `fase-3` — dispatcher e router | Fase 2 (stati) + Fase 3 (comandi) | `router`, `security` |
| `fase-4` — esecutore delle fasi | Fase 2, step Implementazione | `phases` |
| `fase-5` — CI e perimetro | Fase 4 — Qualità e CI | `ci` |
| `fase-6` — osservabilità e metriche | Fase 5 — Osservabilità | `metrics` |

Le sezioni di roadmap **Fase 6 (pilota)** e **Fase 7 (vetrina)** sono fuori dal
perimetro di questo piano: si affrontano quando le fasi di consegna sono chiuse.

## Cosa produce

| File | Ruolo |
|---|---|
| `pyspendless/test/test_task29_0.py` | lo script di controllo, 6 sezioni selezionabili, exit code 0/1 |

Nient'altro: non c'è schema da cambiare (nessuna colonna, nessuna migrazione),
e `ps-py` è un profilo durevole che esiste già.

```bash
cd pyspendless
.venv/bin/python test/test_task29_0.py kb         # Fase 2
.venv/bin/python test/test_task29_0.py router     # Fase 3
.venv/bin/python test/test_task29_0.py security   # Fase 3, resta verde dopo la 5
.venv/bin/python test/test_task29_0.py phases     # Fase 4
.venv/bin/python test/test_task29_0.py ci         # Fase 5
.venv/bin/python test/test_task29_0.py metrics    # Fase 6
.venv/bin/python test/test_task29_0.py            # tutte
```

Indipendenti: la Fase 5 può lavorare con `ci` rossa e le altre verdi. Finché una
fase non è implementata, la sua sezione fallisce con **un** messaggio che dice
cosa manca.

## Come si caricano gli script da `.github/scripts/`

Gli oggetti sotto esame **non stanno in `pyspendless/`**: sono
`.github/scripts/agent_router.py` e fratelli, due livelli sopra il test. Si
caricano con `importlib.util.spec_from_file_location`, **non** infilando
`.github/scripts` in `sys.path`:

```python
import importlib.util, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))   # pyspendless/test
PKG  = os.path.dirname(HERE)                        # pyspendless
ROOT = os.path.dirname(PKG)                         # repo
SCRIPTS = os.path.join(ROOT, '.github', 'scripts')

def load(name):
    """Carica .github/scripts/<name>.py senza toccare sys.path.

    Un sys.path.insert sulla cartella sbagliata e' esattamente come
    test/test_task1_3.py e' diventato rosso (ModuleNotFoundError: conf).
    """
    path = os.path.join(SCRIPTS, name + '.py')
    if not os.path.exists(path):
        return None                                  # la sezione dira' cosa manca
    spec = importlib.util.spec_from_file_location('t29_' + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
```

Il prefisso `t29_` evita di registrare in `sys.modules` un nome che possa
collidere con un modulo del progetto.

## Vincoli che valgono per tutto il task

- **Python 3.9.** Il test gira con `pyspendless/.venv/bin/python` (3.9.6) e
  **importa** gli script della pipeline: quindi anche loro devono essere 3.9.
  Niente `match`, niente `str | None` o `dict[str, int]` senza
  `from __future__ import annotations`.
- **Solo libreria standard** negli script della pipeline. `requirements.txt` è
  per l'applicazione e si aggiorna solo con decisione esplicita dell'utente: un
  `pip install` in più è un passo manuale sul server.
- **Nessun segreto nel repo.** Il token sta nei GitHub secrets; il test verifica
  che nei workflow non compaia nulla che somigli a una credenziale in chiaro.
- **Nessuna rete nel test.** Non si chiama l'API di GitHub e non si invoca
  `claude`: si verificano i file e la logica pura. Le parti che parlano con
  GitHub si verificano a mano, con i comandi elencati in `fase-1.md`.

## I controlli

### Sezione `kb` — la base di conoscenza (Fase 2)

- `docs/agentic/workflow.md`, `architecture.md`, `definition-of-done.md`
  esistono e non sono vuoti.
- `.claude/agents/triage.md`, `planner.md`, `tasker.md`, `reviewer.md` esistono,
  hanno frontmatter YAML con `name`, `description`, `tools`, `model`, e il
  `name` del frontmatter **coincide con il nome del file**.
- I profili esistenti `ps-py.md` e `ps-ui.md` **non sono stati modificati**
  (confronto con `git show HEAD:...`): il mandato va nel file di fase, non nel
  profilo.
- `.claude/skills/{classify-issue,write-plan,split-tasks,run-phase,open-pr}/SKILL.md`
  esistono.
- `.github/agent-templates/` contiene il formato del piano, e quel formato
  contiene il marker `<!-- agent:plan vN -->` nella forma attesa dal router.
- `.github/ISSUE_TEMPLATE/` contiene almeno `bug`, `feature`, `chore` e ognuno
  dichiara il campo da cui il triage legge la complessità.
- `docs/agentic/runs.md` esiste con la sua intestazione di tabella (è il file
  che la pipeline poi appende; vedi la nota in `fase-6.md`).

### Sezione `router` — la macchina a stati (Fase 3)

- `.github/scripts/agent_router.py` si carica e espone `parse_command(text)` e
  `next_state(state, event, actor)`.
- `parse_command` riconosce tutti i comandi della spec, **con la forma per
  fase**: `/revise F3 <istruzioni>` dà `('revise', 'F3', '<istruzioni>')`,
  `/revise <istruzioni>` dà `('revise', None, '<istruzioni>')`. Idem per
  `/model`. `/run F3` richiede la fase e senza di essa è invalido.
- Testo che non inizia con `/` → nessun comando. Un comando dentro una riga di
  citazione o un blocco di codice → nessun comando (il testo della issue è un
  dato, non un'istruzione).
- `next_state` rispetta la tabella delle transizioni di `fase-3.md`, **per ogni
  coppia (stato, comando)**: le coppie valide danno lo stato atteso, quelle non
  valide danno `None` e un motivo, e **non** sollevano eccezioni.
- **Guardia sull'autore**: con `actor != 'tabuto'` ogni evento dà `None`,
  compresa l'aggiunta della label `agent:go`.
- Nessuna transizione dipende da un modello: nel modulo non compaiono chiamate a
  `claude`, `anthropic`, `subprocess` o `urllib`.
- Un solo stato `agent:*` per volta: data una lista di label con due `agent:*`,
  il router rifiuta e lo dice.

### Sezione `security` — i workflow (Fase 3, resta verde dopo la Fase 5)

Per **ogni** file in `.github/workflows/` **tranne `deploy.yml`** (disabilitato,
vedi `CLAUDE.md` → "Rilascio / Deploy"):

- c'è un controllo su `github.event.sender.login` con il valore `tabuto`;
- c'è un blocco `permissions:` esplicito, e nessun `permissions: write-all`;
- c'è `concurrency:` con la issue nella chiave, e `timeout-minutes:`;
- ogni invocazione di `claude` passa `--max-turns` e `--allowedTools`;
- nessuna stringa che somigli a una credenziale in chiaro (`sk-`, `ghp_`,
  `gho_`, `oauth` seguito da un literal): i valori arrivano solo da
  `secrets.*`.

### Sezione `phases` — l'esecutore (Fase 4)

- `.github/scripts/run_phases.py` si carica e espone `parse_phase(path)` e
  `order_phases(phases)`.
- `parse_phase` legge dall'intestazione di un file di fase **Chi**, **Dipende
  da**, **Fatto quando**, **File che puoi toccare**, e li restituisce
  normalizzati. Su un'intestazione incompleta solleva un errore che **nomina il
  campo mancante**.
- `order_phases` ordina per "Dipende da" (ordinamento topologico): su una catena
  dà l'ordine giusto, su fasi indipendenti è deterministico, su un **ciclo**
  solleva un errore che nomina le fasi del ciclo.
- Il perimetro si verifica sui path su **due livelli**: un file non dichiarato
  in "File che puoi toccare" è fuori (anche se è nuovo), e il metro
  (`test_taskN_0.py`), la specifica approvata (`taskN-spec.md`) e `CLAUDE.md`
  sono fuori **anche se dichiarati** — nessun file di fase può concederli.
  `.github/` invece è concedibile, ed è quello che fanno le fasi 3-6.
- Le quattro suite di regressione sono una costante di modulo, e
  `test_task1_3.py` non c'è: il controllo legge l'elenco dal namespace, non dal
  sorgente, così un commento che spiega l'esclusione resta lecito.
- **Escalation**: la funzione che decide il tentativo successivo dà
  `haiku, haiku, sonnet, blocked` sui fallimenti 1, 2, 3, 4 della stessa fase —
  mai due escalation per la stessa fase.
- Il messaggio di commit ha la forma `[#<n>][F<k>] <testo>`.
- Idempotenza: una fase già committata e spuntata non viene rieseguita, salvo
  `/run F<k>` esplicito.

### Sezione `ci` — la CI della PR (Fase 5)

- `.github/workflows/ci.yml` esiste, scatta sulle PR verso `main`.
- **Non** contiene `pytest` e **non** contiene `ruff`: il progetto non li usa.
- Esegue il test del task in corso e **le quattro suite di regressione** di
  `CLAUDE.md` (`test_task19_0.py`, `test_task22_0.py`, `test_task23_0.py`,
  `test_task26_0.py`), con un interprete **3.9**.
- `CODEOWNERS` esiste e copre ognuno dei path protetti di `fase-5.md`.
- `.github/scripts/check_protected_paths.py` si carica e, dato un elenco di file
  modificati, fallisce se toccano un path protetto — con la sola eccezione
  documentata di `docs/agentic/runs.md`.

### Sezione `metrics` — l'osservabilità (Fase 6)

- `.github/scripts/metrics.py` si carica e espone una funzione che, dato
  l'esito di una fase, produce un record con **issue, fase, profilo, modello,
  turni, tentativi, escalation, durata, esito, run_id**.
- Il record si serializza in una riga di tabella Markdown per
  `docs/agentic/runs.md` e la riga ha lo stesso numero di colonne
  dell'intestazione già presente nel file.
- L'aggregazione risponde a due domande: **per fase** e **per modello** (turni e
  tentativi totali, quante escalation).
- Nel record non finisce nulla del contenuto della issue: sono metriche, non
  testo dell'utente.
