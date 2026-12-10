# Fase 5 — La CI e il perimetro

**Chi**: subagent **`ps-py`** (haiku), perimetro esteso a `.github/`
**per questa fase** (vedi `fase-3.md`).
**Dipende da**: Fase 3 (`security` verde: i vincoli sui workflow sono già
verificati e `ci.yml` deve rispettarli).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_task29_0.py ci`
esce con **exit code 0**, `security` **resta** verde con il workflow nuovo in
più, `kb`, `router` e `phases` restano verdi, e le quattro suite di regressione
di `CLAUDE.md` restano verdi.
**File che puoi toccare**: `.github/workflows/ci.yml`, `CODEOWNERS`,
`.github/scripts/check_protected_paths.py`,
`.github/scripts/seed_ci_db.py`. **Nient'altro** — non
`agent_router.py` né `run_phases.py` (chiusi), non `agent.yml`, non `deploy.yml`,
non `requirements.txt`, non il test.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 4 — Qualità e CI".

## Il mandato

### 1. `ci.yml` — quello che il progetto usa davvero

Scatta sulle PR verso `main`. **Niente pytest e niente ruff**: il progetto non
li usa, e metterli significherebbe aggiungere due dipendenze e un linter che
nessuno ha chiesto. I test sono script con una classe `Checker`, assert
espliciti e `sys.exit(0/1)` (`CLAUDE.md` → "Come si verifica").

I passi:

```yaml
# Python 3.9: e' la versione del venv del progetto e del server.
# Su 3.10+ passerebbero annotazioni che in produzione si rompono.
- uses: actions/setup-python@v5
  with:
    python-version: '3.9'
- run: pip install -r pyspendless/requirements.txt
- run: cd pyspendless && python test/test_task19_0.py
- run: cd pyspendless && python test/test_task22_0.py
- run: cd pyspendless && python test/test_task23_0.py
- run: cd pyspendless && python test/test_task26_0.py
```

più il test del task in corso, se il branch è un `agent/<n>-<slug>`: si ricava
dal nome del branch o dalla cartella `backlog/taskN-0-*/` toccata dalla PR.

Due cose da sapere e **non** da sistemare in questa fase:

- `pyspendless/.venv` **non è nel repo** (`.gitignore`): in CI l'interprete è
  quello di `setup-python`, non `.venv/bin/python`. I comandi di "Fatto quando"
  nei file di fase usano `.venv/bin/python` perché girano in locale o
  nell'esecutore; in CI si usa `python`. È una differenza voluta, va scritta in
  un commento nel workflow.
- `requirements.txt` **non ha versioni pinnate**. In CI questo vuol dire che una
  release a monte può far diventare rossa una PR che non c'entra niente.
  Non si corregge qui — toccare `requirements.txt` richiede una decisione
  esplicita dell'utente (`CLAUDE.md`) e sarebbe un cambio che il server deve
  seguire a mano. Si **segnala** e si va avanti.

### 1b. Il database che serve a `test_task19_0.py`

Verificato il 2026-11-30 su un clone fresco: **`test_task19_0.py` non è uno
script con `Checker` come gli altri.** Usa `unittest` e non usa SQLite
in-memory: fa un `_fake_login` che prende *"il primo utente presente nel DB
locale di sviluppo"*. In CI quel database non esiste, e la suite non si limita a
saltare — solleva `OperationalError: no such table: User` e il run è rosso.

(`CLAUDE.md` dice che il progetto non usa pytest **né unittest**: per questa
suite non è esatto. È un fatto da sapere, non una cosa da correggere qui.)

Non basta lo schema vuoto: il contratto DOM controlla gli attributi `data-*`
che `ps-add-mov.html` rende ciclando su `recurrent_movements`. Senza dati la
pagina è vuota e il contratto risulta "violato" per assenza di dati. Il seme
minimo che la fa passare, in quest'ordine:

1. un `Account` e un `User` (senza utente è uno `SkipTest`, non un errore);
2. un `Wallet` e due `Category` (`expense` e `income`);
3. un `Movement`;
4. una `RecurrentMovement` — **è questa** che popola il `select` da cui il
   contratto legge `data-movement-type`, `data-category-id`, `data-wallet-id`,
   `data-amount`, `data-note`.

Quindi `.github/scripts/seed_ci_db.py`: crea lo schema con
`models.Base.metadata.create_all()` e inserisce quel seme, **solo se manca**
(idempotente). Il percorso arriva da `DATABASE_URL`, che in `ci.yml` punta a un
file usa-e-getta:

```yaml
env:
  DATABASE_URL: sqlite:////tmp/ci.db
