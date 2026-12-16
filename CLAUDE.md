# CLAUDE.md — Istruzioni di progetto per PySpendless

Guida operativa per l'assistente. Va letta a inizio sessione e rispettata in
tutte le attività su questo repo.

## Regole non negoziabili

- **Mai `git commit` e mai `git push` se non esplicitamente richiesto
  dall'utente.** Fare le modifiche ai file e fermarsi lì; il versionamento lo
  decide l'utente.
- **Mai creare tag git** di propria iniziativa (vedi "Rilascio / Deploy").
- Non toccare `.env`, `.env_pa`, `*.db`: sono ignorati da git e contengono
  dati locali/segreti.
- I segreti restano fuori dal repo (GitHub Actions secrets / file `.env`
  ignorati), mai hardcodati nel codice o nei workflow.

## Struttura dell'applicazione

```
pyspendless/
├── app.py           # entry point + quasi tutte le rotte (pagine e API /api/...)
├── oauth_server.py  # blueprint OAuth2: /oauth/authorize rende ps-oauth-consent.html
├── models.py        # tabelle SQLAlchemy
├── conf.py          # configurazione e costanti (legge .env via python-dotenv)
├── repository.py    # CRUD / logica di accesso dati
├── templates/       # Jinja2, base = ps-base.html
├── static/css/      # ps-tailwind.src.css (sorgente) -> ps-tailwind.css (versionato)
├── static/js/       # ps-ui.js (modal/drawer/tab), ps-theme.js (light/dark)
└── .env / .env_pa   # variabili d'ambiente (NON versionati)

tools/               # build-css.sh, sonde di verifica UI
```

> **`app.py` non ha tutte le rotte.** `oauth_server.py` è un blueprint
> registrato in `app.py:64` e rende un template per conto suo. Cercare
> `render_template` nel solo `app.py` dà un inventario incompleto — è
> esattamente così che `ps-oauth-consent.html` è sfuggito alla pianificazione
> del task19-0, e si è scoperto solo in Fase 9.

Deploy: PythonAnywhere `tabuto.pythonanywhere.com`, working copy server
`/home/tabuto/pyspendless3`.

## Vincoli che valgono per ogni intervento

Valgono sempre: lavoro diretto o delegato a un subagent, task grande o `MB-NNN`.
Finché il 2026-11 stavano scritti solo dentro i profili di agente di task
chiusi (`.claude/agents/ps-labels-py.md` e fratelli), ricopiati a mano sette
volte. Stanno qui.

### Ambiente

- **Il virtualenv è Python 3.10** — `pyspendless/.venv` è 3.10.12, e il
  virtualenv del server (`/home/tabuto/.virtualenvs/my-virtualenv`) è 3.10.12,
  letto in console PythonAnywhere il 2026-12-10. L'interprete di sistema non è
  quello del progetto: si invoca `.venv/bin/python`, mai `python3`.
  > Fino al 2026-12 qui c'era scritto «Python 3.9, oggi 3.9.6». Era una riga
  > vecchia, mai riverificata, e ha avuto un costo: la CI del task29-0 è nata
  > chiedendo ai runner un interprete che Ubuntu 26.04 non offre più, e il
  > workflow è fallito prima di eseguire un test. Una versione scritta qui vale
  > solo con la data in cui è stata letta sulla macchina.
- **Niente `match`, niente `str | None` o `dict[str, int]`** nelle annotazioni
  senza `from __future__ import annotations`. Su 3.10 funzionerebbero: questa
  oggi è una **scelta di stile**, non un vincolo di compatibilità — il codice
  esistente è scritto tutto nell'altra forma e la coerenza vale più della
  sintassi nuova. Si cambia con una decisione esplicita dell'utente, in un
  intervento dedicato, non riga per riga dentro un altro task.
- **Nessuna dipendenza nuova** senza decisione esplicita dell'utente. Il server
  si aggiorna con `git pull` + Reload e non installa niente: una riga in più in
  `requirements.txt` è un passo manuale su PythonAnywhere, non un dettaglio.
