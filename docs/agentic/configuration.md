# La configurazione della pipeline

La pipeline agentica è nata dentro questo repo e lo nominava ovunque: l'owner
scritto in `agent_router.py` e in sei `if` del workflow, `pyspendless` in
`run_phases.py`, le quattro suite di regressione in due posti, i path protetti
**ricopiati a mano** in due script con un commento che chiedeva di tenerli
allineati. Dalla issue #15 tutto questo sta in un file solo.

Il codice della pipeline non sa più su quale progetto gira. Lo legge.

## `.agentic/config.json`

| Chiave | Cosa dice | Chi la legge |
|---|---|---|
| `owners` | chi può muovere la pipeline | `agent_router.py` (la guardia nei workflow confronta con `github.repository_owner`) |
| `repo` | `proprietario/nome` | la skill `classify-issue` |
| `package_dir` | la cartella del pacchetto | `run_phases.py` |
| `metro_pattern` | dove sta il metro di una issue, con `{n}` al posto del numero | `run_phases.py`, il presidio, il prompt del tasker |
| `executors` | i subagent che possono eseguire una fase | `planner.md`, `tasker.md`, i template, `run-phase` |
| `agent_tools`, `max_turns` | cosa può usare un esecutore, e per quanti turni | `run_phases.py` |
| `setup` | **un comando** che prepara l'ambiente del progetto | il job `fasi` |
| `regression` | **comandi**, non nomi di file: le suite che devono restare verdi | `run_phases.py`, `run-phase` |
| `protected.always` | ciò che non entra MAI nel perimetro di una fase | `run_phases.py` **e** il presidio |
| `protected.ci_extra` | ciò che in più la PR di un agente non porta | il presidio in CI |
| `protected.exceptions` | le eccezioni dichiarate per nome | il presidio in CI |
| `protected.creatable` | i protetti che un commit fuori fase può *aggiungere* | il presidio in CI |

Tre scelte che hanno una ragione, e che conviene conoscere prima di cambiare il
file.

**`regression` sono comandi, non nomi di file.** Un nome di file obbliga il
codice a sapere con quale interprete e da quale cartella si esegue una suite,
cioè a sapere com'è fatto il progetto: è il riferimento che stavamo togliendo.

**`protected` ha due liste, e la differenza è voluta.** `always` è il perimetro
di una fase: il metro, il contratto approvato al gate, `CLAUDE.md` e il config
stesso non si toccano mai, nemmeno se un file di fase li dichiara. `ci_extra`
sono i percorsi che un mandato *potrebbe* concedere ma che la PR di un agente
non porta comunque (`.github/workflows/`, `docs/agentic/`). Unificare la fonte
non vuol dire appiattire le due viste: la tabella in `test_gh15.py` le fissa
tutte e due, riga per riga.

**Una chiave sconosciuta è un errore.** Nessuna chiave ha un valore di default.
Un refuso come `"regresion"` renderebbe vuota la lista delle regressioni, e una
fase passerebbe senza che nessuna suite abbia girato: esattamente il difetto
che il config dovrebbe impedire. Per lo stesso motivo una regex dei protetti
deve essere ancorata a `^`: senza, è più larga del previsto e nessuno se ne
accorge.

Il config si verifica da sé:

```bash
python3 .github/scripts/agentic_config.py verifica
python3 .github/scripts/agentic_config.py get regression
python3 .github/scripts/agentic_config.py metro 15
```

Il job `route` lo verifica **prima** di decidere qualunque cosa: se mancasse, il
router direbbe "autore non autorizzato" (la lista `owners` sta lì), cioè darebbe
un motivo falso a un comando legittimo.

## Cosa resta nel repo ospite

Il config dice *dove* guardare; il contenuto resta del progetto.

- **I profili degli esecutori** (`.claude/agents/ps-*.md`): il config ne elenca
  i nomi, il perimetro di ciascuno sta nel suo profilo e la tabella sta in
  `CLAUDE.md` → "Delega a subagent".
- **`CLAUDE.md`**: i vincoli di ambiente, stile, isolamento per account e come
  si verifica. La pipeline lo legge, non lo contiene.
- **`docs/agentic/architecture.md`**: è la mappa di *questo* progetto — dove si
  tocca cosa, quali file fanno cosa. È contenuto ospite per costruzione, e
  nominare `ps-py`, `ps-ui` o i file di `pyspendless/` lì dentro è giusto.
- **`.agentic/setup.sh` e `.agentic/seed_ci_db.py`**: come si prepara *questo*
  progetto e come si semina il suo database usa-e-getta. Stanno accanto al
  config, non fra gli script della pipeline, perché sono codice di progetto: era
  l'unico motivo per cui il grep dei riferimenti al progetto avrebbe avuto
  bisogno di un'eccezione.
- **`.github/workflows/ci.yml`**: la CI della PR è del repo ospite. Esegue le
  suite con l'interprete di `setup-python` (il venv non sta nel repo), quindi
  **non** riusa i comandi di `regression`, che sono scritti per l'ambiente
  dell'agente, dove `setup` ha creato il venv. È una duplicazione residua, e
  sapere perché c'è vale più di toglierla a forza.

## Il presidio dei path protetti, e perché serve il config dal branch di base

La CI non esegue il presidio preso dalla PR: lo estrae dal **branch di base** con
`git show`, perché una PR che potesse modificare il proprio controllo lo
modificherebbe per non farsi bocciare. Dalla issue #15 valgono le stesse
ragioni per i tre pezzi: lo script, il lettore del config e **il config**, che
dice quali sono i path protetti. Vengono tutti e tre dalla base, e il percorso
si passa in `AGENTIC_CONFIG`, perché lì il presidio gira da `RUNNER_TEMP`, fuori
dall'albero del repo.

`test_gh15.py`, sezione `uniq`, riproduce quella condizione: tre file in una
cartella qualunque, nessun repo intorno, e il commit di fase che tocca il metro
deve essere ancora bocciato.

## Cosa non fa questa configurazione

Non sposta la pipeline in un repo dedicato: quello è il passo dopo (reusable
workflow + plugin), e questa issue serve a farlo diventare un trasloco di file
invece che un rifacimento. Finché la pipeline sta qui, il giro resta verificabile
sul progetto che l'ha fatta nascere.
