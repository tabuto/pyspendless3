# Fase 1 — Prerequisiti lato GitHub

**Chi**: **agente principale**, con tre passi che **solo l'utente** può fare
(valore del secret, branch protection, verifica finale).
**Dipende da**: niente. Si può fare in parallelo alla Fase 0.
**Fatto quando**: i quattro comandi di verifica qui sotto rispondono come
indicato. **Questa fase non ha una sezione di test**: è configurazione su
GitHub, non codice nel repo — un exit code lo si ottiene solo chiamando l'API, e
il test del task non parla con la rete (vedi `fase-0.md`).
**File che puoi toccare**: **nessuno.** Se questa fase produce un diff nel repo,
è sbagliata.
**Riferimento**: [task29-spec.md](../task29-spec.md) → "Fase 0 — Prerequisiti e
sicurezza".

## Perché è la prima e perché è a mano

Il criterio di uscita della sezione di roadmap è: *la label `agent:go` messa da
un altro account non fa partire niente*. Finché label, secret e branch
protection non esistono, ogni fase successiva si verifica a vuoto. E sono le tre
cose che vivono fuori dal repository: nessun subagent le può creare, e nessun
file versionato le descrive.

## 1. Le label

Dieci label di stato più una di servizio. Un solo stato `agent:*` è attivo per
volta: è il router a garantirlo (Fase 3), non GitHub.

| Label | Significato |
|---|---|
| `agent:go` | la metti tu: avvia il triage |
| `agent:triaged` | classificazione fatta, in attesa del tuo `/approve` |
| `agent:planning` | il piano è in scrittura |
| `agent:plan-review` | piano da validare |
| `agent:tasking` | checklist e file di fase in scrittura |
| `agent:tasks-review` | checklist, branch e PR draft da validare |
| `agent:implementing` | le fasi sono in esecuzione |
| `agent:pr-review` | PR ready, in attesa della tua review |
| `agent:blocked` | fermo: serve una tua risposta o un `/retry` |
| `agent:aborted` | chiuso con `/abort` |
| `agent:metrics` | di servizio: marca le issue da contare nei casi studio |

```bash
for l in go triaged planning plan-review tasking tasks-review \
         implementing pr-review blocked aborted metrics; do
  gh label create "agent:$l" --repo tabuto/pyspendless3 --color BFD4F2 --force
done
```

Il colore non conta per la macchina a stati; conta che il prefisso `agent:` sia
quello, perché il router filtra le label su quel prefisso.

## 2. Il secret

`CLAUDE_CODE_OAUTH_TOKEN`, dal piano Pro (decisione D5).

**Questo passo lo fa l'utente.** Il valore del token non entra in un file, non
passa da un comando che resti nella history e non viene stampato:

```bash
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo tabuto/pyspendless3
# incolla il token quando lo chiede; non usare --body
```

Conseguenza di D5 da tenere a mente: i limiti d'uso sono **condivisi con il
lavoro interattivo**. Una pipeline che gira consuma la stessa quota di una
sessione aperta in locale, e `--max-turns` (Fase 3) è lì anche per questo.

## 3. Branch protection su `main`

Niente push diretti, PR obbligatoria, CI verde. Da fare **dopo** la Fase 5: la
regola "CI verde" non si può imporre finché `ci.yml` non esiste, altrimenti ogni
PR resta bloccata su un check che nessuno pubblica.

Quindi questa fase imposta subito le prime due condizioni e lascia il check
obbligatorio come passo finale:

- ora: niente push diretti su `main`, PR obbligatoria;
- dopo la Fase 5: aggiungere `ci` fra i required status checks.

Lo fa l'utente dalle impostazioni del repo (Settings → Branches, o Rulesets).

## 4. Verifica

```bash
# le 11 label esistono
gh label list --repo tabuto/pyspendless3 | grep -c '^agent:'      # => 11

# il secret c'e' (il valore non si puo' rileggere, ed e' giusto cosi')
gh secret list --repo tabuto/pyspendless3 | grep CLAUDE_CODE_OAUTH_TOKEN

# main e' protetto
gh api repos/tabuto/pyspendless3/branches/main/protection \
  --jq '{pr: .required_pull_request_reviews != null,
         force: .allow_force_pushes.enabled,
         checks: .required_status_checks.contexts}'
# => pr: true, force: false; checks: [] ora, ["ci"] dopo la Fase 5
```

**Criterio di uscita della roadmap**: a fasi 3 e 5 chiuse, la label `agent:go`
messa da un account diverso da `tabuto` non fa partire niente. Si verifica una
volta sola, a mano, sulla prima issue pilota — ed è il primo controllo della
sezione di roadmap "Fase 6 — Pilota", non di questa fase.

## Trappole

- **Non mettere il token in `.env`.** Serve ad Actions, non all'applicazione;
  `.env` non è versionato ma non c'è ragione di avercelo.
- **Non attivare `ci` come check obbligatorio prima della Fase 5.** È il modo
  più rapido di bloccare anche la PR che introduce `ci.yml`.
- **`deploy.yml` resta disabilitato.** Non va riattivato e non va "sistemato":
  l'account PythonAnywhere è gratuito e non consente le API su cui si basa
  (`CLAUDE.md` → "Rilascio / Deploy").