- **Nessuna fase di build sul server**: non c'è Node. Vedi "CSS: il passo che si
  dimentica".

### Isolamento per account

Ogni API che tocca dati dell'utente verifica l'appartenenza all'account e **non
si fida di nessun id in input**: si passa dal metodo del repository che filtra
per `account_id` (es. `RecurrentMovementRepository.get_by_id(rm_id,
account_id)`), non da una query scritta sul posto.

Su una risorsa di un altro account si restituisce **404, non 403**: non si
distingue "non esiste" da "non è tuo". È la lezione di
`backlog/task24-0-auth-assessment.md`, che ha trovato 3 findings di priorità
Alta proprio qui.

### Stile

Lo stile del repo, non il proprio: commenti in italiano che spiegano **perché**,
non cosa; docstring su classi e metodi pubblici; **nessun refactoring
collaterale**. Per il modello di forma, guardare `TokenRepository` e
`WalletRepository` in `repository.py`.

Quando una scelta non è coperta né dalla specifica né dai test, non si inventa
una terza via: si prende la più conservativa, si scrive nel commento perché, e
**si segnala**.

### Come si verifica

Il progetto **non usa pytest e non usa unittest**. I test sono script con una
classe `Checker`, assert espliciti, `sys.exit(0/1)` e database SQLite
**in-memory** creati al volo — non toccano mai il database di `.env`. Modello:
`pyspendless/test/test_task26_0.py`.

L'unica eccezione all'in-memory è la prova di concorrenza in
`test_task26_0.py` (sezione `repo`): usa due engine su un **file temporaneo
usa-e-getta**, cancellato dal test. Serve perché l'engine in-memory con
`StaticPool` tiene una sola connessione DBAPI, quindi due "sessioni" sono la
stessa transazione e lo stesso spazio di savepoint: una corsa fra due worker
non si può simulare lì. Se serve di nuovo, il modello è `file_factory()` in
quel file.

Un test per task, a sezioni selezionabili, così che una fase abbia come criterio
di "fatto" un **exit code** e non un giudizio:

```bash
cd pyspendless
.venv/bin/python test/test_task26_0.py repo     # una sezione
.venv/bin/python test/test_task26_0.py          # tutte
```

Suite di regressione verde in CI al 2026-12-10, su Python 3.10 — queste quattro
non devono passare da verde a rosso. Dal task29-0 girano da sole su ogni PR
verso `main` (`.github/workflows/ci.yml`), su un database usa-e-getta seminato
da `.agentic/seed_ci_db.py`:

```bash
cd pyspendless
.venv/bin/python test/test_task19_0.py
.venv/bin/python test/test_task22_0.py
.venv/bin/python test/test_task23_0.py
.venv/bin/python test/test_task26_0.py
```

`test_task19_0.py` **legge** il database di `.env` invece di crearselo: in
locale è rosso con `no such table: User` se quel database è vuoto o assente, ed
è una questione di ambiente, non una regressione. Le altre tre sono
autosufficienti. In CI il problema non esiste perché il seme gira prima.

`test/test_task1_3.py` **non esiste più** (rimosso il 2026-12-10, MB-014): era
uno script dimostrativo senza assert e senza `sys.exit`, quindi dava exit 0
qualunque cosa accadesse, e apriva il database di `.env` scrivendoci davvero.
Un file in `test/` che dà sempre 0 è peggio di un file assente.

**Quello che misurava resta scoperto**: `UserRepository.create_user_from_oauth`
— whitelist, creazione di account e categorie al primo login — non ha nessun
test. È la issue #9. Chi tocca quel codice non ha una rete: se ne scrive una, il
modello è `test_task26_0.py` e il database è in-memory.

## File `.md` di progetto e ordine di lettura

Non c'è caricamento automatico oltre a questo file. Quando l'utente chiede di
**implementare un task o un bugfix**, l'ordine è:

