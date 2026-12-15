---
name: run-phase
description: Esegue una fase di un task di PySpendless come fa run_phases.py — lancia il subagent di "Chi", esegue "Fatto quando", le quattro suite di regressione e il controllo del perimetro — in locale dal CLI. Usare per eseguire o rieseguire una singola fase senza Actions.
---

Quarto passo della pipeline, fatto a mano su **una** fase.

## I cinque passi, in questo ordine

1. **Leggi il file di fase** `issue/gh-<n>/fasi/fase-<k>.md`, o
   `backlog/taskN-0-<slug>/fasi/fase-<k>.md` per un task scritto a mano: è il
   mandato. "File che puoi toccare" è un elenco chiuso.
2. **Lancia l'esecutore** indicato in "Chi" (uno degli `executors` di
   `.agentic/config.json`) con il modello del suo profilo. Il prompt è il file
   di fase, non una sua parafrasi.
3. **Esegui "Fatto quando"** così com'è scritto.
4. **Esegui le regressioni**, cioè i comandi di `regression` nel config:

   ```bash
   python3 .github/scripts/agentic_config.py get regression \
     | while read -r C; do bash -c "$C" || echo "ROSSO: $C"; done
   ```

   Sono quelle, tutte: non se ne salta una e non se ne cerca una in più.
5. **Verifica il perimetro** e solo allora committa:

   ```bash
   git diff --name-only            # anche i file nuovi, non git status
   ```

   Commit `[#<n>][F<k>] <descrizione>`.

L'ordine conta: test verdi → perimetro → commit. Invertirlo mette in repo un
diff che la CI rifiuta, e la fase sembra "fatta".

## Se fallisce

Due tentativi col modello del profilo, uno con `sonnet`, poi si ferma e si
scrive cosa è fallito (agente, "Fatto quando", regressioni, perimetro) con
l'output dell'ultimo tentativo. Una sola escalation per fase.

## Cosa NON fare

Non modificare il test, `taskN-spec.md` o `CLAUDE.md`: se un caso di test sembra
sbagliato, fermati e dillo. Non riscrivere "Fatto quando" perché sembra
sbagliato: si esegue letterale. Dettagli in
`docs/agentic/definition-of-done.md`.
