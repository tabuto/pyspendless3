# Fase N — <titolo breve: cosa esiste dopo questa fase>

**Chi**: subagent **`<uno degli `executors` di `.agentic/config.json`>`** /
**agente principale**.
**Dipende da**: `Fase <k>` (<cosa deve essere vero>), oppure `niente`.
**Fatto quando**: il comando che esegue la sezione `<sezione>` del metro
(`metro_pattern` del config, con `<n>` = numero della issue) esce con **exit
code 0**, le sezioni delle fasi precedenti restano verdi, e le regressioni
(`regression` del config) restano verdi.
**File che puoi toccare**: `<path/uno.py>`, `<path/due.html>`. **Nient'altro** —
non <il file di un'altra fase>, non il test, non `CLAUDE.md`.
**Riferimento**: [spec.md](../spec.md) → "<sezione della specifica>".

> Il lavoro che nasce da una issue sta in `issue/gh-<n>/`: il metro è
> `test/test_gh<n>.py` e la specifica è `../spec.md`. Per un task scritto a
> mano in `backlog/taskN-0-<slug>/` sono `test/test_taskN_0.py` e
> `../taskN-spec.md`.

## Il mandato

Cosa deve esistere a fine fase, in prosa e senza ambiguità. Le firme pubbliche
si scrivono qui: se il test le verifica, l'esecutore deve poterle leggere senza
dedurle dal test che lo giudica.

```python
nome_funzione(argomenti) -> cosa restituisce
```

## Trappole

Una per punto, ognuna con il *perché*: si scrive perché qualcuno ci è già
cascato, o perché il codice ha una forma che invita all'errore. Una trappola
senza motivo si legge come una preferenza e si ignora.

## Cosa NON fare

Le cose che sembrano un miglioramento e sono fuori mandato: un refactoring
collaterale, una dipendenza nuova, un file "di servizio" non elencato sopra.
