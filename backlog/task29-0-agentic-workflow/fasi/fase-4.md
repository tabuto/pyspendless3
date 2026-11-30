# Fase 4 — L'esecutore delle fasi

**Chi**: subagent **`ps-py`** (haiku), perimetro esteso a `.github/scripts/`
**per questa fase** (vedi `fase-3.md`, stessa ragione).
**Dipende da**: Fase 3 (`router` verde: lo stato `agent:implementing` esiste e
ci si arriva).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_task29_0.py phases`
esce con **exit code 0**, `kb`, `router` e `security` restano verdi, e le quattro
suite di regressione di `CLAUDE.md` restano verdi.
**File che puoi toccare**: `.github/scripts/run_phases.py`. **Nient'altro** —
non `agent_router.py` (chiuso in Fase 3), non `agent.yml`, non `ci.yml`
(Fase 5), non il test.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 2 — Workflow per
step", step 4 (Implementazione).

## Il mandato

Un file: lo script che prende una cartella `backlog/taskN-0-<slug>/fasi/` e la
esegue, una fase per volta, fermandosi al primo muro. È il cuore della pipeline
ed è anche la parte che si può provare tutta in locale, perché non ha bisogno di
GitHub: gli si dà una cartella di fasi e lavora.

### 0. L'API pubblica, fissata dal metro

La sezione `phases` del test importa il modulo e chiama queste sei funzioni.
I nomi non sono negoziabili: sono il criterio.

| Funzione | Restituisce |
|---|---|
| `parse_phase(path)` | il dizionario descritto sotto |
| `order_phases(phases)` | la stessa lista, in ordine topologico |
| `check_perimeter(allowed, changed)` | i file **fuori** perimetro (lista vuota = ok) |
| `next_attempt(modello, tentativo)` | il modello del tentativo (1-based) o `'blocked'` |
| `commit_message(issue, k, testo)` | `[#<issue>][F<k>] <testo>` |
| `should_run(k, fatte, forced=False)` | se la fase va eseguita |

Le quattro suite di regressione stanno in una **costante di modulo**: il test le
legge dal namespace, non dal sorgente, così un commento che spiega perché
`test_task1_3.py` è escluso resta corretto e non fa diventare rosso niente.

### 1. Leggere un file di fase

```python
parse_phase(path) -> {'k': 3, 'chi': 'ps-py', 'modello': 'haiku',
                      'dipende_da': ['F0', 'F2'], 'fatto_quando': '<comando>',
                      'perimetro': ['.github/scripts/run_phases.py']}
```

I quattro campi sono quelli dell'intestazione, nel formato del template scritto
in Fase 2: **Chi**, **Dipende da**, **Fatto quando**, **File che puoi toccare**.

- Il **modello** non sta nell'intestazione: si ricava dal frontmatter del
  profilo nominato in **Chi** (`.claude/agents/ps-py.md` → `model: haiku`). È la
  decisione D2 — il modello è quello del profilo, non una scelta della fase. Lo
  si può forzare solo con `/model F<k> <modello>`.
- **Dipende da** è prosa (`"Fase 3 (router verde)"`), non una lista: va
  estratto il riferimento alle fasi e ignorato il resto. `"niente"` → nessuna
  dipendenza.
- Il campo **File che puoi toccare** finisce a `**Nient'altro**`: quello che
  segue è prosa che *elenca esclusioni*. Un parser che raccoglie tutti i
  backtick del campo si porta dentro `run_phases.py`, `ci.yml` e `CODEOWNERS`
  letti dalle frasi di esclusione — e la fase si autorizza da sola.
- Intestazione incompleta → errore che **nomina il campo mancante**. Mai un
  default silenzioso: una fase senza perimetro è una fase che può toccare tutto.

### 2. Ordinare

`order_phases(phases)` fa un ordinamento topologico su **Dipende da**. Su fasi
indipendenti l'ordine è deterministico (per numero), così due run danno la
stessa sequenza. Un **ciclo** è un errore che nomina le fasi coinvolte, non un
loop infinito.

### 3. Eseguire una fase

Per ogni fase, in ordine:

1. **Lancia** `claude -p` con il profilo di **Chi**, il modello del profilo,
   `--max-turns` e `--allowedTools`. Il prompt è il file di fase: non una sua
   parafrasi.
2. **Esegue "Fatto quando"**, così com'è scritto. È il criterio: un exit code,
   non un giudizio sull'output dell'agente.
3. **Esegue le quattro suite di regressione** di `CLAUDE.md`
   (`test_task19_0.py`, `test_task22_0.py`, `test_task23_0.py`,
   `test_task26_0.py`). `test_task1_3.py` **non** fa parte della regressione:
   è già rosso per un `sys.path.insert` sbagliato e non è colpa di chi se lo
   trova davanti.
4. **Verifica il perimetro**: `git diff --name-only` contro "File che puoi
   toccare" più l'elenco dei path protetti. Un file fuori perimetro è un
   fallimento della fase anche se i test sono verdi.
5. **Committa** `[#<n>][F<k>] <descrizione>` e **spunta** la voce in checklist.

Un passo che fallisce ferma la fase lì: non si passa alla successiva, e non si
committa un lavoro fuori perimetro.

### 3b. Due livelli di perimetro

`check_perimeter` risponde a due domande in un colpo:

1. il file è fra quelli dichiarati in **File che puoi toccare**? Se no è fuori,
   anche se è nuovo, anche se è un `helper.py` innocuo.
2. il file è il **metro** (`test_taskN_0.py`), la **specifica approvata**
   (`taskN-spec.md`) o `CLAUDE.md`? Allora è fuori **anche se dichiarato**:
   nessun file di fase può concedere quei tre. Chi è misurato non tiene il
   metro, e un permesso scritto da qualche parte non cambia la regola.

`.github/` invece è concedibile — ed è concesso, nelle fasi 3-6 di questo task.

### 4. L'escalation

Due tentativi col modello del profilo, uno con `sonnet`, poi si ferma:

| Tentativo | Modello | Se fallisce |
|---|---|---|
| 1 | quello del profilo (haiku) | ritenta |
| 2 | quello del profilo (haiku) | sale a sonnet |
| 3 | `sonnet` | `agent:blocked` |

Una sola escalation per fase: un terzo fallimento non porta a un quarto
tentativo con un modello più grande. Il report su `agent:blocked` dice quale
passo è fallito (agente, "Fatto quando", regressioni, perimetro), l'output
dell'ultimo tentativo e i commit già fatti.

Il contatore è **per fase**, non per run: se la fase 3 ha già bruciato due
tentativi e si rilancia con `/run F3`, il tentativo seguente è già su `sonnet`.

### 5. Riprendere senza rifare

Una fase già committata e spuntata **si salta**. È quello che rende `/retry`
sensato: si riprende dalla prima fase non chiusa invece di rifare tutto. Due
eccezioni, entrambe esplicite: `/run F<k>` e `/revise F<k> <istruzioni>`
rieseguono quella fase comunque.

### 6. Quando è finita

Tutte le fasi verdi → lo script lo dice in output, e il workflow porta la PR da
**draft a ready** con `Closes #n`, link al piano, tabella fase→commit, esito dei
test e note sui rischi. Il merge non lo fa (D4, e la regola non negoziabile di
`CLAUDE.md`: il versionamento lo decide l'utente).

## Trappole

- **Riscrivere "Fatto quando" invece di eseguirlo.** Il comando si esegue
  letterale. Se sembra sbagliato, la fase si ferma e lo dice: un esecutore non
  modifica il proprio metro.
- **Committare prima di verificare il perimetro.** L'ordine è: test verdi,
  perimetro, poi commit. Invertirlo mette in repo un diff che la CI poi rifiuta,
  e la fase sembra "fatta".
- **Fidarsi di `git status` invece di `git diff --name-only`.** I file non
  tracciati creati dall'agente vanno contati nel perimetro: un
  `.github/scripts/helper.py` nato dal nulla non è autorizzato solo perché è
  nuovo.
- **Perdere il contatore dei tentativi fra due run.** Vive nella issue (un
  commento di stato o la checklist), non in memoria del processo: il job muore
  alla fine di ogni step.
- **Solo stdlib e Python 3.9.** Il test importa questo modulo col venv del
  progetto. Niente `match`, niente `str | None`, nessuna dipendenza nuova.
