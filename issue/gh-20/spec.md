# gh-20 — Icone: script che rigenera il subset e guardia contro le `bi-*` mancanti

*Cosa e perché.* Dal piano approvato della issue #20 (commento `agent:plan v3`,
con le decisioni D1–D6 del triage). Taglia **M**: una sola fase di
implementazione eseguibile dalla pipeline, più lavoro dell'utente dopo le fasi.
Chiude il punto 1 e i punti 2–4 di `MB-009`.

## Il problema

`bi-hash` è usata in `pyspendless/templates/ps-nav.html:127` (voce **Labels**)
ma `ps-icons.css` non la definisce: la voce mostra uno spazio vuoto, senza
errori. Il subset di `ps-icons.woff2` (59 glifi) è fatto a mano e nulla
controlla che resti allineato alle classi usate.

## Cosa deve succedere

- La voce Labels mostra di nuovo il cancelletto (`bi-hash` = `\f40a`, 60 glifi).
- Uno script `tools/build-icons.py` rigenera subset e CSS dalle classi usate.
- Una guardia (`test_gh20.py`) diventa rossa se una `bi-*` usata non è definita.

## Decisioni chiuse

1. **D1 — font completo**: scaricato dallo script da una fonte fissata nello
   script (zip `bootstrap-icons-1.13.1` dalla release GitHub `twbs/icons`), in
   un percorso `tools/` ignorato da git. Non npm, non versionato. Precedente:
   `tools/build-css.sh` (decisione D2, niente Node).
2. **D2 — `fonttools` e `brotli`** sono strumenti di sviluppo, **fuori da
   `requirements.txt`**. Lo script li controlla e fallisce con un messaggio che
   dice cosa installare. I loro import stanno **dentro le funzioni**.
3. **D3 — la guardia non entra in `ci.yml`**: `.github/workflows/` è protetto in
   ogni commit del branch. Gira come metro della PR; l'ingresso fra le suite di
   regressione è una PR separata dell'utente (come per `test_gh9.py`/`test_gh10.py`).
4. **D4 — la guardia confronta solo CSS e classi usate**, non i codepoint nel
   `woff2` (richiederebbe `brotli` in CI). Quel controllo lo fa lo script su sé.
5. **D5 — nessun bump di `_APP_VERSION`**: resta al rilascio dell'utente, per la
   regola non negoziabile di `CLAUDE.md`.
6. **D6 — `MB-009` si chiude** con questa issue; la riga dell'indice passa a `RISOLTA`.
7. **Sha-256 fissati** (più rigido di `build-css.sh`: qui l'output è un binario
   che nessuno rilegge nel diff):
   - zip `bootstrap-icons-1.13.1.zip` (1.694.584 byte):
     `999021e12fab5c9ede5e4e7072eb176122be798b2f99195acf5dda47aef8fc93`
   - font `bootstrap-icons-1.13.1/fonts/bootstrap-icons.woff` (180.288 byte):
     `f55513b7b591cb84a3b87ff0e34ea24d4831d6fedc22e54b911ca64b5b544a15`
8. Script in **Python** (`tools/build-icons.py`): lo strumento è una libreria
   Python e in `tools/` i `.py` sono la norma; lo zip si apre con `zipfile`.
9. **Contare le mappature del `cmap`** (2.078), non `getGlyphOrder()` (2.077).
   I nomi dei glifi sono i nomi delle icone; `bootstrap-icons.json` dello zip è
   la seconda fonte.

## Fuori scope, di proposito

- Nessuna sostituzione di `bi-hash` con un'altra icona; nessun font completo in `static/`.
- Nessuna modifica ai template (`ps-nav.html:127` è già corretto).
- Nessuna modifica a `.github/workflows/` (D3).
- Nessun controllo delle icone definite ma non usate (oggi zero: il diff va da 59 a 60).
- Nessuna dipendenza in `requirements.txt`; `build-css.sh` non serve
  (`ps-icons.css` non è `ps-tailwind.css`).
- Cache: non è un argomento di questo task. Il font non ha `?v=` e la produzione
  serve `no-cache` con ETag: l'icona compare col deploy, senza bump.

## Passi

| # | Passo | Chi | File |
|---|---|---|---|
| 0 | Il metro `pyspendless/test/test_gh20.py` + `fasi/fase-0.md` | l'utente, al gate | — (non li scrive il job) |
| 1 | `tools/build-icons.py` + righe di `.gitignore` | `ps-py` | `tools/build-icons.py`, `.gitignore` |

Il passo 1 è **l'unica fase**: `run_phases.py` salta la guardia del profilo solo
per `k == 0`, quindi un secondo passo "agente principale" farebbe morire il job
dopo che F1 ha già committato. Il resto è lavoro dell'utente (sotto).

### Dopo le fasi (lavoro dell'utente, fuori dal job)

| # | Cosa | File |
|---|---|---|
| U1 | `.venv/bin/python tools/build-icons.py` con `fonttools` e `brotli`: rigenera subset e CSS | `pyspendless/static/fonts/ps-icons.woff2`, `pyspendless/static/css/ps-icons.css` |
| U2 | Cancellare `ps-icons.woff`, nello **stesso commit** della modifica del `src:` | `pyspendless/static/fonts/ps-icons.woff` (D) |
| U3 | Chiudere `MB-009` (D6) | `backlog/00-task-minor-bugfix.md` |

## Come si verifica

Sezioni del metro (`test_gh20.py`):

- **`scan`**: censimento `bi-[a-z0-9-]+` = **esattamente 60** classi; testo
  puro, niente rete. **Unico "Fatto quando" di F1.**
- **`refuse`**: lo script rifiuta (exit ≠ 0) una classe inesistente; scarica lo
  zip (SHA-256 verificato). Non gate-a F1: una rete che cade non deve causare
  un'escalation (lezione di `agent.yml:285-292`); è però nella corsa completa
  della CI della PR.
- **`css`** / **`files`**: rosse fino a U1/U2, e **devono esserlo**.

```bash
cd pyspendless
.venv/bin/python test/test_gh20.py scan     # rosso prima di F1, verde dopo
.venv/bin/python test/test_gh20.py refuse
.venv/bin/python test/test_gh20.py css      # dopo U1
.venv/bin/python test/test_gh20.py files    # dopo U1+U2
.venv/bin/python test/test_gh20.py          # corsa completa (CI della PR)
.venv/bin/python test/test_task19_0.py
.venv/bin/python test/test_task22_0.py
.venv/bin/python test/test_task23_0.py
.venv/bin/python test/test_task26_0.py
```
