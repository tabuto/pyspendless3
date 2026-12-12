# gh-10 — `/version` riporta anche la versione di Python

*Cosa e perché.* Dal piano approvato della issue #10 (commento `agent:plan v2`,
con le risposte del triage). Taglia **S**: una sola fase di implementazione,
registro `MB-015` in `backlog/00-task-minor-bugfix.md`.

## Il problema

`GET /version` (`pyspendless/app.py:145`) risponde `{"version": "0.4.1"}`. Per
sapere quale interprete esegue l'app in produzione oggi serve una console Bash su
PythonAnywhere. Il 2026-12-10 la riga di `CLAUDE.md` diceva Python 3.9.6 da mesi,
mai riverificata, e ha fatto nascere una CI che chiedeva ai runner un interprete
che Ubuntu 26.04 non offre più.

## Cosa deve succedere

```json
{"version": "0.4.1", "python": "3.10.12"}
```

`python` è `platform.python_version()`, letto a ogni richiesta o all'avvio
(indifferente). Dopo ogni Reload la versione si legge con un `curl`.

## Decisioni chiuse

1. Il test confronta `python` con `platform.python_version()` dell'interprete che
   lo esegue, **non** con un valore fisso: in CI e in locale è diverso da
   produzione.
2. Si aggiorna `wiki/Home.md:336` (la cella "Application version" diventa
   incompleta). `README.md:106` resta vero e **non si tocca**.
3. Nessun alias `/api/version` (già scartato in MB-003).
4. Il registro è `MB-015` (MB-014 è già usata).

## Fuori scope, di proposito

- Altri dati d'ambiente: niente `sys.executable`, percorsi, host, versioni di
  Flask o SQLAlchemy. Il corpo ha **esattamente** due chiavi.
- `version` non cambia (nome, valore, formato): è il passo 6 del rilascio e
  `dev_mcp_check.py:490` lo legge. `_APP_VERSION` non si tocca, nessun bump,
  nessun tag.
- Nessuna migrazione, template, CSS (quindi niente `tools/build-css.sh`),
  dipendenza (`platform` è stdlib).

## Passi

| # | Passo | Chi | File |
|---|---|---|---|
| 0 | Il metro `pyspendless/test/test_gh10.py` + `fasi/fase-0.md` | l'utente, al gate | — (non li scrive il job) |
| 1 | `import platform`, campo `python`, docstring; cella del wiki | `ps-py` | `pyspendless/app.py`, `wiki/Home.md` |

Il metro deve essere **rosso** prima della fase 1 e **verde** dopo. `/version`
non apre nessuna connessione al database: non servono DB in-memory né monkeypatch
di `get_db_session` (import di `app` + `test_client` danno 200). Il test non deve
dipendere dallo stato di manutenzione (`/version` è nell'allowlist, `app.py:123`).

## Come si verifica

```bash
cd pyspendless
.venv/bin/python test/test_gh10.py     # rosso prima della fase 1, verde dopo
.venv/bin/python test/test_task19_0.py # in locale rosso se il DB di .env è vuoto: ambiente
.venv/bin/python test/test_task22_0.py
.venv/bin/python test/test_task23_0.py
.venv/bin/python test/test_task26_0.py
```

`git diff --stat` della fase limitato a `pyspendless/app.py` e `wiki/Home.md`.

Dopo il deploy (manuale, solo su richiesta): `curl https://tabuto.pythonanywhere.com/version`
deve riportare `version` e `python`.