# prima delle suite:
- run: python .github/scripts/seed_ci_db.py
```

**Non si tocca `data/pyspendless.db`** e non si legge `.env`: `CLAUDE.md` lo
vieta, e un test che dipende dal database di sviluppo di una persona non è
riproducibile. Con questo seme le quattro suite sono verdi — provato.

### 2. I path protetti

Gli esecutori di fase non possono modificare:

| Path | Perché |
|---|---|
| `pyspendless/test/test_taskN_0.py` del task in corso | è il metro di misura: chi è misurato non tiene il metro |
| `backlog/taskN-0-<slug>/taskN-spec.md` | è il contratto approvato al gate |
| `.github/workflows/` | chi esegue non riscrive le regole di esecuzione |
| `CLAUDE.md` | le convenzioni le cambia l'utente |
| `docs/agentic/` | la documentazione della pipeline, **tranne `runs.md`** |

**L'eccezione**: `docs/agentic/runs.md` è scrivibile, perché la pipeline ci
appende una riga a ogni fase eseguita (Fase 6). È l'unico file dentro
`docs/agentic/` che un run può toccare, e `check_protected_paths.py` deve
dichiararlo esplicitamente — non come effetto collaterale di un prefisso mal
scritto.

Due presidi, non uno:

- `CODEOWNERS` con `@tabuto` su ognuno di quei path: serve a far comparire la
  richiesta di review.
- `.github/scripts/check_protected_paths.py`, chiamato da `ci.yml`, che prende i
  file modificati dalla PR e **fa fallire il check** se ne tocca uno. CODEOWNERS
  da solo chiede una review; questo blocca.

Lo script è una funzione pura più un `main` che legge la lista da `stdin` o da
`git diff --name-only`: così la sezione `ci` del test lo verifica senza rete e
senza un repo finto.

### 2b. L'API e dove gira il controllo

`check_protected_paths.py` espone `protected_violations(changed)`, che
restituisce i path protetti toccati (lista vuota = ok), più un `main` che legge
la lista da `stdin`.

`ci.yml` lo invoca **solo sulle PR dei branch `agent/*`**. Senza quel filtro il
controllo boccia la PR che introduce la pipeline — che per forza tocca
`.github/workflows/` — ed è lo stesso stallo del check obbligatorio attivato
prima della Fase 5 (`fase-1.md`). Sulle PR scritte da te il presidio è
CODEOWNERS: chiede la review, non blocca.

### 3. Il check obbligatorio

Quando `ci.yml` è in `main` e ha girato almeno una volta, si aggiunge `ci` fra i
required status checks di `main`. È il passo rimasto aperto in `fase-1.md`, e lo
fa l'utente.

## Trappole

- **Aggiungere pytest "perché è standard".** Qui no: i test sono script, e un
  `pytest` in `ci.yml` non li raccoglierebbe comunque come test — li eseguirebbe
  come moduli, con esiti sorprendenti.
- **Usare `.venv/bin/python` in CI.** Non esiste in CI. È l'errore che rende
  rosso il primo run e manda a cercare il guasto nel posto sbagliato.
- **Proteggere `docs/agentic/` con un prefisso secco.** Blocca anche `runs.md`
  e la Fase 6 non può scrivere le metriche. L'eccezione va messa prima, ed è
  l'unica.
- **Far passare `ci.yml` senza la guardia sull'autore.** La sezione `security`
  del test guarda **tutti** i workflow tranne `deploy.yml`: se `ci.yml` nasce
  senza `permissions:` esplicito, è la Fase 3 che diventa rossa, e sembra un
  guasto altrui.
