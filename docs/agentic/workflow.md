# Il giro: da una issue a una PR

Questa pagina si legge per capire **come si guida** la pipeline agentica.
Il *perché* delle scelte sta in
[`backlog/task29-0-agentic-workflow/task29-spec.md`](../../backlog/task29-0-agentic-workflow/task29-spec.md);
i vincoli che valgono per ogni intervento stanno in
[`CLAUDE.md`](../../CLAUDE.md), che resta l'unica copia di quelle regole.

## La regola che spiega tutte le altre

**Fra ogni passo c'è un gate umano.** Nessuno stato avanza da solo: la pipeline
si ferma e aspetta un tuo commento. Le transizioni le decide uno script
deterministico (`.github/scripts/agent_router.py`), non il modello — così la
macchina a stati è verificabile e un comando ignorato è un bug, non un'opinione.

Un solo stato `agent:*` è attivo per volta. Se su una issue ne vedi due, il
router rifiuta di procedere e lo dice: è un guasto, non una condizione normale.

## La macchina a stati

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

`agent:planning` e `agent:tasking` sono **transitori**: li mette il job quando
parte e li sostituisce quando finisce. Se li trovi fermi su una issue, un run è
morto a metà — serve un `/retry`.

Due stati di uscita: `agent:blocked` (l'escalation è esaurita, serve una tua
risposta) e `agent:aborted` (hai chiuso con `/abort`; branch e PR draft restano).

## I comandi

Un comando è valido solo se è **la prima cosa della prima riga** del commento.
Dentro un blocco di codice o una riga di citazione (`>`) non è un comando: la
pipeline si può discutere in una issue senza azionarla.

| Comando | Dove si usa | Effetto |
|---|---|---|
| `/approve` | a ogni gate | passa al passo successivo |
| `/revise <istruzioni>` | triage, piano, task | rigenera il passo corrente con le tue istruzioni |
| `/revise F<k> <istruzioni>` | implementazione | riesegue la fase `k` con istruzioni in più |
| `/edit` | piano | il piano che hai modificato a mano è quello buono: prendilo così |
| `/skip-tasks` | piano | forza il percorso S su una issue classificata M o L |
| `/run F<k>` | implementazione | esegue **solo** la fase `k`, anche se già chiusa |
| `/model F<k> <modello>` | implementazione | forza il modello di quella fase |
| `/fix <testo>` | PR in review | torna a implementare sullo stesso branch |
| `/retry` | `agent:blocked` | rilancia lo step da cui si era bloccato |
| `/abort` | sempre | chiude: `agent:aborted`, branch e PR draft restano |

La fase è obbligatoria in `/run`: `/run` da solo non è un comando. `f3` e `F03`
si scrivono come vuoi, diventano `F3`.

Un comando non valido **nello stato corrente** non viene ignorato in silenzio:
il workflow commenta il motivo e ti elenca i comandi validi adesso. Un comando
ignorato senza spiegazione è il modo più sicuro di far pensare che la pipeline
sia rotta.

## Dove vive il lavoro

Tutto quello che la pipeline produce per la issue `<n>` sta in
**`issue/gh-<n>/`**: `spec.md` (dal piano che hai approvato) e
`fasi/fase-0.md … fase-N.md`. La cartella si ricava dal numero della issue,
che è l'unico identificatore presente in ogni passo — il branch è
`agent/<n>-<slug>`, lo stato vive in un commento della issue `<n>`.
`backlog/taskN-0-<slug>/` resta la convenzione dei task scritti a mano.

Alla fine del triage la issue è **S**, **M** o **L**, e la taglia decide
**quante fasi** ci sono, non dove stanno:

- **S** — una sola fase di implementazione, più la voce `MB-NNN` in
  `backlog/00-task-minor-bugfix.md`.
- **M / L** — una fase per passo del piano, più la riga in
  `backlog/features.md`. Ogni voce della checklist punta al suo file di fase.

## Il passo che non è automatico

**La fase 0 la scrivi tu**, sul branch, fra `agent:tasks-review` e il tuo
`/approve`: `issue/gh-<n>/fasi/fase-0.md` e `pyspendless/test/test_gh<n>.py`.
È il metro di misura, e chi è misurato non tiene il metro — per questo il
`tasker` ha il divieto di scriverlo.

Il metro è un path protetto, ma la protezione agisce **per commit**, non sul
diff della PR: un commit di fase (`[#n][F<k>]`) non può toccare nessun path
protetto, mentre un commit che *non* è di una fase può **aggiungere** il metro
e il contratto — è quello che fai tu al gate, ed è quello che fa il `tasker`
con `spec.md` — e non può modificarli né cancellarli. `fase-0.md` invece non è
protetto: la cartella delle fasi resta scrivibile, perché una fase che
chiarisce il proprio mandato è lecita.

Senza `fase-0.md` il job `fasi` **non parte affatto**: `fase-1.md` dipende da
`Fase 0`, e il caricamento si rifiuta nominando `F0` che manca. È voluto —
un'implementazione senza metro non deve cominciare. Se invece manca solo
`test_gh<n>.py`, il job parte e la prima fase è rossa sul suo "Fatto quando",
che è un exit code e non un giudizio.

`fase-0.md` sta nel grafo delle dipendenze ma **non lo esegue il job**: il suo
"Chi" è l'agente principale, che non ha profilo in `.claude/agents/` e non è
lanciabile da un runner. Il metro lo eseguono i "Fatto quando" delle fasi e la
CI della PR.

## Chi esegue

Le fasi di un task le eseguono i subagent **durevoli** elencati in `executors`
di [`.agentic/config.json`](configuration.md), con il modello del loro profilo
(`CLAUDE.md` → "Delega a subagent"). Non si creano profili nuovi per task: il
mandato sta nel file di fase, non nel profilo.

Per ogni fase, in ordine: si lancia l'agente, si esegue "Fatto quando" così
com'è scritto, si rieseguono le regressioni (`regression` del config), si
verifica il perimetro dei file toccati, e **solo allora** si committa
`[#n][F<k>]`.
Un passo che fallisce ferma la fase lì.

Escalation: due tentativi con il modello del profilo, uno con `sonnet`, poi
`agent:blocked`. Una sola escalation per fase, e il contatore vive nella issue —
se la fase 3 ha già bruciato due tentativi, un `/run F3` riparte già da `sonnet`.

## Dove finisce

Tutte le fasi verdi → la PR passa da draft a ready con `Closes #n`, la tabella
fase→commit, l'esito dei test e le note sui rischi.

**Il merge e il tag li fai tu.** La pipeline non li fa, e non per prudenza: è la
prima regola non negoziabile di `CLAUDE.md`, il versionamento lo decide
l'utente. E il deploy resta manuale (account PythonAnywhere gratuito): il tag
`vX.Y.Z` marca la release e **non innesca niente**.
