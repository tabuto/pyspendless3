# Fase 4 — L'esecutore delle fasi

**Chi**: subagent **`ps-py`** (haiku), perimetro esteso a `.github/scripts/`
e a `.github/workflows/agent.yml` **per questa fase** (vedi `fase-3.md`,
stessa ragione).
**Dipende da**: Fase 3 (`router` verde: lo stato `agent:implementing` esiste e
ci si arriva).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_task29_0.py phases`
esce con **exit code 0**, `kb`, `router` e `security` restano verdi, e le quattro
suite di regressione di `CLAUDE.md` restano verdi.
**File che puoi toccare**: `.github/scripts/run_phases.py`,
`.github/workflows/agent.yml`, `.github/scripts/agent_router.py`.
**Nient'altro** — non `ci.yml` né `CODEOWNERS` (Fase 5), non `metrics.py`
(Fase 6), non `deploy.yml`, non il test, non un file sotto `pyspendless/`.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 2 — Workflow per
step", step 4 (Implementazione), e "Fase 3 — Comandi di steering" (`/retry`).

Sul router vale un limite in più, e non è negoziabile: si tocca **solo** il
ramo `retry` di `route()` e la sua firma (§7). La grammatica dei comandi, la
tabella delle transizioni e `next_state` sono chiusi in Fase 3 e restano come
sono: `git diff .github/scripts/agent_router.py` deve cadere tutto dentro
`route()`. La ragione del taglio sta in §7 — la riga `/retry` in tabella
esiste già, quello che manca è il dato su cui applicarla.

## Il mandato

Lo script che prende una cartella `backlog/taskN-0-<slug>/fasi/` e la esegue,
una fase per volta, fermandosi al primo muro. È il cuore della pipeline ed è
anche la parte che si può provare tutta in locale, perché non ha bisogno di
GitHub: gli si dà una cartella di fasi e lavora.

Il grosso è `run_phases.py`. Le altre due aperture del perimetro servono a una
cosa sola: dare alla pipeline una **memoria per issue** che sopravviva alla
fine di un job, e con quella far funzionare `/retry` (§7). Oggi `/retry` è
documentato nei messaggi di fallimento e non fa niente.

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

Lo stato per-issue (§7) aggiunge quattro funzioni che **il metro non fissa**:
`parse_state`/`render_state` (pure, testabili in locale) e
`load_state`/`save_state` (quelle che parlano con `gh`). Non sono criterio di
"fatto": sono la forma che serve perché il contatore dei tentativi e `/retry`
sopravvivano alla fine del job.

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
  decisione D2 — il modello è quello del profilo, non una scelta della fase.
  L'unico modo di forzarlo è un modello scritto nello stato per-issue (§7), che
  l'esecutore legge e rispetta. Il comando `/model` lo scrive: in tabella non
  ha una riga, quindi **non** si cabla in questa fase — vedi §7, "Quello che
  resta fuori".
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
Perché questo sia vero il contatore deve stare fuori dal processo: vive nello
stato per-issue (§7).

### 5. Riprendere senza rifare

Una fase già committata e spuntata **si salta**. È quello che rende `/retry`
sensato: si riprende dalla prima fase non chiusa invece di rifare tutto. Due
eccezioni, entrambe esplicite: `/run F<k>` e `/revise F<k> <istruzioni>`
rieseguono quella fase comunque.

L'elenco `fatte` che `should_run` riceve si legge dallo stato per-issue (§7),
non dalla checklist: la checklist è per chi guarda, lo stato è per il codice, e
una spunta messa a mano non deve poter far saltare una fase.

### 6. Quando è finita

Tutte le fasi verdi → lo script lo dice in output, e il workflow porta la PR da
**draft a ready** con `Closes #n`, link al piano, tabella fase→commit, esito dei
test e note sui rischi. Il merge non lo fa (D4, e la regola non negoziabile di
`CLAUDE.md`: il versionamento lo decide l'utente).

### 7. Lo stato per-issue, e `/retry` che funziona

Oggi `/retry` è una promessa scritta e non mantenuta: i messaggi di fallimento
dicono *"Per riprovare, /retry"*, la riga in tabella c'è, e `route()` risponde
"ripartenza non ancora implementata". Non è un difetto del router: con la sola
firma `next_state(stato, evento, attore)` lo stato da cui si era bloccati non è
deducibile. Manca un **dato**, e questa fase glielo dà.

#### Dove vive

Un solo commento sulla issue, aggiornato in place, con un marker come quello
del piano (D7):

````markdown
<!-- agent:state v1 -->
```json
{"job": "fasi", "stato": "agent:implementing", "fatte": ["F1", "F2"],
 "fasi": {"F3": {"tentativi": 2, "modello": "sonnet"}},
 "aggiornato": "2026-12-08T10:00:00Z"}
```
````

Non un file nel repo, per due ragioni concrete: quando è il job `piano` a
fallire il branch non esiste ancora, e un file di stato finirebbe nel diff
della PR e quindi nel perimetro di ogni fase successiva. Lo stato della
pipeline non è codice del progetto.

`parse_state` e `render_state` sono **pure** — stringa in, dizionario fuori, e
viceversa — così si provano in locale senza GitHub. `load_state` e `save_state`
sono le sole a chiamare `gh`. Un commento di stato assente o illeggibile non è
un errore fatale: vale come stato vuoto, e `/retry` lo dirà.

#### Chi lo scrive

| Quando | Chi | Cosa scrive |
|---|---|---|
| prima di ogni tentativo di fase | `run_phases.py` | `fasi[F<k>].tentativi`, il modello in uso |
| a fase chiusa e committata | `run_phases.py` | la fase in `fatte` |
| su fallimento di `piano` o `task` | lo step `if: failure()` di `agent.yml`, chiamando `run_phases.py stato-blocco` | `job` e `stato` da cui ripartire |
| su fallimento delle fasi | `run_phases.py` | idem, con la fase che ha ceduto |

Quattro sottocomandi, perché il workflow **invochi** senza decidere:

```
run_phases.py esegui <issue> [F<k>]        # quello che il job fasi fa oggi
run_phases.py stato-blocco <issue> <stato> <job>
run_phases.py ripartenza <issue>           # stampa stato:job, o niente
run_phases.py esito <issue>                # phases:green | phases:blocked
```

#### Il giro di `/retry`

1. Il job `route` risolve la issue (lo fa già) e aggiunge uno step che esporta
   `AGENT_RIPARTENZA` con l'output di `ripartenza`. Lo esporta **sempre** che
   un commento di stato esista, senza guardare quale sia il comando: il
   workflow fornisce un fatto, non prende una decisione.
2. `route()` accetta quel fatto come parametro — `route(event_name, payload,
   issue_di_pr=None, ripartenza=None)`, risolto in `main()` dall'ambiente, così
   la funzione resta pura — e nel ramo `retry` lo usa: niente dato registrato →
   rifiuto che **dice** che non c'è un punto di ripartenza; dato presente →
   `stato` e `job` sono quelli, e si riparte.
3. Il dispatch torna al job che era fallito (`piano`, `task` o `fasi`). Non
   serve un job `retry` nuovo: `/retry` non è un passo in più, è lo stesso
   passo rifatto.

#### `phases:green` e `phases:blocked`

Il router li conosce già (`EVENTI_FASI`) e nessuno li produce. Li produce qui
`run_phases.py esito`, che **carica `agent_router.py` per path** con
`importlib` — non con `sys.path.insert`, per la ragione che ha reso rosso
`test_task1_3.py` — chiede a `next_state` la transizione, applica le label e
stampa il job. La decisione resta nella tabella del router: l'esecutore la
legge, non la riscrive. Il job `pr-ready` si aggancia a quell'output invece di
`needs.fasi.result == 'success'`, così "tutte le fasi verdi" e "il job non è
andato in errore" smettono di essere la stessa cosa.

#### Quello che resta fuori

- **`/model`.** La grammatica lo riconosce, la tabella delle transizioni non ha
  una riga per lui — in nessuno stato. Cablarlo vuol dire aggiungere una
  transizione, cioè cambiare la macchina a stati, cioè la specifica: non si fa
  qui. Questa fase si limita a far sì che un modello scritto nello stato sia
  rispettato.
- **La chiave di `concurrency`.** Sugli eventi di PR è il numero della PR e non
  quello della issue, perché la issue si risolve dentro `route`. È un limite
  noto e non si tocca in questa fase: cambiarlo richiede di spostare la
  risoluzione fuori dal workflow.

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
- **Perdere il contatore dei tentativi fra due run.** Vive nel commento di
  stato della issue (§7), non in memoria del processo: il job muore alla fine
  di ogni step, e un contatore che muore con lui trasforma ogni `/retry` in un
  primo tentativo.
- **Mettere la decisione nel workflow.** `agent.yml` entra nel perimetro per
  *trasportare* un dato, non per scegliere: ogni `if` nuovo che guarda uno
  stato o un comando è il segno che la logica è finita nel posto sbagliato.
  Il workflow esporta, lo script decide.
- **Riscrivere lo stato invece di aggiornarlo.** `save_state` rilegge, fonde e
  riscrive **lo stesso** commento: due commenti di stato sulla stessa issue e
  non si sa più quale conta.
- **Solo stdlib e Python 3.9.** Il test importa questo modulo col venv del
  progetto. Niente `match`, niente `str | None`, nessuna dipendenza nuova.
