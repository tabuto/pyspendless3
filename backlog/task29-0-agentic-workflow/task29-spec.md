# Task 29 — Pipeline agentica issue → PR

Fonte: documento *"Piano: pipeline agentica issue → PR su pyspendless3"* (2026-11-29).
Aggiornato il 2026-11-30 con le decisioni D1–D7 (vedi "Registro delle decisioni").

Obiettivo: portare su `pyspendless3` una pipeline in cui una issue viene
classificata, pianificata, scomposta in task e implementata da agenti, con un
gate umano fra ogni step. Merge e deploy restano manuali.

## Scelte architetturali

Ogni step parte solo con un comando esplicito dell'utente; merge e deploy restano manuali.

- **Motore**: GitHub Actions + `anthropics/claude-code-action`, coerente con Claude Code CLI
  usato in locale. Auth: `CLAUDE_CODE_OAUTH_TOKEN` del piano **Pro** (D5); i limiti d'uso
  sono quindi condivisi con il lavoro interattivo.
- **Orchestrazione**: macchina a stati sulla issue tramite label, in un **dispatcher unico**
  (`.github/workflows/agent.yml` + `.github/scripts/agent_router.py`, D6); un job per stato
  e nessuno step parte in automatico dopo il precedente.
- **Gate umani**: tra uno step e l'altro decide solo l'utente, con comandi nei commenti
  (`/approve`, `/revise`, `/abort`).
- **Esecutori**: le fasi le eseguono i subagent durevoli `ps-*` già in repo, ognuno con il
  modello del proprio profilo — tendenzialmente haiku (D2). Nessun agente "implementer"
  unico, nessun agente nuovo per task.
- **Fonte di verità**: piano e checklist nella issue; spec e file di fase versionati in
  `backlog/taskN-0-<slug>/`, che **restano in repo anche dopo il merge** (D3); codice nel
  branch `agent/<n>-<slug>`; merge su `main` e deploy manuali, il deploy resta il tag `v*`.

## Macchina a stati (label)

Un solo stato `agent:*` attivo per volta; la transizione la fa uno script deterministico,
non l'LLM. 6 stati agente, 1 passo manuale.

```
agent:go             --/approve-->  agent:triaged      --/approve-->  agent:plan-review
(label messa da te)                 (classificazione)                 (piano da validare)
                                                                               |
                                                                           /approve
                                                                               v
                                                                      agent:tasks-review
                                                                      (checklist, branch
                                                                       agent/<n>-<slug>,
                                                                       PR draft)
                                                                               |
                                                                           /approve
                                                                               v
agent:pr-review      <--tutte-----  agent:implementing
(PR ready, /fix)        le fasi      (una fase per volta,
       |                 verdi        commit [#n][F<k>])
  approvi tu
       v
Merge e tag v*
(manuali, tuoi)
```

`agent:blocked` / `agent:aborted` da qualsiasi stato: `/retry` per riprendere,
`/abort` per chiudere.

Nessuno step parte senza un `/approve`. `/revise` rigenera lo step corrente;
lo stato non avanza.

Gli stati intermedi `agent:planning`, `agent:tasking` segnalano il lavoro in corso
tra un gate e l'altro.

## Fase 0 — Prerequisiti e sicurezza

1. Creare label e secret; permessi minimi per job (`issues: write`, `contents: write`,
   `pull-requests: write` solo dove servono).
2. **Guardia sull'autore** in ogni workflow: `github.event.sender.login == 'tabuto'`,
   sia sull'aggiunta della label sia sui comandi nei commenti.
3. Branch protection su `main`: niente push diretti, PR obbligatoria, CI verde.
4. Per issue: `concurrency: agent-issue-<n>`, `timeout-minutes` e `--max-turns` per
   limitare costi e loop.
5. Difesa da prompt injection: il testo della issue è un dato, non un'istruzione;
   strumenti in allowlist (`--allowedTools`), nessun accesso di rete arbitrario.

**Criterio di uscita:** la label `agent:go` messa da un altro account non fa partire niente.

## Fase 1 — Base di conoscenza per gli agenti

```
CLAUDE.md                    # convenzioni, stack, comandi test, regole d'oro
docs/agentic/
  workflow.md                # macchina a stati, comandi, gate
  architecture.md            # mappa moduli pyspendless3
  definition-of-done.md
.claude/agents/
  triage.md  planner.md  tasker.md  reviewer.md   # ruoli della pipeline
  ps-py.md  ps-ui.md                              # esecutori durevoli, già in repo
.claude/skills/
  classify-issue/  write-plan/  split-tasks/  run-phase/  open-pr/
.github/workflows/agent.yml  # dispatcher unico, un job per stato
.github/scripts/
  agent_router.py            # parser dei comandi, guardie, transizioni di stato
  run_phases.py              # ordina ed esegue le fasi, commit e checklist
.github/ISSUE_TEMPLATE/      # bug / feature / chore con campi strutturati
.github/agent-templates/     # formato atteso degli output (plan.md, fase-N.md)
```

