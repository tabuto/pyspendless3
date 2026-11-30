# Fase 2 — La base di conoscenza

**Chi**: **agente principale**. **Non si delega** — vedi "Perché non si delega".
**Dipende da**: Fase 0 (la sezione `kb` esiste e fallisce dicendo cosa manca).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_task29_0.py kb`
esce con **exit code 0**, e le quattro suite di regressione di `CLAUDE.md`
restano verdi.
**File che puoi toccare**: `docs/agentic/` (compreso `runs.md`),
`.claude/agents/triage.md`, `planner.md`, `tasker.md`, `reviewer.md`,
`.claude/skills/{classify-issue,write-plan,split-tasks,run-phase,open-pr}/`,
`.github/ISSUE_TEMPLATE/`, `.github/agent-templates/`. **Nient'altro** — non
`ps-py.md` e `ps-ui.md` (il loro mandato sta nei file di fase, non nel profilo),
non `CLAUDE.md`, non il test.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 1 — Base di
conoscenza per gli agenti".

## Perché non si delega

Qui si scrivono i **mandati** degli esecutori e i **formati** dei loro output.
Un mandato è il metro con cui si giudicherà il lavoro di chi lo riceve:
delegarlo ha lo stesso difetto della Fase 0 — si ottiene un mandato comodo da
rispettare. La decisione D2 dice che le fasi *di un task* le eseguono i `ps-*`;
scrivere che cosa devono fare resta dell'agente principale.

## Cosa produce

| File | Ruolo |
|---|---|
| `docs/agentic/workflow.md` | macchina a stati, comandi, gate: la pagina che si legge per capire il giro |
| `docs/agentic/architecture.md` | mappa dei moduli di `pyspendless3`, per orientare chi pianifica |
| `docs/agentic/definition-of-done.md` | che cosa vuol dire "fatto" qui: exit code, perimetro, regressioni verdi |
| `docs/agentic/runs.md` | il registro dei run: **solo l'intestazione della tabella**, le righe le appende la pipeline (Fase 6) |
| `.claude/agents/triage.md` | classifica: tipo, moduli, complessità S/M/L, rischi, domande |
| `.claude/agents/planner.md` | scrive il piano nel formato del template |
| `.claude/agents/tasker.md` | dal piano a `taskN-spec.md` + `fasi/fase-0..N.md` + checklist |
| `.claude/agents/reviewer.md` | sola lettura: commenta la PR, non la modifica |
| `.claude/skills/*/SKILL.md` | le stesse operazioni richiamabili a mano dal CLI in locale |
| `.github/agent-templates/plan.md` | formato del piano, con il marker di versione |
| `.github/agent-templates/fase-N.md` | formato di un file di fase: Chi, Dipende da, Fatto quando, File che puoi toccare |
| `.github/ISSUE_TEMPLATE/{bug,feature,chore}.yml` | campi strutturati, compreso quello da cui il triage legge la complessità |

## Il mandato

### 1. I profili: metodo, non contenuto

Ogni profilo ha frontmatter con `name` (uguale al nome del file), `description`,
`tools` e `model`, e un corpo che dice **ruolo, input, formato di output rigido e
cose vietate**. Il modello di forma è `.claude/agents/ps-py.md`, che già fa
esattamente questo: *"Questo profilo contiene il metodo; cosa devi fare sta
altrove, e lo leggi prima di scrivere una riga."*

Quattro profili nuovi, non di più. Gli **esecutori** sono `ps-py` e `ps-ui`, che
esistono già: non si creano `ps-agent-qualcosa` per questo task — i nove profili
in `.claude/agents/` che nominano un task sono di task chiusi e sono la prova di
dove porta l'abitudine opposta.

### 2. Gli output hanno un formato, e il formato ha un marker

Il piano è un commento aggiornato in place, con la versione nel marker (D7):

```markdown
<!-- agent:plan v2 -->
## Obiettivo
...
## Fuori scope
...
```

Il marker è il modo in cui il router ritrova **il proprio** commento fra i tuoi.
Due vincoli che il test controlla:

- la forma è esattamente `<!-- agent:plan vN -->`, `N` intero, prima riga del
  commento;
- le sezioni del template sono quelle che `planner.md` promette di produrre —
  template e profilo non possono divergere.

Stessa logica per il template del file di fase: le quattro intestazioni
(**Chi**, **Dipende da**, **Fatto quando**, **File che puoi toccare**) sono i
campi che `run_phases.py` parserà nella Fase 4. Se qui cambiano nome, lì si
rompe il parser.

### 3. `definition-of-done.md` dice una cosa sola

Che "fatto" è un **exit code**, non un giudizio; che il perimetro dei file è
parte del criterio; che le quattro suite di regressione di `CLAUDE.md` devono
restare verdi; e che **un esecutore non modifica il proprio metro** — se un caso
di test gli sembra sbagliato si ferma e lo dice.

Non è una pagina nuova di zecca: è la sezione "Vincoli che valgono per ogni
intervento" di `CLAUDE.md`, riscritta per chi la legge dentro un job di Actions
invece che a inizio sessione. Dove le due divergono, vince `CLAUDE.md`, e lo si
scrive nella pagina.

### 4. `runs.md` nasce vuoto

Solo il titolo e l'intestazione della tabella, con le colonne che la Fase 6
produrrà: issue, fase, profilo, modello, turni, tentativi, escalation, durata,
esito, run. Le righe non le scrive nessuno adesso.

Nota di perimetro: `docs/agentic/` è fra i path protetti dagli esecutori
(`fase-5.md`), **ma `docs/agentic/runs.md` è l'eccezione documentata**, perché
la pipeline ci appende una riga a ogni fase eseguita. L'intestazione la crei
qui; il diritto di scrittura su quel singolo file lo descrive `fase-5.md`.

## Trappole

- **Il template e il profilo che divergono.** È il guasto più probabile di
  questa fase e non si vede subito: il profilo promette una sezione, il template
  non la prevede, e il piano esce incompleto solo al primo run reale. Il test
  confronta i due.
- **Riscrivere `CLAUDE.md` dentro `docs/agentic/`.** Due copie delle stesse
  regole divergono in un mese. Le pagine agentiche rimandano a `CLAUDE.md` e
  ripetono solo quello che serve dentro un job.
- **Toccare `ps-py.md` o `ps-ui.md`.** La tentazione è aggiungere lì "puoi
  lavorare in `.github/scripts/`". Non va lì: va nel file di fase, ed è
  esattamente quello che fa `fase-3.md`.
