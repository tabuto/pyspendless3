---
name: split-tasks
description: Trasforma un piano approvato in file di repo per PySpendless — taskN-spec.md, fasi/fase-0..N.md, riga in features.md o voce MB-NNN — in locale dal CLI. Usare quando il piano è approvato e si vuole creare la struttura del task senza passare da Actions.
---

Terzo passo della pipeline, fatto a mano. Produce **file**, non codice.

## Come

1. Il piano approvato è il contratto. Quello che non c'è non si aggiunge: si
   chiede.
2. Il numero del task è il **prossimo libero** (`ls backlog/`): progressivo,
   mai riusato. L'ultimo è il 29.
3. Il mandato — i due percorsi S e M/L, cosa va in `taskN-spec.md`, come si
   scrivono i file di fase — sta in `.claude/agents/tasker.md`.
4. Il formato dei file di fase è `.github/agent-templates/fase-N.md`.

## Le quattro intestazioni sono un'interfaccia

**Chi**, **Dipende da**, **Fatto quando**, **File che puoi toccare** le parserà
`.github/scripts/run_phases.py`. Nomi esatti, in grassetto, una per riga; il
campo dei file finisce a `**Nient'altro**`; "Fatto quando" è un comando, non una
descrizione.

Controllo a vista, prima di considerarlo fatto:

```bash
grep -c '^\*\*' backlog/taskN-0-<slug>/fasi/fase-*.md   # >= 5 per file
```

## Cosa NON fare

**`fasi/fase-0.md` e `test/test_taskN_0.py` non li scrive questa skill**: sono
il metro di misura, li scrive l'agente principale e non si delegano. E non si
creano profili di agente nuovi: gli esecutori sono `ps-py` e `ps-ui`.