1. **Il file indicato dall'utente**:
   - `backlog/taskN-0.md` — task strutturato (obiettivo, analisi, implementazione,
     casi limite, "File toccati", test).
   - `backlog/00-task-minor-bugfix.md` — registro permanente delle evolutive/bug
     minori; leggere la voce `MB-NNN` indicata **e** la sezione "Convenzioni" in
     testa al file.
2. **I file sorgente elencati** nella sezione "File toccati" / "Dove" della voce,
   ai riferimenti puntuali (`app.py:NNN`, `templates/....html`).
3. **Altri `.md` solo se la voce li richiama** (es. aggiornare
   `backlog/features.md`).

Riferimento (letti solo se servono a un vincolo specifico):

| File | Contenuto |
|---|---|
| `backlog/features.md` | backlog features, tabella Task/Descrizione/Stato |
| `backlog/00-task-minor-bugfix.md` | registro evolutive/bug minori (`MB-NNN`) |
| `backlog/bugfix.md` | note bugfix storiche |
| `pyspendless/SPECS.md` | specifiche funzionali originali |
| `pyspendless/README.md` | setup ambiente, deploy |
| `pyspendless/migrations/*.md` | procedura di migrazione dati |
| `prompt.md` | prompt iniziale di generazione del progetto (storico) |

## Convenzioni di backlog

- Task grande (modello dati, migrazione, > 2-3 file) → nuovo `backlog/taskN-0.md`
  con numerazione progressiva (ultimo: `task23-0-oauth-alexa.md`).
- Intervento piccolo → voce `MB-NNN` in `backlog/00-task-minor-bugfix.md`
  (ID progressivo, mai riusato; stato `APERTA → IN CORSO → RISOLTA/SCARTATA`;
  alla chiusura spostare il blocco in "Risolte" con data e file toccati).
- Le nuove feature/task vanno registrate anche in `backlog/features.md`.
- Task grande → una **cartella** `backlog/taskN-0-nome/` con `taskN-spec.md`
  (*cosa e perché*) e `fasi/fase-0.md … fase-N.md` (*chi fa cosa e come si
  verifica*). Modello: `backlog/task26-0-labels/`,
  `backlog/task27-0-ricorrenti-attese/`.
- **Il lavoro che nasce da una issue GitHub** (pipeline agentica del task29-0)
  non sta in `backlog/`: sta in **`issue/gh-<n>/`**, con `spec.md`,
  `fasi/fase-0.md … fase-N.md`, e il metro in
  `pyspendless/test/test_gh<n>.py`. `<n>` è il numero della issue, l'unico
  identificatore presente in ogni passo (il branch è `agent/<n>-<slug>`, lo
  stato vive in un commento della issue): `run_phases.py` ricava la cartella da
  quel numero invece di cercarla. Il giro completo è in
  `docs/agentic/workflow.md`. In `backlog/` resta la voce `MB-NNN` o la riga in
  `features.md`, che sono il registro di quello che si è fatto.

## Delega a subagent

L'utente chiede che gli sviluppi siano **delegati a subagent, preferibilmente su
Haiku**, tenendo per l'agente principale la progettazione dei criteri, la
verifica visiva e il giudizio. È il modello che ha funzionato nel task19-0.

Due agenti **durevoli**, non legati a un task:

| Agente | Perimetro |
|---|---|
| `ps-py` | Python: `models.py`, `repository.py`, `app.py`, moduli puri |
| `ps-ui` | presentazione: template Jinja, JavaScript inline, `static/js/` |

Il loro mandato **non** sta nel profilo: sta nel file di fase
(`backlog/taskN-0-*/fasi/fase-N.md`), che dice quali file si possono toccare,
quali trappole evitare e quale sezione di test deve diventare verde. I profili
portano solo il metodo. Per questo non si creano agenti nuovi a ogni task — i
nove in `.claude/agents/` che nominano un task (`ps-markup`, `ps-labels-py`,
`ps-i18n-*`, …) sono di task chiusi e restano come storia.

