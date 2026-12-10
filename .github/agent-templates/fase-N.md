# Fase N — <titolo breve: cosa esiste dopo questa fase>

**Chi**: subagent **`ps-py`** / **`ps-ui`** / **agente principale**.
**Dipende da**: `Fase <k>` (<cosa deve essere vero>), oppure `niente`.
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_taskN_0.py <sezione>`
esce con **exit code 0**, le sezioni delle fasi precedenti restano verdi, e le
quattro suite di regressione di `CLAUDE.md` restano verdi.
**File che puoi toccare**: `<path/uno.py>`, `<path/due.html>`. **Nient'altro** —
non <il file di un'altra fase>, non il test, non `CLAUDE.md`.
**Riferimento**: [taskN-spec.md](../taskN-spec.md) → "<sezione della specifica>".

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
