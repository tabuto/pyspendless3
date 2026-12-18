# gh-23 — Gli otto difetti dei piloti

**Issue**: [#23](https://github.com/tabuto/pyspendless3/issues/23) · **Metro**:
`pyspendless/test/test_gh23.py` · **Doc**: `docs/agentic/workflow.md`

Otto difetti trovati **eseguendo** la pipeline su #10 e #20, non leggendola.
Nessuno impediva di produrre lavoro corretto: tutti e otto richiedevano che
fossi io a chiudere il giro a mano.

> **Eseguita fuori pipeline**, come la #15: tocca `.github/workflows/`,
> `.github/scripts/` e `docs/agentic/`, protetti per un agente. Nessuna fase
> delegata, quindi nessun `fasi/`. Il branch non si chiama `agent/*` apposta.

## Decisioni chiuse

**D1 — `/fix` e `/run` da `agent:pr-review` vogliono la fase.** Era l'opzione
più conservativa fra le tre della issue (forzare tutto, chiedere la fase,
svuotare `fatte`). Forzare **tutte** le fasi sembrava comodo e non lo è: ogni
fase forzata incrementa il proprio contatore di tentativi, e dopo il terzo
`next_attempt` restituisce `blocked`. Due `/fix` senza fase porterebbero ogni
fase a un passo dal blocco permanente, per di più rieseguendo agenti che non
hanno niente da fare. Chiedere la fase costa una lettera all'utente e non
consuma niente.

**D2 — La rete di sicurezza resta, anche se D1 la rende quasi inutile.**
`esegui()` rifiuta una fase forzata che nel grafo non esiste (`/fix F9` su due
fasi girava a vuoto e usciva verde) e non si dichiara verde se non ha eseguito
la fase che gli era stata chiesta. Sono due righe: il giorno in cui si aggiunge
un comando nuovo, il difetto non torna.

**D3 — Le istruzioni si accodano al file di fase, non lo sostituiscono.** Il
blocco in coda dichiara che chiariscono il mandato e che perimetro, "Fatto
quando" e divieti restano quelli del file. Vanno **solo** alla fase forzata: le
altre, se girano, girano sul proprio mandato.

**D4 — Output multilinea in forma heredoc.** `GITHUB_OUTPUT` legge
`chiave=valore` fino al primo a capo: un testo su più righe diventava
spazzatura, o altre chiavi. Delimitatore lungo e casuale, perché un testo che
contenesse proprio quella riga chiuderebbe il blocco in anticipo.

**D5 — Il commit del gate si dichiara: `[gate] …`.** La deroga sul metro non si
eredita da chi sei — e non si potrebbe: il `tasker` committa con la stessa
identità del bot. Si chiede, nel soggetto. Un commit di fase che portasse
`[gate]` nel titolo resta un commit di fase: il prefisso della fase lo scrive lo
script, e la furbata non compra niente. La cancellazione resta vietata a tutti.

**D6 — `pr-ready` non fa fallire un giro riuscito.** Il flip del draft è un
limite del `GITHUB_TOKEN` (`Resource not accessible by integration`), non un
permesso mancante: sul rifiuto si commenta la issue e si esce 0. Resta fatale la
PR che non si trova, che è un guasto vero. Il corpo si **innesta** sotto quello
del `tasker` invece di sostituirlo, perché lì c'è il `Closes #n` che chiude la
issue al merge, e si sostituisce in place se il giro si ripete.

**D7 — Alla chiusura della issue se ne vanno tutte le label `agent:*`**,
`agent:go` compresa: rimetterla è il modo di ricominciare, e lasciarla attaccata
lo impedirebbe. La chiusura non lancia nessun job: è l'unica azione `pulisci`
del router.

**D8 — Il commento di stato ha un'intestazione.** È l'unico oggetto che
l'utente deve saper trovare e, in certi casi, modificare a mano; il marker che
lo identifica è un commento HTML, quindi invisibile.

## Una regressione, mia, trovata strada facendo

La #15 ha rinominato `OWNER` in `OWNERS` e ha lasciato `router.OWNER` dentro
`run_phases.esito()`: `AttributeError` alla fine di **ogni** giro di fasi, con
le label mai applicate e il job rosso su un lavoro riuscito. Era già su `main`.
Nessun test chiamava `esito`, e nessuno avrebbe potuto accorgersene prima del
prossimo giro.

Corretta, e con essa il buco che l'ha fatta passare: la sezione `moduli` del
metro controlla che ogni `router.<nome>` e ogni `agentic_config.<nome>` usati
esistano davvero. È un controllo strutturale, non un caso di prova: vale per il
prossimo rename, non per questo.

## Come questo metro è scritto

Tutti e otto i difetti erano invisibili alla lettura del codice. Per questo i
controlli eseguono invece di leggere il sorgente dove possono:

- il rifiuto di un comando si giudica **come lo legge l'utente**, cioè dopo il
  Markdown di GitHub: un segnaposto fuori dai backtick sparisce;
- `pr_pronta` gira con `gh` sostituito, perché il difetto non sta nel codice che
  scrive il corpo ma nel **rifiuto** del flip, che va tollerato;
- le due reti di sicurezza di `esegui()` girano con il grafo delle fasi
  sostituito, e si pretende l'eccezione;
- il commit del gate si giudica con il presidio vero, su undici casi che
  includono il tentativo di comprarsi la deroga.

## Fuori scope

Il `/model` resta senza transizione da `agent:pr-review`: non è emerso nei
piloti e aggiungerlo senza un caso d'uso sarebbe inventare. Il corpo della PR
non prova a riassumere *cosa* fa il codice: dice chi ha fatto cosa, con quale
modello e in quanti tentativi, e lascia il resto alla review.