Due regole che rendono la delega sensata:

1. **Il metro di misura si scrive prima, e non si delega.** La fase 0 di ogni
   task produce il test (`test/test_taskN_0.py`, o `test/test_gh<n>.py` se il
   lavoro nasce da una issue) e i file di fase, *prima* di qualunque
   riga di implementazione. Delegare a un subagent la scrittura del proprio
   metro è il modo più diretto di ottenere un metro che dice sempre "fatto".
2. **Un subagent non modifica il metro.** Se un caso di test gli sembra
   sbagliato, si ferma e lo dice.

Nella pipeline agentica questa seconda regola è un presidio in CI, non una buona
intenzione: sul branch di una issue il metro si può **aggiungere** in un commit
qualunque, ma per **modificarlo** il soggetto del commit deve cominciare con
`[gate]` — è il modo in cui chi tiene il metro si dichiara. Senza quel prefisso
la CI boccia la PR. Vedi `docs/agentic/workflow.md`, "Il passo che non è
automatico".

## Rilascio / Deploy

> **Il deploy è MANUALE.** La GitHub Action `.github/workflows/deploy.yml` è
> **disabilitata**: l'account PythonAnywhere è gratuito e non consente l'uso delle
> API (`consoles/send_input`, `webapps/reload`), su cui il workflow si basa
> interamente. È questa la causa del run fallito sul tag `v0.1.7`. Il file del
> workflow resta in repo come riferimento per un'eventuale riattivazione su un
> piano a pagamento; descrizione originale in `backlog/task18-0.md`.

Il tag `vX.Y.Z` resta la convenzione per marcare le release, ma **non innesca
nulla**: dopo il push va eseguito a mano l'aggiornamento sul server.

**Procedura di rilascio (solo su richiesta esplicita dell'utente):**

0. **Compilare il CSS**: `./tools/build-css.sh`, poi verificare che
   `pyspendless/static/css/ps-tailwind.css` sia aggiornato e **staged**.
   Vedi "CSS: il passo che si dimentica" qui sotto.
1. Bump di `_APP_VERSION` in `pyspendless/app.py` (semver) — vedi voce MB-003.
2. `git commit` delle modifiche.
3. `git tag vX.Y.Z` con la stessa versione di `_APP_VERSION`.
4. `git push && git push --tags`.
5. **Passo manuale sul server** (non automatizzabile da qui): console Bash su
   PythonAnywhere → `cd /home/tabuto/pyspendless3` → `git pull` (o
   `git checkout vX.Y.Z`) → poi **Reload** della web app dalla tab *Web*.
6. Verifica: `GET https://tabuto.pythonanywhere.com/version` deve riportare la
   versione appena rilasciata.

### CSS: il passo che si dimentica

Dal task19-0 la presentazione gira su **Tailwind**, compilato da
`pyspendless/static/css/ps-tailwind.src.css` a `ps-tailwind.css`. Sul server
non c'è Node e non c'è una fase di build: **l'output compilato è versionato**,
esattamente come lo era `adminlte.css` prima.

Quindi, ogni volta che si tocca un `class="..."` in un template o una regola
nel `.src.css`:

```bash
./tools/build-css.sh
```

Il binario è `tools/tailwindcss` (CLI standalone, nessun `package.json`); lo
script fallisce apposta se l'output scende sotto i 5 KB o se git lo ignora.

**Se ci si dimentica**, in produzione finisce il CSS vecchio: le classi nuove
non hanno stile, ma **l'app funziona** — fallimento degradato, non rotto. Il
modo di accorgersene prima è che `git status` resti pulito dopo una build:
se la build cambia il file, il commit era incompleto.

L'assistente esegue questi passi **solo** se l'utente lo chiede esplicitamente.
Al termine di un task, se le modifiche sembrano da rilasciare, **proporre** la
procedura e attendere conferma — non eseguirla d'iniziativa.