- Ogni subagent ha ruolo, input, formato di output rigido (Markdown a sezioni fisse con
  marker `<!-- agent:plan vN -->`) e cose vietate.
- Gli esecutori di fase sono i **`ps-*` già in repo** (`ps-py` per il Python, `ps-ui` per
  la presentazione): il mandato sta nel file di fase, non nel profilo, e il modello è
  quello del profilo (D2). È la regola di `CLAUDE.md`, "Delega a subagent".
- Le skill sono riusabili anche in locale con Claude Code CLI, per sviluppare e debuggare
  fuori dalla CI.

**Criterio di uscita:** in locale, `claude` con il subagent `triage` su una issue di
esempio produce un output conforme al template.

## Fase 2 — Workflow per step

Un dispatcher unico (`agent.yml`) con un job per stato.

1. **Triage** (trigger: `issues.labeled == agent:go`)
   - Output: tipo (bug/feature/refactor/chore), moduli toccati, complessità S/M/L,
     rischi, domande aperte.
   - Informazioni mancanti: `agent:blocked` con le domande, in attesa della risposta
     dell'utente.
2. **Piano** (trigger: `/approve` in stato `triaged`)
   - Output: obiettivo, approccio, file impattati, modifiche al modello dati, strategia
     di test, rollback, fuori scope.
   - Un **unico commento aggiornato in place** a ogni revisione; la versione sta nel
     marker `<!-- agent:plan vN -->` (D7).
3. **Task** (trigger: `/approve` in stato `plan-review`)
   - Apre il branch `agent/<n>-<slug>` e una **PR draft** verso `main` (D4): la
     pianificazione è versionata e leggibile come diff prima che parta una riga di
     implementazione.
   - **Complessità S**: voce `MB-NNN` in `backlog/00-task-minor-bugfix.md` e checklist
     nella issue, eseguita dall'**agente principale**. Nessuna cartella di task, nessuna
     delega.
   - **Complessità M/L**: cartella `backlog/taskN-0-<slug>/` con
     - `taskN-spec.md`, derivato dal piano approvato;
     - `fasi/fase-0.md … fase-N.md` nel formato già in uso — **Chi**, **Dipende da**,
       **Fatto quando**, **File che puoi toccare**, più il riferimento alla issue `#n`;
     - una riga in `backlog/features.md`.
   - La **fase 0** (`pyspendless/test/test_taskN_0.py`, il metro di misura) la scrive
     l'**agente principale**: non si delega.
   - Checklist nella issue: una voce per fase, ognuna con il link al proprio file di
     fase (D1).
4. **Implementazione** (trigger: `/approve` in stato `tasks-review`)
   - `.github/scripts/run_phases.py` ordina le fasi per **"Dipende da"** e le esegue una
     per volta: `claude -p` con il profilo indicato in **"Chi"** e il modello di quel
     profilo (D2).
   - Dopo ogni fase: esegue il comando di **"Fatto quando"**, poi le suite di regressione
     di `CLAUDE.md` (`test_task19_0.py`, `test_task22_0.py`, `test_task23_0.py`,
     `test_task26_0.py`), verifica che il diff resti dentro **"File che puoi toccare"**,
     committa `[#n][F<k>] …` e spunta la voce in checklist.
   - **Escalation**: 2 fallimenti della stessa fase → 1 tentativo con `sonnet` → se
     fallisce ancora, `agent:blocked` con il report.
   - Tutte le fasi verdi → la PR passa da **draft a ready**, con `Closes #n`, link al
     piano, tabella fase→commit, esito dei test e note sui rischi.
5. **Review della PR** (trigger: review o commenti sulla PR)
   - `/fix <testo>` o "changes requested": l'agente itera sullo stesso branch.
   - Merge su `main` lo fa l'utente; il deploy resta il suo tag `v*`.

## Fase 3 — Comandi di steering

