---
name: open-pr
description: Apre o completa la pull request di un task di PySpendless — draft allo step Task, da draft a ready quando tutte le fasi sono verdi, con Closes, tabella fase→commit ed esito dei test. Usare dal CLI invece del job della pipeline.
---

Apre la PR draft, o la porta a ready. Non mergia mai.

## Draft, allo step Task

Il branch è `agent/<n>-<slug>` (oppure `feature/task-<n>-<slug>` se il task non
nasce dalla pipeline).

```bash
git switch -c agent/<n>-<slug>
git push -u origin agent/<n>-<slug>
gh pr create --draft --base main --title "task<N>-0: <titolo>" --body-file corpo.md
```

Il base è **`main`**, non `master`.

## Ready, quando tutte le fasi sono verdi

Il corpo contiene, in quest'ordine: `Closes #<n>`; il link al commento del
piano; la tabella **fase → commit**; l'esito dei test (sezioni del task **e**
quattro suite di regressione, con l'output, non con un giudizio); le note sui
rischi e le decisioni prese da soli.

```bash
gh pr ready <numero>
```

## Cosa NON fare

- **Non mergiare e non taggare.** Mai, nemmeno se tutto è verde: il
  versionamento lo decide l'utente (`CLAUDE.md`, regole non negoziabili).
- **Non chiudere la issue a mano**: `Closes #<n>` nel corpo la chiude al merge.
- **Non promettere un deploy.** Il deploy è manuale e `deploy.yml` è
  disabilitato: il tag `vX.Y.Z` marca la release e non innesca niente.
