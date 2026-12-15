# La mappa di PySpendless

Serve a chi pianifica: capire **dove si tocca cosa** prima di scrivere un piano.
Non sostituisce la lettura dei file, e non ripete i vincoli di
[`CLAUDE.md`](../../CLAUDE.md).

Numeri rilevati sul repo, non a memoria. Si rifanno con `wc -l` e `grep -c`:
invecchiano, e un numero invecchiato è meglio di un'impressione.

## I moduli

| File | Righe | Cosa c'è |
|---|---|---|
| `pyspendless/app.py` | ~3100 | entry point e **81 rotte**, di cui 44 sotto `/api/` |
| `pyspendless/repository.py` | ~2600 | 13 classi di accesso dati, una per aggregato |
| `pyspendless/mcp_server.py` | ~1060 | server MCP (strumenti per assistenti esterni) |
| `pyspendless/oauth_server.py` | ~370 | blueprint OAuth2, **5 rotte proprie** |
| `pyspendless/labels.py` | ~350 | modulo puro: parsing e normalizzazione delle label |
| `pyspendless/report_pdf.py` | ~330 | generazione PDF dei report |
| `pyspendless/models.py` | ~250 | 12 tabelle SQLAlchemy |
| `pyspendless/conf.py` | ~200 | configurazione, costanti, funzioni SQL registrate |
| `pyspendless/report_charts.py` | ~160 | grafici dei report |

Le 12 tabelle: `Account`, `User`, `Wallet`, `CategoryTemplate`, `Category`,
`emailWhitelist`, `Movement`, `USER_GROUP`, `GroupMembership`,
`RecurrentMovement`, `Token`, `Label`.

Le 13 classi di repository: `UserRepository`, `AccountRepository`,
`WalletRepository`, `CategoryRepository`, `LabelRepository`,
`MovementRepository`, `GroupRepository`, `TokenRepository`, `StatsRepository`,
`AdminRepository`, `RecurrentMovementRepository`, `ReportRepository`, più
`UnauthorizedError`.

Presentazione: 23 template Jinja (`ps-base.html` è la base, `ps-nav.html` la
navigazione, `_styleguide.html` la vetrina dei componenti), tre file JS
(`ps-ui.js` per modal/drawer/tab, `ps-theme.js` per light/dark, `ps-labels.js`),
e un solo CSS compilato: `ps-tailwind.src.css` → `ps-tailwind.css`, **versionato**
perché sul server non c'è Node.

## Dove si tocca cosa

| Se il piano dice… | I file sono |
|---|---|
| nuovo campo su un'entità | `models.py` + migrazione in `pyspendless/migrations/` + `repository.py` + `app.py` + template + test |
| nuova API | `app.py` (rotta) + `repository.py` (il metodo che filtra per account) |
| nuovo filtro o aggregazione | `repository.py`, spesso `StatsRepository` o `ReportRepository` |
| cambio di una pagina | `templates/ps-*.html` + `static/js/` + `./tools/build-css.sh` |
| logica pura riusabile | un modulo nuovo accanto a `labels.py`, non una funzione in `app.py` |
| strumento per assistenti esterni | `mcp_server.py` |

Chi esegue: il Python è di `ps-py`, la presentazione (template, JS, CSS) è di
`ps-ui`. Una fase che tocca entrambi è due fasi. (Questo file è la mappa di
*questo* progetto: nominare gli esecutori e i file di `pyspendless/` qui dentro
è giusto. Il confine fra ciò che è configurazione della pipeline e ciò che è
contenuto del repo ospite sta in [configuration.md](configuration.md).)

## Le quattro trappole che costano più tempo

1. **`app.py` non ha tutte le rotte.** `oauth_server.py` è un blueprint
   registrato in `app.py` e rende `ps-oauth-consent.html` per conto suo.
   Cercare `render_template` nel solo `app.py` dà un inventario incompleto: è
   così che quel template è sfuggito alla pianificazione del task19-0 e si è
   scoperto in Fase 9.
2. **Il CSS è un passo di build che si dimentica.** Si tocca un `class="..."`,
   si dimentica `./tools/build-css.sh`, e in produzione finisce il CSS vecchio:
   le classi nuove non hanno stile ma l'app funziona. Fallimento degradato,
   quindi nessuno se ne accorge.
3. **Gli oggetti SQLAlchemy dopo `db.close()` sono detached.** I dict da
   serializzare si costruiscono **dentro** il `try`. Dentro un
   `except Exception` generico, un `DetachedInstanceError` diventa un 500 muto.
4. **Il progetto si importa in due modi**: piatto (dev server, test) e come
   package (WSGI su PythonAnywhere). Un import senza fallback relativo passa i
   test e si rompe in produzione su ogni pagina che tocca il DB.

## Come si verifica, in breve

Niente pytest e niente unittest: script con una classe `Checker`, assert
espliciti, `sys.exit(0/1)`, SQLite **in-memory**. Un test per task, a sezioni
selezionabili, così che una fase abbia come criterio di "fatto" un exit code.
I dettagli e le quattro suite di regressione stanno in `CLAUDE.md`
("Come si verifica") e in [`definition-of-done.md`](definition-of-done.md).

`pyspendless/test/test_task1_3.py` è stato **rimosso** il 2026-12-10 (MB-014):
non aveva assert né `sys.exit`, quindi dava exit 0 qualunque cosa accadesse, e
apriva il database di `.env` scrivendoci davvero.

Il flusso che mostrava — whitelist e creazione di account e categorie al primo
login, `UserRepository.create_user_from_oauth` — **non ha copertura**: issue #9.

In `tools/` ci sono 13 script di supporto (build del CSS, sonde UI, controlli di
parità): si guardano prima di scriverne uno nuovo.

## Il backlog

- Task grande → cartella `backlog/taskN-0-<slug>/` con `taskN-spec.md`
  (*cosa e perché*) e `fasi/fase-0.md … fase-N.md` (*chi fa cosa*). Modelli:
  `task26-0-labels/`, `task27-0-ricorrenti-attese/`.
- Intervento piccolo → voce `MB-NNN` in `backlog/00-task-minor-bugfix.md`.
- Ogni task nuovo va registrato anche in `backlog/features.md`.
- La numerazione è progressiva e non si riusa. L'ultimo è il **task29-0**,
  che è questa pipeline.
