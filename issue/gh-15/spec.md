# gh-15 — Configurazione esterna della pipeline agentica

**Issue**: [#15](https://github.com/tabuto/pyspendless3/issues/15) · **Metro**:
`pyspendless/test/test_gh15.py` · **Doc**: `docs/agentic/configuration.md`

Primo passo per riusare la pipeline del task29-0 su altri repo: i riferimenti a
questo progetto escono dal codice e passano in `.agentic/config.json`. La
pipeline resta qui e si comporta come prima.

> **Eseguita fuori pipeline**, come la issue stessa prevede: il lavoro tocca
> `.github/workflows/` e `docs/agentic/`, che sono path protetti per un agente.
> Non c'è nessuna fase delegata, quindi non c'è nessun `fasi/`: il metro e il
> lavoro li ha scritti l'agente principale in locale, e il branch non si chiama
> `agent/*` apposta — su un branch `agent/*` il presidio della CI boccerebbe
> questa PR, correttamente.

## Decisioni chiuse

**D1 — La guardia sull'autore nei workflow confronta con
`github.repository_owner`.** La issue proponeva l'output del job `route` oppure
`vars.AGENT_OWNERS`; nessuna delle due è stata scelta. Il motivo: un `if:` a
livello di job viene valutato **prima del checkout**, quindi non può leggere un
file, e `vars.AGENT_OWNERS` sposterebbe la configurazione *fuori* dal repo —
l'opposto di quello che la issue chiede — con in più un modo silenzioso di
rompere tutto (variabile non creata sul repo nuovo → la pipeline smette di
rispondere senza dire perché). `github.repository_owner` GitHub lo conosce da
sé, non sta in nessun file e su un repo nuovo è già giusto. La lista completa
degli autorizzati resta `owners` nel config, dove la legge il router: la guardia
del workflow è il filtro grossolano, il router è il controllo vero.

**D2 — `regression` sono comandi, non nomi di file.** Come chiede la issue. Un
nome di file costringe `run_phases.py` a sapere con quale interprete e da quale
cartella si esegue una suite.

**D3 — `protected` ha due liste, non una.** `always` (il perimetro di una fase)
e `ci_extra` (ciò che in più la PR di un agente non porta). La differenza fra i
due presidi era già voluta e documentata nella tabella di `test_task29_0.py`:
unificare la *fonte* non vuol dire appiattire le *viste*. Il metro fissa la
tabella intera, riga per riga, in tutte e due le colonne.

**D4 — Il percorso del metro si dice in un posto solo.** `metro_pattern` con
`{n}`; la regex del presidio e la voce fra i `creatable` si **ricavano** da
quello (`metro_regex`, `creabili`), invece di essere riscritte.

**D5 — Una chiave sconosciuta è un errore, e nessuna chiave ha un default.** Un
refuso (`"regresion"`) svuoterebbe le regressioni e una fase passerebbe senza
che nessuna suite abbia girato: è il difetto che il config dovrebbe impedire,
non introdurre. Stessa ragione per cui una regex dei protetti deve essere
ancorata a `^`.

**D6 — `seed_ci_db.py` si sposta in `.agentic/`.** Sa le tabelle e i dati di
pyspendless: è codice **di progetto**, non della pipeline. Tenerlo in
`.github/scripts/` era l'unico motivo per cui il grep di accettazione avrebbe
avuto bisogno di un'eccezione. Con `.agentic/setup.sh` accanto, il confine è
reale invece che argomentato.

**D7 — `setup` esporta in `GITHUB_ENV` ciò che serve ai passi successivi.**
`DATABASE_URL` non sta più nel workflow: è il progetto a sapere che legge quella
variabile. Fuori da GitHub Actions lo script resta usabile e la variabile vale
solo per sé.

**D8 — `.agentic/` è protetto per intero**, non solo `config.json`: altrimenti
una fase potrebbe riscrivere `setup.sh` e saltare il seme, o accorciare le
regressioni passando dal setup invece che dal config.

## Dove il criterio della issue è stato corretto

«I test esistenti della pipeline restano verdi» **non poteva valere alla
lettera**: `test_task29_0.py` fissava proprio i letterali che questa issue
toglie — l'owner nei workflow, l'elenco delle suite come nomi di file, i tre
step di ambiente del job `fasi`, il percorso del seme. Sette controlli su 128.
Sono stati riscritti perché pretendano la **stessa proprietà** nel posto in cui
è finita: la guardia c'è ancora su ogni job ma senza nomi a mano; le regressioni
coprono ancora le quattro suite ma dentro i comandi; il seme viene ancora prima
delle fasi, ma si guarda `setup.sh`. Il comportamento verificato è identico; a
cambiare è dove si verifica.

## Fuori scope

Lo spostamento in un repo dedicato (reusable workflow + plugin). E `ci.yml` non
riusa `regression`: in CI l'interprete è quello di `setup-python` e il venv non
sta nel repo, mentre i comandi di `regression` sono scritti per l'ambiente
dell'agente, dove `setup` il venv lo crea. È una duplicazione residua,
dichiarata in `configuration.md`.
