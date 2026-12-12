# Fase 0 — Metro di misura

**Chi**: agente principale (non si delega: chi è misurato non tiene il metro)
**Dipende da**: niente
**Fatto quando**: cd pyspendless && .venv/bin/python test/test_gh10.py
**File che puoi toccare**: `pyspendless/test/test_gh10.py` — **Nient'altro**

Questa fase non la esegue il job: `run_phases.py` carica F0, la tiene nel grafo
delle dipendenze e salta la sua esecuzione. Il metro lo eseguono i "Fatto
quando" delle fasi e la CI della PR.

## Cosa misura

Sette controlli su `GET /version`, in `pyspendless/test/test_gh10.py`:

| # | Controllo | Perché |
|---|---|---|
| 1 | risponde `200` | l'endpoint non si rompe |
| 2 | il corpo è un oggetto JSON | idem |
| 3 | le chiavi sono **esattamente** `version` e `python` | un endpoint pubblico e senza autenticazione non accumula dati d'ambiente |
| 4 | `version` è identico a `_APP_VERSION` | è il passo 6 del rilascio e `dev_mcp_check.py:490` lo interroga |
| 5 | `python` è `platform.python_version()` dell'interprete che esegue il test | la proprietà utile è che riporti *il proprio* interprete |
| 6 | `python` non contiene spazi né separatori di percorso | `sys.version` porta compilatore e data di build, `sys.executable` l'albero del filesystem: la issue li vieta |
| 7 | `app.py` contiene la chiamata `platform.python_version()` | senza questo, `'python': '3.10.12'` scritto a mano passa tutto il resto |

## Stato al gate

Rosso, 3 superati e 4 falliti: mancano la chiave, il valore, la forma del
valore e la chiamata. I due verdi sono quelli che devono **restare** verdi
(`200` e `version` intatto).

## Mutazioni uccise

Verificate impiantando cinque implementazioni in `app.py` e rimettendo a posto
l'albero dopo ognuna:

| Mutante | Esito |
|---|---|
| implementazione corretta | 7 su 7 verdi |
| `platform.python_version() + ' (' + platform.python_compiler() + ')'` | uccisa da 5 e 6 |
| campo in più (`'piattaforma': platform.system()`) | uccisa da 3 |
| `'python': '3.10.12'` costante, uguale per caso all'interprete locale | uccisa **solo** da 7 |
| i due campi scambiati | uccisa da 4 e 5 |
