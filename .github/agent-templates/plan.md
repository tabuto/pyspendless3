<!-- agent:plan v1 -->
## Obiettivo

Una frase che dice cosa cambia per chi usa PySpendless. Non "implementare X":
cosa potrà fare, o cosa smetterà di rompersi.

## Fuori scope

Quello che questa issue **non** fa, soprattutto le cose che un lettore
ragionevole si aspetterebbe incluse. È la sezione che evita il
`/revise` numero tre.

## Vincoli che si applicano

Solo quelli che mordono *qui*, con il riferimento: Python 3.9, nessuna
dipendenza nuova, isolamento per account (404 e non 403), build del CSS,
deploy manuale. Non si ricopia `CLAUDE.md`: si nomina la regola che vincola
questo piano e si spiega come.

## Passi

| # | Passo | Chi | File | Dipende da |
|---|---|---|---|---|
| 1 | | <un esecutore di `executors`> / agente principale | | — |

Il passo 0 è sempre il metro di misura e lo scrive l'agente principale: il suo
percorso è `metro_pattern` in `.agentic/config.json`. Ogni altro passo ha un perimetro di file **chiuso**.

## Rischi e trappole

Quelle vere, con il motivo per cui si sa che esistono: un file che si dimentica,
un import che passa i test e si rompe in produzione, un'interfaccia che un altro
modulo legge. Se una trappola è già in `docs/agentic/architecture.md`, si
rimanda lì invece di ripeterla.

## Come si verifica

Le sezioni del test del task, una per fase, con il comando esatto. Più le
quattro suite di regressione di `CLAUDE.md`, che restano verdi.

## Domande aperte

Quello che serve decidere e che il piano **non** può decidere da solo: una
scelta di prodotto, una dipendenza, una migrazione dati. Vuote qui vuol dire
che il piano è autosufficiente — e di solito vuol dire che non si è guardato
abbastanza.