| Comando | Effetto |
|---|---|
| `/approve` | passa allo step successivo |
| `/revise <istruzioni>` | rigenera l'output dello step corrente con il feedback |
| `/revise F<k> <istruzioni>` | rilancia la fase `k` con il feedback, sullo stesso branch |
| `/run F<k>` | esegue (o riesegue) solo la fase `k` |
| `/model <nome>` | facoltativo: modello diverso per lo step |
| `/model F<k> <modello>` | forza il modello di una singola fase |
| `/edit` | dopo una modifica manuale al commento di piano o task, l'agente usa la versione dell'utente |
| `/skip-tasks` | forza il percorso S su una issue M/L: `MB-NNN` e checklist, nessuna cartella di fasi |
| `/retry` | rilancia lo step dopo un errore |
| `/abort` | chiude, rimuove le label, lascia il branch e la PR in draft |

Il parser dei comandi è uno script Python deterministico
(`.github/scripts/agent_router.py`) che valida autore, stato corrente e comando prima di
chiamare l'agente.

## Fase 4 — Qualità e CI

- `ci.yml` su ogni PR: **niente pytest e niente ruff**, il progetto non li usa
  (`CLAUDE.md`, "Come si verifica"). Gira `pyspendless/test/test_taskN_0.py` del task in
  corso più le quattro suite di regressione di `CLAUDE.md`, con `.venv/bin/python`.
- Gli **esecutori di fase non possono modificare**: il test della fase 0
  (`pyspendless/test/test_taskN_0.py`), `backlog/taskN-0-<slug>/taskN-spec.md`,
  `.github/workflows/`, `CLAUDE.md`, `docs/agentic/`. CODEOWNERS più un controllo sul
  diff che fa fallire la PR. Se un caso di test sembra sbagliato, la fase si ferma e lo
  dice.
- Facoltativo: subagent `reviewer` in sola lettura che commenta la PR prima della review
  dell'utente.

## Fase 5 — Osservabilità

- Ogni run lascia nella issue un commento breve: fase, durata, turni, tentativi, modello
  usato, link al log della Action.
- Job summary della Action con prompt e versione della skill usata.
- Metriche **per fase e per modello** (turni, tentativi, escalation a `sonnet`) in
  `docs/agentic/runs.md` o label `agent:metrics`, per raccogliere i casi studio.

## Fase 6 — Pilota e rodaggio

1. **Issue 1 (S)**: bug banale, per verificare il giro end to end.
2. **Issue 2 (M)**: feature con modifica al modello dati, per mettere alla prova piano
   e task.
3. **Issue 3**: forzare un `/revise` e un fallimento dei test, per verificare blocco e
   steering.
4. Dopo ogni pilota: retro, poi correzione versionata di template, skill e CLAUDE.md.

**Criterio di uscita:** tre issue chiuse via PR agentica senza interventi manuali sul
codice, tranne i `/revise` dell'utente.

## Fase 7 — Vetrina (LinkedIn / sito)

- Sezione "Agentic workflow" nel README con il diagramma della macchina a stati.
- Caso studio con i numeri dei pilota (tempo, iterazioni, costo) e screenshot dei gate.
- Post o articolo su francescodidio.com con link al repo.

## Registro delle decisioni

| # | Data | Decisione | Alternativa scartata | Motivo |
|---|---|---|---|---|
| D1 | 2026-11-30 | Checklist nella issue principale; per modifiche complesse ogni voce rimanda al suo file di fase | Sub-issue collegate | Meno parti mobili e stato in un solo posto; il dettaglio sta già nei file di fase |
| D2 | 2026-11-30 | Le fasi le eseguono i subagent `ps-*` esistenti, con il modello del loro profilo (tendenzialmente haiku) | Un unico agente `implementer` | Riusa i profili durevoli di `CLAUDE.md` e tiene il costo su haiku; niente agenti nuovi per task |
| D3 | 2026-11-30 | Spec e file di fase restano in repo in `backlog/taskN-0-<slug>/` | Eliminarli prima del merge | È la convenzione di backlog già in uso; la pianificazione è storia del progetto, non scarto |
| D4 | 2026-11-30 | Branch `agent/<n>-<slug>` e PR draft si aprono allo step Task | Aprirli all'implementazione | Checklist e file di fase sono già un diff leggibile al momento della validazione |
| D5 | 2026-11-30 | Auth con `CLAUDE_CODE_OAUTH_TOKEN` del piano Pro | `ANTHROPIC_API_KEY` a consumo | Nessun costo a consumo; in cambio i limiti d'uso sono condivisi con l'uso interattivo |
| D6 | 2026-11-30 | Dispatcher unico: `.github/workflows/agent.yml` + `.github/scripts/agent_router.py` | Un workflow per step | Una sola guardia sull'autore e una sola macchina a stati da mantenere |
| D7 | 2026-11-30 | Piano in un commento della issue aggiornato in place, versione nel marker `<!-- agent:plan vN -->` | Un commento per versione | La issue resta leggibile; il marker basta a datare e a riconoscere la versione |
