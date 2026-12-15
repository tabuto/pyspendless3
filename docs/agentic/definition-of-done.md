# Che cosa vuol dire "fatto" qui

Questa pagina è per chi la legge **dentro un job di Actions**, dove non c'è una
sessione interattiva e non si può chiedere. È la sezione "Vincoli che valgono
per ogni intervento" di [`CLAUDE.md`](../../CLAUDE.md) riscritta per quel
contesto.

**Dove le due divergono, vince `CLAUDE.md`.** Non ci sono due copie delle stesse
regole: quella è la copia, questa è il promemoria operativo.

## 1. "Fatto" è un exit code

Non è un giudizio sull'output di un agente, non è "sembra funzionare", non è un
riepilogo convincente. È il comando scritto in **"Fatto quando"** nel file di
fase, eseguito **così com'è**, che esce con **0**.

```bash
cd pyspendless
.venv/bin/python test/test_gh<n>.py <sezione>      # lavoro nato da una issue
.venv/bin/python test/test_taskN_0.py <sezione>    # task scritto a mano
```

Se il comando sembra sbagliato, la fase si ferma e lo dice. Non si riscrive.

## 2. Il metro non si tocca

`pyspendless/test/test_taskN_0.py` è stato scritto **prima**
dell'implementazione, dall'agente principale, e non si delega. Per chi esegue
una fase è il contratto:

- non si modifica. Mai. Nemmeno un commento, nemmeno un nome di variabile;
- se un caso sembra sbagliato, **si ferma e lo dice**;
- un test che passa perché hai cambiato il test non è un test che passa.

Lo stesso vale per lo spec del lavoro — `issue/gh-<n>/spec.md`, o
`taskN-spec.md` — (è il contratto approvato al gate) e per
`CLAUDE.md`. Nessun file di fase può concedere quei tre: se compaiono in "File
che puoi toccare", il controllo del perimetro li rifiuta comunque.

## 3. Il perimetro è parte del criterio

**"File che puoi toccare"** è un elenco chiuso. Un file fuori elenco è un
fallimento della fase **anche se tutti i test sono verdi** — e vale anche per i
file **nuovi**: un `helper.py` nato dal nulla non è autorizzato solo perché
prima non c'era.

Il controllo si fa con `git diff --name-only`, non con `git status`.

L'ordine è: test verdi → perimetro → commit. Invertirlo mette in repo un diff
che la CI poi rifiuta, e la fase sembra "fatta".

## 4. Le regressioni restano verdi

Quali siano lo dice `regression` in
[`.agentic/config.json`](configuration.md) — sono comandi, non nomi di file, e
si eseguono così come sono scritti:

```bash
python3 .github/scripts/agentic_config.py get regression \
  | while read -r C; do bash -c "$C" || echo "ROSSO: $C"; done
```

Oggi sono le quattro suite di `CLAUDE.md`. Nessuna di queste passa da verde a
rosso, e non ce n'è una quinta da cercare. (`test/test_task1_3.py` è stato rimosso il 2026-12-10: non aveva
assert e dava exit 0 sempre — MB-014.)

Prima di dichiarare chiusa una fase si rieseguono anche le **sezioni delle fasi
precedenti**: una fase che rompe quella prima non è finita.

## 5. Quello che non è "fatto"

- `git commit` fuori dal perimetro, o prima della verifica del perimetro;
- `git push`, un merge o un tag: non li fa la pipeline, li decide l'utente;
- una dipendenza nuova in `requirements.txt`: è un passo manuale sul server,
  e serve una decisione esplicita dell'utente;
- un `class="..."` cambiato senza `./tools/build-css.sh`;
- una scelta inventata su un punto che né la specifica né i test coprono: si
  prende la più conservativa, si scrive nel commento **perché**, e **si
  segnala** nel riepilogo.

## 6. Il riepilogo finale

In quest'ordine: i file toccati; l'output della sezione di test con il
conteggio; le sezioni precedenti e la regressione rieseguite con l'esito;
**l'elenco esplicito delle decisioni prese da soli**; quello che è rimasto
indietro.

Se qualcosa è rosso, **si dice**. Non "dovrebbe funzionare", non "a parte un
dettaglio". Un riepilogo che nasconde un rosso costa più del rosso.
