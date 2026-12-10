---
name: write-plan
description: Scrive il piano di una issue di PySpendless nel formato di .github/agent-templates/plan.md, in locale dal CLI. Usare dopo una classificazione, quando si vuole il piano senza avviare la pipeline su Actions.
---

Secondo passo della pipeline, fatto a mano.

## Come

1. Serve la classificazione: la fai prima con `classify-issue`, oppure la leggi
   dal commento del triage sulla issue.
2. Il formato è `.github/agent-templates/plan.md`, **marker compreso**. Le sette
   sezioni ci sono tutte, anche quando sembrano vuote: "Fuori scope" e "Domande
   aperte" vuote sono il segnale che non si è guardato abbastanza.
3. Il mandato — come si scrivono le sezioni, come si decide "chi" per ogni
   passo — sta in `.claude/agents/planner.md`.

## Il marker

`<!-- agent:plan vN -->` è la prima riga e porta la versione. Se pubblichi il
piano sulla issue e poi lo rivedi, **aggiorni lo stesso commento** e alzi `N`
(decisione D7): un commento per versione rende la issue illeggibile dopo tre
giri.

```bash
gh issue comment <n> --body-file piano.md          # la prima volta
gh issue comment --edit-last <n> --body-file piano.md   # le successive
```

## Cosa NON fare

Non scrivere codice nel piano, nemmeno come esempio: diventa l'implementazione
che nessuno ha verificato. Una dipendenza nuova va in "Domande aperte", sempre:
`requirements.txt` è un passo manuale sul server.
