# Task 29 — Pipeline agentica issue → PR

Fonte: documento *"Piano: pipeline agentica issue → PR su pyspendless3"* (2026-11-29).

Obiettivo: portare su `pyspendless3` una pipeline in cui una issue viene
classificata, pianificata, scomposta in task e implementata da agenti, con un
gate umano fra ogni step. Merge e deploy restano manuali.

## Scelte architetturali

Ogni step parte solo con un comando esplicito dell'utente; merge e deploy restano manuali.

- **Motore**: GitHub Actions + `anthropics/claude-code-action`, coerente con Claude Code CLI
  usato in locale. Auth: `CLAUDE_CODE_OAUTH_TOKEN` (piano Max) oppure `ANTHROPIC_API_KEY`
  (a consumo).
- **Orchestrazione**: macchina a stati sulla issue tramite label; ogni step è un job
  separato e nessuno step parte in automatico dopo il precedente.
- **Gate umani**: tra uno step e l'altro decide solo l'utente, con comandi nei commenti
  (`/approve`, `/revise`, `/abort`).
- **Fonte di verità**: piano e task nella issue (versionati, leggibili); codice in un branch
  dedicato; merge e deploy manuali, il deploy resta il tag su master.

## Macchina a stati (label)

Un solo stato `agent:*` attivo per volta; la transizione la fa uno script deterministico,
non l'LLM. 6 stati agente, 1 passo manuale.

```
agent:go            --/approve-->  agent:triaged      --/approve-->  agent:plan-review
(label messa da te)                (classificazione)                 (piano da validare)
                                                                             |
                                                                         /approve
                                                                             v
agent:implementing  --apre la PR-> agent:pr-review    --approvi tu-> Merge e tag
(branch + commit)                  (PR draft, /fix)                  (manuali, tuoi)
        ^                                                                    
        |                                                                    
    /approve <----------------------------------------- agent:tasks-review
                                                        (task da validare)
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
3. Branch protection su master: niente push diretti, PR obbligatoria, CI verde.
4. Per issue: `concurrency: agent-issue-<n>`, `timeout-minutes` e `--max-turns` per
   limitare costi e loop.
5. Difesa da prompt injection: il testo della issue è un dato, non un'istruzione;
   strumenti in allowlist (`--allowedTools`), nessun accesso di rete arbitrario.

**Criterio di uscita:** la label `agent:go` messa da un altro account non fa partire niente.

## Fase 1 — Base di conoscenza per gli agenti

```
CLAUDE.md                    # convenzioni, stack, comandi test/lint, regole d'oro
docs/agentic/
  workflow.md                # macchina a stati, comandi, gate
  architecture.md            # mappa moduli pyspendless3
  definition-of-done.md
.claude/agents/
  triage.md  planner.md  tasker.md  implementer.md  reviewer.md
.claude/skills/
  classify-issue/  write-plan/  split-tasks/  implement-task/  open-pr/
.github/ISSUE_TEMPLATE/      # bug / feature / chore con campi strutturati
.github/agent-templates/     # formato atteso degli output (plan.md, task.md)
```

- Ogni subagent ha ruolo, input, formato di output rigido (Markdown a sezioni fisse con
  marker `<!-- agent:plan v1 -->`) e cose vietate.
- Le skill sono riusabili anche in locale con Claude Code CLI, per sviluppare e debuggare
  fuori dalla CI.

**Criterio di uscita:** in locale, `claude` con il subagent `triage` su una issue di
esempio produce un output conforme al template.

## Fase 2 — Workflow per step

Un workflow per step, oppure un dispatcher con un job per stato.

1. **Triage** (trigger: `issues.labeled == agent:go`)
   - Output: tipo (bug/feature/refactor/chore), moduli toccati, complessità S/M/L,
     rischi, domande aperte.
   - Informazioni mancanti: `agent:blocked` con le domande, in attesa della risposta
     dell'utente.
2. **Piano** (trigger: `/approve` in stato `triaged`)
   - Output: obiettivo, approccio, file impattati, modifiche al modello dati, strategia
     di test, rollback, fuori scope.
   - Un unico commento aggiornato a ogni revisione, con storico delle versioni (v1, v2…).
3. **Task** (trigger: `/approve` in stato `plan-review`)
   - Task atomici e ordinati, ognuno con criterio di accettazione e test previsto.
   - Opzione A: checklist nella issue (più semplice). Opzione B: sub-issue collegate
     (migliore come vetrina).
4. **Implementazione** (trigger: `/approve` in stato `tasks-review`)
   - Branch `agent/<n>-<slug>`, un commit per task (`[#n][T3] …`), test e lint dopo
     ogni task.
   - Test rosso: fino a N tentativi di correzione, poi `agent:blocked` con report.
   - PR in **draft**: `Closes #n`, link al piano, tabella task→commit, esito test,
     note sui rischi.
5. **Review della PR** (trigger: review o commenti sulla PR)
   - `/fix <testo>` o "changes requested": l'agente itera sullo stesso branch.
   - Draft→ready e merge li fa l'utente; il deploy resta il suo tag.

## Fase 3 — Comandi di steering

| Comando | Effetto |
|---|---|
| `/approve` | passa allo step successivo |
| `/revise <istruzioni>` | rigenera l'output dello step corrente con il feedback |
| `/edit` | dopo una modifica manuale al commento di piano o task, l'agente usa la versione dell'utente |
| `/skip-tasks` | dal piano direttamente all'implementazione (issue piccole) |
| `/retry` | rilancia lo step dopo un errore |
| `/abort` | chiude, rimuove le label, lascia il branch |
| `/model <nome>` | facoltativo: modello diverso per lo step |

Il parser dei comandi è uno script Python deterministico
(`.github/scripts/agent_router.py`) che valida autore, stato corrente e comando prima di
chiamare l'agente.

## Fase 4 — Qualità e CI

- `ci.yml` su ogni PR: pytest, ruff, controllo delle migrazioni DB se serve.
- Gli agenti non possono modificare `.github/workflows/`, `CLAUDE.md` e `docs/agentic/`:
  CODEOWNERS più un controllo sul diff che fa fallire la PR.
- Facoltativo: subagent `reviewer` in sola lettura che commenta la PR prima della review
  dell'utente.

## Fase 5 — Osservabilità

- Ogni run lascia nella issue un commento breve: step, durata, turni/costo, link al log
  della Action.
- Job summary della Action con prompt e versione della skill usata.
- `docs/agentic/runs.md` o label `agent:metrics` per raccogliere i casi studio.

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

## Decisioni aperte

Da chiudere prima della Fase 2.

- [ ] **Task**: checklist o sub-issue?
- [ ] **Auth**: token Max o API key? Con il token i limiti d'uso sono condivisi con il
      lavoro in locale.
- [ ] **Dispatcher**: workflow unico o uno per step? Unico è più pulito, separati sono
      più leggibili come vetrina.
- [ ] **Revisioni**: commento aggiornato in place o un commento per versione?

Raccomandazione: partire con checklist, dispatcher unico e commento in place, la
configurazione con meno parti mobili. Le sub-issue si aggiungono dopo il primo pilota,
a formati stabili.
