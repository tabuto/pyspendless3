# Fase 1 — `tools/build-icons.py`: lo script che rigenera il subset delle icone

**Chi**: subagent **`ps-py`**.
**Dipende da**: `Fase 0` (il metro `test/test_gh20.py` esiste e `scan` è rosso: lo script non c'è).
**Fatto quando**: `cd pyspendless && .venv/bin/python test/test_gh20.py scan`
esce con **exit code 0**, e le quattro suite di regressione di `CLAUDE.md`
restano verdi.
**File che puoi toccare**: `tools/build-icons.py`, `.gitignore`. **Nient'altro** —
non `pyspendless/static/css/ps-icons.css`, non `pyspendless/static/fonts/`, non
i template, non `.github/workflows/`, non il test, non `CLAUDE.md`, non `_APP_VERSION`.
**Riferimento**: [spec.md](../spec.md) → "Decisioni chiuse".

> Il lavoro che nasce da una issue sta in `issue/gh-<n>/`: il metro è
> `test/test_gh20.py` e la specifica è `../spec.md`.

## Il mandato

Scrivere `tools/build-icons.py`, sul modello di `tools/build-css.sh`.

> **Correzione del mandato (15-12-2026).** Lo script esiste già, scritto da
> questa stessa fase nel commit `7e0c5ed`, e fa esattamente ciò che il punto 5
> diceva: cerca la classe fra i **nomi dei glifi** del `cmap`. Il punto 5 era
> **sbagliato**, e l'errore è di chi ha scritto il mandato, non di chi lo ha
> eseguito: con quella regola la generazione muore su `bi-sun`, che è una delle
> 60 classi usate dal progetto.
>
> ```
> ERRORE: la classe bi-sun non esiste nel set completo di Bootstrap Icons 1.13.1.
> ```
>
> Il compito ora è **correggere** `tools/build-icons.py` secondo il punto 5
> riscritto qui sotto, non riscriverlo da capo: il resto (download, sha256,
> censimento, modalità, messaggi) è stato accettato. Attenzione: `scan` del
> metro **passa già oggi**, perché `--controlla` risolve i nomi dal JSON mentre
> la generazione li risolve dal `cmap`, e in CI la generazione non gira (manca
> `brotli`). Quindi il verde di `scan` **non basta** a dire che la correzione
> c'è: vedi "Verifica".

1. **Scarica** lo zip `bootstrap-icons-1.13.1` da
   `https://github.com/twbs/icons/releases/download/v1.13.1/bootstrap-icons-1.13.1.zip`
   (1.694.584 byte) in un percorso `tools/` ignorato da git, **solo se manca**
   (`curl -fsSL --retry 3`, scrittura su `.tmp` poi `mv`).
2. **Verifica lo SHA-256**: zip
   `999021e12fab5c9ede5e4e7072eb176122be798b2f99195acf5dda47aef8fc93`; font
   `bootstrap-icons-1.13.1/fonts/bootstrap-icons.woff`
   `f55513b7b591cb84a3b87ff0e34ea24d4831d6fedc22e54b911ca64b5b544a15`.
   Mismatch → errore e exit ≠ 0.
3. Apre lo zip con `zipfile` (stdlib).
4. **Censisce** le classi `bi-[a-z0-9-]+` in `pyspendless/templates/`,
   `pyspendless/static/js/` e `pyspendless/*.py`, **ovunque** (non solo in
   `class="..."`: `bi-chevron-*` compare anche in `classList`), scartando i
   prefissi che finiscono in `-`. Il conto atteso è **esattamente 60**.
5. Mappa le classi ai codepoint leggendo **`bootstrap-icons.json`** dello zip
   (2.078 voci `nome-icona: codepoint`): quella è l'**unica** autorità per
   `bi-<nome>` → codepoint. Del `cmap` serve solo la conferma che il codepoint
   letto dal JSON esista davvero nel font; se non c'è, fermati. Le due
   modalità (`--controlla` e la generazione) devono risolvere i codepoint
   **nello stesso modo**: altrimenti `--controlla` dice di sì dove la
   generazione fallisce, ed è proprio il caso che il metro non vede.
6. Genera `pyspendless/static/fonts/ps-icons.woff2` con `fontTools.subset` e
   riscrive `pyspendless/static/css/ps-icons.css`: intestazione e regola base
   invariate, `src:` **solo** `woff2`.
7. **Fallisce** (exit ≠ 0, messaggio in italiano) se: una classe usata non
   compare in `bootstrap-icons.json`, oppure il suo codepoint non esiste nel
   `cmap` del font; l'output è anormalmente piccolo; un file di output
   risulta ignorato da git; `fonttools`/`brotli` mancano (il messaggio dice cosa
   installare).
8. Idempotente a parità di strumenti.

Il **solo censimento** è una modalità che non scarica nulla e non importa nulla
di esterno: è ciò che esegue `test_gh20.py scan`. Il metro dice quale
interfaccia si aspetta; leggilo, non modificarlo.

La risoluzione classe → codepoint deve stare in **una sola funzione**, usata sia
da `--controlla` sia dalla generazione. È la condizione che impedisce al difetto
di ripresentarsi: finché le due strade sono separate, l'una può promettere ciò
che l'altra non mantiene.

## Verifica, prima di dichiarare fatto

Oltre a `scan` verde e alle quattro suite di regressione, esegui e riporta
nel commento di fase l'esito di questo controllo, che **oggi fallisce**:
risolvere i codepoint di tutte e 60 le classi censite e stampare quello di
`bi-sun`. Serve solo la stdlib (`zipfile`, `json`) e la rete per lo zip:
`fonttools` e `brotli` **non** servono per questo passo, e in CI non ci sono.
Atteso: 60 classi risolte, `bi-sun` → `0xf5a2`.

In `.gitignore`: le sole righe dello zip scaricato e del suo `.tmp`, con la
motivazione accanto, come per `tools/tailwindcss` (righe 22-25).

**Non eseguire lo script per generare il font**: la rigenerazione è lavoro
dell'utente (U1).

## Trappole

- **Gli import di `fonttools`/`brotli` stanno dentro le funzioni di generazione,
  non in testa al file.** Il job costruisce il venv dal solo `requirements.txt`
  (`agent.yml:283`): un import in testa farebbe fallire `scan` prima di eseguire
  una riga.
- **Contare le mappature, non i glifi**: il `cmap` ha 2.078 voci,
  `getGlyphOrder()` ne dà 2.077.
- **I nomi dei glifi del `cmap` NON sono i nomi delle icone.** Due nomi su 2.078
  (`sun` e `subtract`) sono alias che nel font non hanno un glifo omonimo:
  `bootstrap-icons.json` dà `sun: 0xf5a2`, ma a `0xf5a2` il font chiama il
  glifo `brightness-high`. Il progetto usa `bi-sun`, quindi cercare la classe
  fra i nomi dei glifi fa fallire la generazione su un'icona che esiste
  eccome. Il `cmap` si interroga **per codepoint**, mai per nome.
- **Se il censimento non dà 60, fermati e segnalalo.** Non allargare né stringere
  la regex per far tornare i conti.
- **Stesso censimento del test**: il metro e lo script devono contare allo stesso
  modo. Se lo importi dal test o lo duplichi, dichiaralo nel commento.
- **Percorsi**: `python` è `.venv/bin/python` (3.10), mai `python3`; niente
  `X | None` né `match`; commenti in italiano che spiegano il *perché*, docstring
  sulle funzioni pubbliche.
- **Output ignorati da git**: lo script deve fallire (come `build-css.sh`) se un
  file di output è ignorato, perché il deploy è un `git pull`.

## Cosa NON fare

- Nessuna dipendenza in `pyspendless/requirements.txt`.
- Nessun font completo in `static/`, nessun `package.json`, nessun npm.
- Nessuna modifica a `ci.yml` né a `.github/workflows/`.
- Nessuna sostituzione di `bi-hash` con un'altra icona.
- Nessun refactoring collaterale; nessun bump di `_APP_VERSION`.
- Non modificare il metro: se un caso ti sembra sbagliato, fermati e dillo.
