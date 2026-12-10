# Fase 1 — `/version` risponde anche con `python`

**Chi**: subagent **`ps-py`**.
**Dipende da**: `Fase 0` (il metro `test/test_gh10.py` esiste ed è rosso: manca `python`).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_gh10.py`
esce con **exit code 0**, e le quattro suite di regressione di `CLAUDE.md`
restano verdi.
**File che puoi toccare**: `pyspendless/app.py`, `wiki/Home.md`. **Nient'altro** —
non `README.md`, non il test, non `CLAUDE.md`, non `_APP_VERSION`.
**Riferimento**: [spec.md](../spec.md) → "Cosa deve succedere".

> Il lavoro che nasce da una issue sta in `issue/gh-<n>/`: il metro è
> `test/test_gh10.py` e la specifica è `../spec.md`.

## Il mandato

`GET /version` (`pyspendless/app.py`, funzione `version()`, ~145-151) deve
rispondere 200 con:

```python
{'version': _APP_VERSION, 'python': platform.python_version()}
```

1. Aggiungere `import platform` accanto agli altri import stdlib (~righe 22-24).
2. Aggiungere il campo `python` alla risposta di `version()`.
3. Aggiornare la docstring di `version()` (commento in italiano che spiega
   *perché*: leggere l'interprete di produzione senza aprire una console).
4. In `wiki/Home.md:336` la cella `Application version` diventa una descrizione
   di entrambi i campi (versione dell'app e di Python).

## Trappole

- **`version` deve restare identico** (nome, valore, formato): è il passo 6 del
  rilascio e `dev_mcp_check.py:490` lo legge. Il test lo fissa a `_APP_VERSION`.
- **Esattamente due chiavi.** Niente `sys.executable`, percorsi, host o versioni
  di librerie: l'endpoint è pubblico e il test fallisce su una chiave in più.
- **`/version` è nell'allowlist di manutenzione** (`app.py:123`): non toccarla.
- **Python 3.10**: `.venv/bin/python`, mai `python3`.

## Cosa NON fare

- Nessun bump di `_APP_VERSION`, nessun tag, nessun commit di rilascio.
- Nessun alias `/api/version`.
- Nessun refactoring collaterale in `app.py`.
- Non toccare `README.md:106`: resta vero.
- Non modificare il metro: se un caso ti sembra sbagliato, fermati e dillo.
