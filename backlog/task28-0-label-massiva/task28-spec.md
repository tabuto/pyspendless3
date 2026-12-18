# Task 28.0 — Aggiunta e rimozione di label nella correzione massiva

**Stato**: **PIANIFICATO** — specifica scritta, nessuna riga di codice.
**Data**: 2026-11-20 (specifica), **2026-12-18 (revisione: la rimozione)**.
**Piano per fase**: lo scrive la **pipeline agentica** (task29-0) a partire
dalla issue che cita questa specifica. I file in `fasi/` sono il piano a mano
della versione di novembre, che copriva la sola aggiunta: restano come storia e
**non** si eseguono. Vedi §11.
**Versione app di partenza**: `_APP_VERSION = "0.4.1"` ([app.py:39](../../pyspendless/app.py))
**Repo**: `tabuto/pyspendless3`, branch `main`.
**Issue**: [#25](https://github.com/tabuto/pyspendless3/issues/25) — e' la
issue che la pipeline lavora; questa specifica e' il suo *cosa e perche'*.
**Dipende da**: task26-0 (labels), **implementato** (commit `b5f748d`):
`labels.py`, `LabelRepository`, `ps-labels.js` e il registro `LABEL` ci sono
già. Questo task non li ridisegna, li usa.
**Interferisce con**: task25-0 (localizzazione, `PIANIFICATO`): introduce
stringhe nuove in 2 template. Vedi §10 R3.
**Nuove dipendenze**: **nessuna**. Nessuna migrazione, nessuna colonna nuova.
**Vincolo di ambiente**: il virtualenv del progetto è **Python 3.9**
(`pyspendless/.venv`): niente `match`, niente `str | None` nelle annotazioni.

---

## 0. Che cosa cambia rispetto alla versione del 2026-11-20

La specifica di novembre copriva **solo l'aggiunta**. Questa revisione aggiunge
l'operazione inversa e la maschera che la rende utilizzabile:

| Novità | Dove |
|---|---|
| La modale mostra **tutte le label presenti nel resultset filtrato**, con quanti movimenti ne portano ciascuna | §7.1 |
| Da quell'elenco si **tolgono** le label scelte, su tutti i movimenti filtrati | §3, §4 |
| La rimozione passa per `labels.remove_label`, che cerca la label nel testo della nota con `LABEL_RE` e toglie tutte le occorrenze | §4.2 |
| La stessa label chiesta in aggiunta **e** in rimozione è un `400`, non una precedenza da indovinare | §3, D13 |
| Il registro `LABEL` **non** si tocca quando una label sparisce dalle note | D14 |
| Il piano per fase non è più scritto a mano: lo produce la pipeline | §11 |

Non cambia niente di quello che la versione di novembre aveva già deciso
sull'aggiunta: D1…D11 restano in piedi, e i criteri A1…A12 pure.

---

## 1. Obiettivo

Permettere di **aggiungere e togliere label** su tutti i movimenti che
soddisfano i filtri correnti di `/movements`, dalla stessa modale della
correzione massiva che oggi cambia categoria e descrizione.

Il vincolo che decide tutto il resto:

> **Né aggiungere né togliere è sostituire: la nota di ogni movimento resta la
> sua.**

Oggi l'unico modo di mettere o levare una label in blocco è riscrivere la nota —
che è esattamente il rischio R1 del task26-0 (`task26-spec.md` §15): la
correzione massiva sostituisce integralmente la nota e **cancella** le label dei
movimenti filtrati, insieme al testo. Per questo nessuna delle due operazioni
nuove può passare dal campo "Nuova descrizione": non esiste un testo unico da
applicare a N movimenti con N note diverse. Entrambe avvengono **per
movimento**, lato server, con le stesse funzioni pure che usa il form del
singolo movimento (`labels.add_label`, `labels.remove_label`).

La rimozione, oggi, esiste solo in due forme e nessuna delle due va bene qui:
a mano movimento per movimento, oppure `LabelRepository.delete_label`, che
toglie la label da **tutte** le note dell'account e cancella anche la riga del
registro. Quello che manca è togliere una label **a un sottoinsieme**, scelto
con i filtri, senza buttare via la label.

### Criteri di accettazione

**Aggiunta** (invariati rispetto a novembre):

| # | Criterio |
|---|---|
| A1 | Con 3 movimenti filtrati che hanno note diverse, aggiungere `#casa` lascia a ciascuno il suo testo e gli aggiunge ` #casa` in coda. |
| A2 | Un movimento senza nota (`NULL` o `''`) diventa `#casa`. |
| A3 | L'operazione è idempotente: rilanciarla non raddoppia la label, e un movimento che ha già `#CASA` non viene riscritto (la grafia esistente non si tocca). |
| A4 | Si possono aggiungere più label in una sola operazione, nell'ordine in cui sono state scelte. |
| A5 | Le label nuove finiscono nel registro `LABEL` dell'account (una riga per label, grafia canonica) e quelle esistenti riusano la grafia del registro. Il registro si interroga **una volta per operazione**, non una volta per movimento. |
| A6 | Un movimento la cui nota supererebbe `MAX_NOTE_LENGTH`, o che ha già `MAX_LABELS_PER_MOVEMENT` label, viene **saltato** e non modificato; la risposta dice quanti sono stati saltati e l'interfaccia lo riporta. |
| A7 | Un nome di label non valido nel payload è un **400**, non un'omissione silenziosa. |
| A8 | Aggiungere label **non** richiede il filtro per tipo (Entrata/Uscita): quel vincolo riguarda il cambio di categoria e resta solo lì. |
| A9 | La risposta conserva il campo `updated` con il significato di oggi; `skipped` e `labels` si aggiungono. Nessun chiamante esistente cambia comportamento. |
| A10 | Il campo a chip della modale ha la stessa grammatica e gli stessi rifiuti del form movimento (riuso di `ps-labels.js`, non una seconda implementazione). |
| A11 | Senza JavaScript o con il CDN di Tom Select giù, la modale continua a fare quello che fa oggi (categoria + descrizione): i campi label si nascondono, non bloccano l'Applica. |
| A12 | Isolamento per account (task24-0): i filtri restano quelli della sessione, la label viene registrata solo nell'account chiamante, e i movimenti di altri account non si toccano. |

**Rimozione e maschera** (nuovi):

| # | Criterio |
|---|---|
| A13 | La modale elenca le label presenti nei movimenti filtrati, ciascuna con il numero di movimenti che la portano. Due grafie della stessa label (`#coop`, `#COOP`) sono **una** voce sola. |
| A14 | L'elenco riguarda il **resultset filtrato**, non l'intero account: una label registrata ma assente dai movimenti filtrati non compare. |
| A15 | Togliere `#casa` la rimuove da tutte le occorrenze di ogni movimento filtrato che la porta, qualunque sia la grafia, e lascia intatto il resto del testo. |
| A16 | Una nota che conteneva solo quella label diventa stringa vuota, non `NULL`, e il movimento non sparisce. |
| A17 | La rimozione non salta nessun movimento: accorcia la nota e non può sforare `MAX_NOTE_LENGTH` né `MAX_LABELS_PER_MOVEMENT`. Un movimento che la label non ce l'ha è un no-op e conta fra gli `updated`, come oggi. |
| A18 | La stessa label chiesta in aggiunta **e** in rimozione nella stessa richiesta è un `400`: nessun movimento viene scritto. |
| A19 | Togliere l'ultima occorrenza di una label dai movimenti filtrati **non** cancella la sua riga dal registro `LABEL`: resta nell'autocompletamento e nella pagina Impostazioni. |
| A20 | Con zero label nel resultset la sezione lo dice e non mostra un elenco vuoto; con zero movimenti filtrati l'operazione è un no-op (`updated == 0`) e non scrive niente. |
| A21 | L'elenco delle label del resultset si calcola **senza una query per movimento**: le note sono già in memoria nel render di `/movements`. |

---

## 2. Che cosa c'è già (ricognizione del 2026-11-20, riverificata il 2026-12-18)

Sette fatti del codice attuale su cui si appoggia tutto. Nessuno va cambiato.

| Dove | Fatto |
|---|---|
| [app.py:937](../../pyspendless/app.py) | `POST /api/movements/bulk-update` legge `category_id` e `note` dal JSON, prende i filtri dalla **query string** con `_parse_movement_filters()` ([app.py:498](../../pyspendless/app.py)) e risponde `{'updated': N}`. È l'unico punto da estendere lato rotte. |
| [repository.py:1095](../../pyspendless/repository.py) | `MovementRepository.bulk_update_movements(account_id, filters, category, category_id, note)` rilegge i movimenti con `get_movements_for_account(**filters)`, assegna gli stessi valori a tutti e fa **un solo** `commit()`. L'unico chiamante è la rotta sopra. |
| [repository.py:682](../../pyspendless/repository.py) | `LabelRepository.sync_from_note(account_id, note)` estrae le label da un testo, crea o riusa le righe `LABEL` (con savepoint sul vincolo UNIQUE) e **ritorna la nota canonicalizzata**. Costa da 1 a N query: va chiamata una volta, non per movimento. |
| [labels.py:128](../../pyspendless/labels.py) | `add_label(note, name)` è già esattamente la semantica che serve: append in coda, idempotente case-insensitive, `None`/`''` → `#name`. Non va scritta, va usata. |
| [labels.py:163](../../pyspendless/labels.py) | `remove_label(note, name)` idem per il verso opposto: trova le occorrenze con `LABEL_RE`, le toglie **tutte**, confronta i nomi in minuscolo e normalizza gli spazi del risultato. Su `None` ritorna `''`; su un nome non valido ritorna la nota invariata. |
| [ps-labels.js:272](../../pyspendless/static/js/ps-labels.js) | `initField(el)` costruisce il campo a chip su Tom Select con la grammatica del server, la ricerca su `/api/labels`, la creazione al volo e i rifiuti con messaggio sotto il campo. **Pretende** una textarea (`data-ps-labels-target`) e, se non la trova, esce senza fare nulla. È il solo punto del componente da estendere. |
| [app.py:626](../../pyspendless/app.py) | Il render di `/movements` **non è paginato**: `movements` è l'intero resultset filtrato (la paginazione a 20 vive solo su `/api/movements`, [app.py:831](../../pyspendless/app.py)). Per questo l'elenco delle label del resultset è un conteggio in memoria sulle note già caricate, e non una query nuova (A21). |

E un ottavo fatto, che è il motivo per cui questo task esiste:
[ps-setting-labels.html:13](../../pyspendless/templates/ps-setting-labels.html)
avvisa l'utente che la correzione massiva **cancella** le label. Dopo questo
task l'avviso va riscritto: resta vero per la sostituzione della nota, non è più
tutta la verità.

---

## 3. Il contratto dell'API

`POST /api/movements/bulk-update?<filtri>` — due campi nuovi nel body:

```json
{
  "category_id": 3,
  "note": "testo nuovo",
  "add_labels": ["casa", "Bollette"],
  "remove_labels": ["vecchia"]
}
```

| Campo | Regola |
|---|---|
| `add_labels` | lista di stringhe, 1..`MAX_LABELS_PER_MOVEMENT` elementi. Un `#` iniziale si accetta e si toglie. Ogni nome passa per `labels.is_valid`. |
| `remove_labels` | lista di stringhe, stessa grammatica e stesso trattamento del `#`. Il limite **non** è `MAX_LABELS_PER_MOVEMENT`: vedi D12. |
| validazione | serve **almeno uno** fra `category_id`, `note`, `add_labels`, `remove_labels` (oggi: almeno uno fra i primi due). |
| non una lista | `400` `{'error': '<campo> deve essere una lista di nomi'}`. |
| nome non valido | `400` `{'error': 'Label non valida: <nome>'}` — e **nessun** movimento viene scritto. |
| troppi nomi | `400` con il limite nel messaggio. |
| stessa label nelle due liste | `400` `{'error': 'Label sia aggiunta che rimossa: <nome>'}`, confronto in minuscolo — e **nessun** movimento viene scritto (A18, D13). |

Risposta `200`:

```json
{"updated": 42, "skipped": 2, "labels": ["casa", "bollette"], "removed": ["vecchia"]}
```

- `updated`: movimenti che soddisfano i filtri e sono stati scritti — **lo
  stesso significato di oggi**;
- `skipped`: movimenti lasciati intatti per i limiti di §6 — solo l'aggiunta li
  produce (A17);
- `labels`: le grafie **canoniche** aggiunte (quelle del registro, che possono
  differire da quelle digitate). Serve all'interfaccia per dire *che cosa* ha
  aggiunto, e al metro per verificare il riuso del registro;
- `removed`: i nomi tolti, normalizzati. Non passa dal registro: la rimozione
  non lo interroga (D14).

Il vincolo "per cambiare categoria filtra prima per tipo"
([app.py:965](../../pyspendless/app.py)) **non** si estende alle label: resta
legato alla presenza di `category_id` (A8).

---

## 4. La regola, per movimento

Nel repository, due parametri in più e un solo punto che decide:

```python
def bulk_update_movements(self, account_id, filters, category=None,
                          category_id=None, note=None, add_labels=None,
                          remove_labels=None):
```

Per ogni movimento che soddisfa i filtri, **in quest'ordine**:

1. `category_id` → `m.category_id`, `m.category` (come oggi);
2. `note` → `m.note = <nota canonicalizzata>`, identica per tutti (come oggi);
3. `remove_labels` → `m.note = reduce(remove_label, nomi, m.note)`;
4. `add_labels` → `m.note = reduce(add_label, nomi_canonici, m.note)`.

L'ordine non è arbitrario:

- `note` prima delle label, perché con `note` **e** label nella stessa richiesta
  le label vanno applicate al testo nuovo. L'inverso (label aggiunte e poi
  cancellate dalla sostituzione) sarebbe un'operazione che annulla metà di sé.
  Resta vero che la sostituzione della nota cancella le label *preesistenti*: è
  R1, non si risolve qui (§10).
- `remove_labels` prima di `add_labels`, perché è l'unico ordine che non dipende
  dal caso: le due liste non possono avere nomi in comune (A18), quindi
  l'ordine fra loro non cambia il risultato, e metterlo per iscritto evita che
  due implementazioni diano due note diverse per gli spazi.

### 4.1 L'aggiunta

Invariata: `labels.add_label` in coda, idempotente, con i salti di §6.

### 4.2 La rimozione

`labels.remove_label(note, nome)`, una volta per nome richiesto. La funzione
esiste, ha i suoi casi di test nel task26-0, e fa quello che serve senza
scrivere una riga nuova di logica:

- cerca le occorrenze con `LABEL_RE`, cioè **sul testo della nota**: le label
  non hanno una colonna, vivono dentro `Movement.note`, e la regex è il modo in
  cui si trovano;
- toglie **tutte** le occorrenze, non la prima;
- confronta i nomi in minuscolo, quindi `#COOP` se ne va anche se l'utente ha
  chiesto `coop` (A15);
- normalizza gli spazi del risultato, quindi `'pane #casa latte'` → `'pane
  latte'` con un solo spazio. È il comportamento già collaudato della funzione,
  non una scelta di questo task: va detto perché significa che **la rimozione
  può cambiare la spaziatura di una nota** anche dove non c'era la label;
- su una nota fatta solo di quella label ritorna `''`, non `None` (A16).

Nessun movimento viene saltato dalla rimozione (A17): togliere accorcia, e
nessuno dei due limiti di §6 può essere violato togliendo.

---

## 5. Il registro si interroga una volta, e solo per aggiungere

```python
canon_note = label_repo.sync_from_note(account_id, ' '.join('#' + n for n in add_labels))
canon_names = labels.extract(canon_note)
```

Una chiamata sola costruisce le righe `LABEL` mancanti e restituisce le grafie
canoniche; il resto del lavoro è manipolazione di stringhe in memoria.

Chiamare `sync_from_note` per movimento darebbe lo stesso risultato facendo da
1 a N query **per ciascuno** dei 2000 movimenti di un filtro annuale. È la
differenza fra un'operazione e un timeout, ed è un controllo del metro (§9).

Tre conseguenze volute:

- **Con zero movimenti filtrati non si registra niente.** La risoluzione del
  registro avviene solo se c'è almeno un movimento da scrivere: altrimenti
  un filtro sbagliato lascerebbe nel registro label mai usate, che l'utente
  dovrebbe poi cancellare a mano dalla pagina Impostazioni.
- **Le grafie già scritte nelle note non si riscrivono.** `add_label` è
  idempotente case-insensitive: un movimento con `#COOP` resta `#COOP` anche se
  il registro dice `#coop`. Uniformare le grafie è il lavoro di
  `LabelRepository.rename_label`, che ha una sua UI e un suo conteggio.
- **La rimozione non lo interroga affatto.** Non crea righe (non ne servono) e
  non ne cancella (D14): `remove_label` lavora sulla stringa, punto.

---

## 6. Casi limite: quando un movimento si salta

Riguarda la **sola aggiunta** (A17). Due limiti vivono in `conf.py`
([conf.py:98](../../pyspendless/conf.py)): `MAX_NOTE_LENGTH = 500` e
`MAX_LABELS_PER_MOVEMENT = 10`. Il form del singolo movimento li fa rispettare
rifiutando l'input; qui l'input è uno e i movimenti sono N, quindi la decisione
è **per movimento**:

| Situazione | Esito |
|---|---|
| `len(nota + ' #label') > MAX_NOTE_LENGTH` | movimento **saltato**, nota invariata, `skipped += 1` |
| il movimento ha già `MAX_LABELS_PER_MOVEMENT` label distinte e la nuova non è fra quelle | movimento **saltato**, `skipped += 1` |
| il movimento ha già `MAX_LABELS_PER_MOVEMENT` label **fra cui** quella richiesta | **non** è un salto: `add_label` è un no-op e il movimento conta fra gli `updated` |
| più label richieste e solo una sfora | le precedenti restano applicate, il movimento conta fra gli `updated` **e** fra gli `skipped`; il conteggio è "quanti movimenti non hanno ricevuto tutto", ed è questo che il messaggio dice |

Le alternative sono peggiori: troncare la nota perde testo scritto
dall'utente, e far fallire tutta l'operazione per un movimento su cinquecento
la rende inutilizzabile proprio sui filtri larghi, che sono il suo caso d'uso.

Un caso che **non** è un limite ma va detto: rimuovere e poi aggiungere nella
stessa richiesta può far rientrare nei 500 caratteri un movimento che
altrimenti sarebbe stato saltato. È una conseguenza dell'ordine di §4, è
desiderabile, e il metro la fissa invece di lasciarla al caso.

---

## 7. L'interfaccia

Tutto nella modale `#bulkEditModal`
([ps-show-mov.html:260](../../pyspendless/templates/ps-show-mov.html)), dopo
"Nuova descrizione": prima quello che c'è (e si può togliere), poi quello che
si aggiunge.

### 7.1 Le label del resultset

L'elenco si calcola nel render di `/movements`, sulle note già in memoria
(§2, settimo fatto): `labels.extract_norm` per movimento, un `Counter` sui nomi
normalizzati. Zero query per movimento (A21).

La grafia da mostrare è quella del **registro**, che è anche quella che
l'autocompletamento propone: serve una lettura della sola tabella `LABEL`
dell'account (nomi e `name_norm`, senza conteggi), non
`get_labels_with_counts`, che per contare rilegge **tutti** i movimenti
dell'account ed è pensata per la pagina Impostazioni, non per ogni apertura di
`/movements`. Se un nome normalizzato non è nel registro (nota scritta prima del
task26-0, o importata), si mostra la prima grafia incontrata nelle note.

Nella modale diventa una lista di chip selezionabili, ciascuna col conteggio:

```
Label presenti nei movimenti filtrati
[ #casa (12) ] [ #coop (7) ] [ #bollette (3) ]
Seleziona quelle da togliere: verranno rimosse dalla nota di tutti i movimenti filtrati.
```

- Una chip selezionata è "da togliere", con uno stato visivo che non si confonde
  con "selezionata per essere aggiunta": barrata, non evidenziata.
- Con il resultset senza label, la sezione dice che non ce ne sono e non mostra
  una lista vuota (A20).
- Con molte label l'elenco scorre invece di allungare la modale all'infinito: su
  un filtro annuale le label distinte possono essere decine (R7).

### 7.2 Il campo a chip per aggiungere

```html
<div class="mb-3" data-ps-labels-wrap>
  <label for="bulk-labels" class="ps-label">Aggiungi label</label>
  <select id="bulk-labels" multiple
          data-ps-labels-standalone
          data-ps-labels-max="{{ max_labels_per_movement }}"></select>
  <p class="ps-help" data-ps-labels-message hidden></p>
  <p class="ps-help">
    Le label si <strong>aggiungono</strong> alla nota di ogni movimento: il
    testo esistente non si perde.
  </p>
</div>
```

Tre cose che non sono dettagli:

1. **`data-ps-labels-standalone`, non `data-ps-labels`.** L'auto-attivazione di
   `ps-labels.js` ([ps-labels.js:470](../../pyspendless/static/js/ps-labels.js))
   gira al `DOMContentLoaded`, quando il `<dialog>` è chiuso e quindi
   `display:none`: Tom Select inizializzato lì calcola larghezze e posizione del
   dropdown sbagliate. È la stessa trappola per cui il multi-select delle
   categorie aspetta `shown.bs.collapse`
   ([ps-show-mov.html:572](../../pyspendless/templates/ps-show-mov.html)). Qui
   l'init si lega a `shown.bs.modal`, emesso da `ps-ui.js`, `{ once: true }`.
2. **Modalità standalone del componente**, non un secondo campo a chip. Senza
   `data-ps-labels-target` oggi `initField` esce subito; dopo questo task,
   quando il target manca, il campo è la fonte di verità di sé stesso: niente
   sincronizzazione con una textarea, niente controllo su `MAX_NOTE_LENGTH`
   (non c'è una nota da misurare: la misura la fa il server, per movimento), e
   `createFilter` conserva grammatica e limite sul numero di chip. Il valore si
   legge da `el.tomselect.items`.
3. **Nessuno dei due campi rende il tipo obbligatorio.** L'Applica si abilita se
   c'è una categoria **o** una nota **o** almeno una chip da aggiungere **o**
   almeno una label selezionata da togliere.

### 7.3 La conferma

La conferma e il messaggio finale nominano **le due liste separatamente** — che
cosa viene aggiunto e che cosa tolto — e, se `skipped > 0`, dicono quanti
movimenti non hanno ricevuto tutto e perché. La rimozione è irreversibile e
tocca testo che l'utente non ha scritto in questa schermata: deve poterla
leggere prima di confermare (R5).

`max_labels_per_movement` e `max_note_length` oggi non arrivano al template di
`/movements` (il `render_template` di [app.py:626](../../pyspendless/app.py) non
li passa, a differenza di quello del form): vanno aggiunti al contesto insieme
all'elenco delle label del resultset, nella stessa fase che tocca `app.py`.

---

## 8. Decisioni

| # | Decisione | Perché |
|---|---|---|
| **D1** | Il payload porta `add_labels` (lista), non un campo singolo. | Il campo a chip è già multiplo e il costo è identico: una label sola è il caso con un elemento. Un campo singolo si sarebbe dovuto allargare al primo uso reale. |
| **D2** | `add_labels` **aggiunge**, non sostituisce. | È il punto del task: oggi la sola strada per mettere una label in blocco cancella le note (R1 del task26-0). |
| **D3** | L'append è per movimento, lato server, con `labels.add_label`. | N note diverse non hanno un testo comune da applicare. E la funzione esiste già, con 112 casi di test alle spalle. |
| **D4** | Il registro `LABEL` si interroga una volta per operazione. | Vedi §5: la differenza fra un'operazione e un timeout su un filtro annuale. |
| **D5** | Le grafie già presenti nelle note non si riscrivono. | Uniformare le grafie è `rename_label`, con la sua UI e il suo conteggio: farlo di nascosto dentro un'altra operazione sorprenderebbe. |
| **D6** | Movimento che sforerebbe i limiti → saltato e contato. | Troncare perde testo dell'utente; fallire tutto rende inutile la funzione sui filtri larghi (§6). |
| **D7** | Nome non valido → `400`. Nel filtro per label si ignora in silenzio ([app.py:535](../../pyspendless/app.py)). | La query string è input non fidato di una navigazione; qui è un'azione deliberata su N movimenti, e il silenzio sarebbe una modifica mancata senza spiegazione. |
| **D8** | Init del campo a chip alla prima apertura della modale. | Tom Select in un contenitore `display:none` sbaglia le misure: trappola già pagata nel task26-0. |
| **D9** | `updated` conserva il significato di oggi; `skipped`, `labels` e `removed` si aggiungono. | Il JS esistente legge `updated`: cambiargli significato romperebbe un contratto per un dettaglio di presentazione. |
| **D10** | Nessuna colonna, nessuna migrazione, nessuna dipendenza. | Le label vivono in `Movement.note` e nel registro che esiste già: il deploy resta `git pull` + Reload. |
| **D11** | La modale **non** guadagna una casella "conserva le label esistenti" per la sostituzione della nota. | È R1, un problema diverso (la nota sostituita porta via tutto) con una sua decisione da prendere. Mescolarlo qui raddoppierebbe i casi di test e la superficie dell'operazione. Resta `MB-NNN` se darà fastidio nell'uso. |
| **D12** | Si toglie **scegliendo dall'elenco del resultset**, non scrivendo un pattern. Il limite su `remove_labels` non è `MAX_LABELS_PER_MOVEMENT` ma un tetto di sanità sul payload (il numero di label del resultset può superare 10). | La regex è il *come* della rimozione, non il *cosa*: `remove_label` trova la label nel testo con `LABEL_RE` perché le label non hanno una colonna. Lasciar scrivere il pattern all'utente sposterebbe nel suo campo di testo il potere di cancellare qualunque parte della nota, con un input non fidato che va in una regex del server. Se un giorno servirà "togli tutte le `#spesa-*`", sarà una decisione sua, con anteprima obbligatoria. |
| **D13** | La stessa label in entrambe le liste → `400`. | Le due precedenze possibili (vince l'aggiunta / vince la rimozione) sono entrambe difendibili, quindi nessuna è ovvia: indovinare vorrebbe dire che metà degli utenti ottiene il contrario di quello che ha chiesto, in silenzio. |
| **D14** | Togliere una label dalle note **non** tocca il registro `LABEL`. | I filtri selezionano un sottoinsieme: che la label sparisca dai movimenti filtrati non dice niente su quelli fuori dal filtro. E cancellare la riga toglierebbe la label dall'autocompletamento di tutto l'account come effetto collaterale di un'operazione su dodici movimenti. Cancellarla davvero è `delete_label`, che ha la sua UI in Impostazioni. |
| **D15** | L'elenco delle label del resultset si calcola nel render, in memoria, e non da una rotta nuova. | La pagina non è paginata: le note sono già tutte lì (§2). Una rotta nuova rifarebbe la stessa query per dare la stessa risposta, e avrebbe bisogno dei filtri un'altra volta. |

---

## 9. Che cosa deve contenere il metro

Il metro lo scrive l'utente al gate manuale della pipeline: per la issue #25 è
`pyspendless/test/test_gh25.py` (`metro_pattern` di `.agentic/config.json`). Quindi
questa sezione dice **quali casi deve coprire**, non in quale file. Tre sezioni
indipendenti (`repo`, `api`, `contract`), SQLite **in-memory**, convenzione di
`test_task26_0.py`.

### Sezione `repo`

| # | Caso | Atteso |
|---|---|---|
| 1 | 3 movimenti con note `'pane'`, `'latte #spesa'`, `None` + `add_labels=['casa']` | `'pane #casa'`, `'latte #spesa #casa'`, `'#casa'` |
| 2 | rilancio della stessa chiamata | note invariate (idempotenza) |
| 3 | movimento con `'spesa #CASA'` + `add_labels=['casa']` | invariato: la grafia esistente non si riscrive (D5) |
| 4 | `add_labels=['casa', 'auto']` | append nell'ordine passato: `'pane #casa #auto'` |
| 5 | registro: `#Casa` digitata con `#casa` già in `LABEL` | nelle note finisce `#casa` (grafia canonica), e `LABEL` non guadagna una seconda riga |
| 6 | registro: label nuova | una riga sola in `LABEL`, grafia come digitata |
| 7 | spia su `LabelRepository.sync_from_note` con 5 movimenti filtrati | chiamata **una volta sola** (D4) |
| 8 | `note='rifatta'` + `add_labels=['casa']` | tutte le note diventano `'rifatta #casa'` |
| 9 | `category_id` + `add_labels` nella stessa chiamata | categoria cambiata **e** label aggiunta |
| 10 | nota di 497 caratteri + `['casa']` (`+5`) | movimento saltato, nota invariata, `skipped == 1` |
| 11 | movimento con 10 label + `['undicesima']` | saltato, `skipped == 1` |
| 12 | movimento con 10 label fra cui `#casa` + `['casa']` | **non** saltato, nota invariata, conta fra gli `updated` |
| 13 | `filters` che selezionano 2 movimenti su 5 | solo quei 2 cambiano |
| 14 | zero movimenti filtrati | `updated == 0`, `skipped == 0`, **nessuna riga nuova** in `LABEL` (§5) |
| 15 | isolamento: account B con gli stessi filtri | i movimenti di A non si toccano, e `LABEL` di B non vede la label di A |
| 16 | `add_labels=None` e `remove_labels=None` (chiamata vecchia stile) | comportamento identico a oggi: è la prova di non-regressione del contratto del repository |
| 17 | note `'pane #casa'`, `'#casa spesa #casa'`, `'latte'` + `remove_labels=['casa']` | `'pane'`, `'spesa'`, `'latte'`: tutte le occorrenze, testo intatto, spazi normalizzati (A15) |
| 18 | nota `'#casa'` + `remove_labels=['casa']` | `''`, non `None`; il movimento esiste ancora (A16) |
| 19 | nota `'spesa #CASA'` + `remove_labels=['casa']` | `'spesa'`: la rimozione è case-insensitive anche se l'aggiunta non riscrive le grafie |
| 20 | `remove_labels=['casa']` su movimenti che non la portano | nessuna modifica, `updated` conta i filtrati, `skipped == 0` (A17) |
| 21 | `remove_labels=['casa', 'auto']` | entrambe sparite dalle note che le avevano |
| 22 | `add_labels=['nuova']` + `remove_labels=['vecchia']` nella stessa chiamata | la nota perde `#vecchia` e guadagna `#nuova` in coda (§4) |
| 23 | nota di 505 caratteri con `#vecchia` (8 char + spazio) + `remove_labels=['vecchia']` e `add_labels=['x1']` | il movimento **non** è saltato: la rimozione ha fatto posto (§6, ultimo paragrafo) |
| 24 | `remove_labels=['casa']` quando nessun altro movimento dell'account la porta | la riga `#casa` è **ancora** in `LABEL` (A19, D14) |
| 25 | `remove_labels` + `filters` che selezionano 2 su 5 | i 3 fuori filtro conservano la label |
| 26 | isolamento: `remove_labels` su account A | i movimenti e il registro di B invariati |

### Sezione `api`

| # | Caso | Atteso |
|---|---|---|
| 1 | `{"add_labels": ["casa"]}` | `200`, `{'updated': N, 'skipped': 0, 'labels': ['casa'], 'removed': []}` |
| 2 | `{"add_labels": ["#casa"]}` | `200`: il `#` si accetta e si toglie |
| 3 | `{"add_labels": ["a"]}`, `["ciao!"]`, `["x"*31]`, `["-x-"]` | `400`, e **nessun** movimento modificato |
| 4 | `{"add_labels": "casa"}` (stringa) | `400` |
| 5 | `{}` e `{"add_labels": []}` | `400` "Specificare almeno…" |
| 6 | 11 nomi in `add_labels` | `400` con il limite nel messaggio |
| 7 | solo `add_labels`, **senza** `category_type` nei filtri | `200` (A8) |
| 8 | `category_id` di un altro account | `404` (comportamento di oggi, da non rompere) |
| 9 | senza sessione | `401` |
| 10 | `GET /movements` reso dal test client | la pagina contiene `data-ps-labels-max="10"`: il contesto del `render_template` non è stato dimenticato (§7) |
| 11 | `{"remove_labels": ["casa"]}` | `200`, `{'removed': ['casa']}`, le note filtrate non hanno più la label |
| 12 | `{"remove_labels": ["#casa"]}`, `["CASA"]` | `200`: `#` tolto, confronto in minuscolo |
| 13 | `{"remove_labels": ["ciao!"]}`, `"casa"` (stringa), `[]` da sola | `400`, nessun movimento modificato |
| 14 | `{"add_labels": ["casa"], "remove_labels": ["CASA"]}` | `400` "sia aggiunta che rimossa", **nessuna** scrittura (A18) |
| 15 | `{"remove_labels": [...]}` oltre il tetto di D12 | `400` con il limite nel messaggio |
| 16 | `{"remove_labels": ["casa"]}` senza sessione | `401` |
| 17 | `GET /movements` con 3 movimenti, due dei quali hanno `#casa` e uno `#COOP` | la pagina elenca `#casa` con conteggio 2 e una sola voce per `#coop`/`#COOP` (A13, A14) |
| 18 | `GET /movements` con un filtro che esclude i movimenti con label | la sezione dichiara che non ci sono label, e non elenca quelle dell'account (A14, A20) |

### Sezione `contract`

Controlli **statici** su template e JS (lettura del file + regex), convenzione
di `test_task19_0.py`: non aprono un browser.

| Controllo | Perché |
|---|---|
| `ps-show-mov.html` ha `id="bulk-labels"` con `multiple`, `data-ps-labels-standalone`, `data-ps-labels-max` | è il campo per aggiungere |
| lo stesso `<select>` **non** ha `data-ps-labels` | altrimenti l'auto-init al `DOMContentLoaded` lo costruirebbe nel `<dialog>` chiuso (D8) |
| il JS della modale cita `shown.bs.modal` e `#bulkEditModal` con `once` | l'init rimandato è il contratto, non un'ottimizzazione |
| il payload del `fetch` di `bulk-edit-apply-btn` contiene `add_labels` **e** `remove_labels` | altrimenti un campo si vede e non fa niente |
| il JS legge `skipped` dalla risposta | A6: il salto va detto, non nascosto |
| la modale ha la sezione delle label del resultset, con il conteggio per label e uno stato "da togliere" distinto | A13, §7.1 |
| la conferma nomina aggiunte e rimozioni separatamente | §7.3, R5 |
| `ps-labels.js` cita `data-ps-labels-standalone` e `initField` restituisce l'istanza | la modalità standalone esiste e il chiamante può leggere le chip |
| `ps-setting-labels.html` non afferma più che la correzione massiva "rimuove tutte le label" come unica verità, e cita aggiunta e rimozione mirata | §2, ottavo fatto |
| il conteggio di `bootstrap.` in `ps-show-mov.html` resta **0** | il task19-0 ha rimosso Bootstrap: lo shim di `ps-ui.js` non va allungato |
| `node tools/check-labels-js.mjs` esce `0` se `node` c'è, altrimenti il controllo si salta dichiarandolo | la grammatica JS deve restare allineata a `labels.py` dopo la modifica al file |

---

## 10. Rischi e cose fuori perimetro

| # | Rischio / limite | Trattamento |
|---|---|---|
| **R1** | La sostituzione della nota continua a cancellare le label preesistenti (R1 del task26-0). | **Fuori perimetro** (D11). L'avviso in `ps-setting-labels.html` va aggiornato, non rimosso: resta vero per la sostituzione. |
| **R2** | La rotta `bulk-update` **non** valida oggi la lunghezza di `note` contro `MAX_NOTE_LENGTH`, mentre il percorso nuovo rispetta il limite per movimento. | Incoerenza preesistente, non introdotta qui. Si apre una voce `MB-NNN` in `backlog/00-task-minor-bugfix.md` e **non** si corregge in questo task (nessun refactoring collaterale). |
| **R3** | Stringhe nuove in 2 template, mentre task25-0 (localizzazione) è `PIANIFICATO`. | Si scrivono in italiano come il resto: quando il task25-0 passerà, le avvolgerà con tutte le altre. Nessun `_()` anticipato. |
| **R4** | `updated` conta i movimenti scritti, non quelli *cambiati*: con una label già presente su tutti, `updated == N` e nulla è cambiato. Vale anche per la rimozione di una label che nessuno ha. | È il significato di oggi (D9) e il messaggio dell'interfaccia dice "aggiornati", non "modificati". Un conteggio dei soli movimenti realmente cambiati sarebbe un dato in più da far quadrare con `skipped`: non lo si introduce. |
| **R5** | L'operazione resta non reversibile, e la rimozione cancella testo che l'utente non ha scritto in questa schermata. | L'avviso rosso già presente nella modale resta, e la conferma nomina le due liste (§7.3). |
| **R6** | Il filtro per label (`?label=...`) combinato con l'aggiunta della stessa label è un no-op completo; combinato con la **rimozione** della stessa label svuota il resultset su cui si è appena lavorato (ricaricando la pagina, i movimenti spariscono dal filtro). | Nessun errore: è il comportamento corretto, ed è anzi il caso d'uso principale ("filtra per `#vecchia`, togli `#vecchia`"). Va però detto nel messaggio finale, perché l'elenco che si svuota sotto gli occhi sembra un bug. |
| **R7** | Un filtro largo può contenere decine di label distinte: l'elenco di §7.1 diventa un muro di chip. | Problema di presentazione, non di perimetro: elenco scorrevole, ordinato per conteggio decrescente. Niente ricerca e niente paginazione nell'elenco: se serviranno, saranno una voce di backlog con un uso reale alle spalle. |
| **R8** | La rimozione normalizza gli spazi dell'intera nota, anche dove la label non c'era (`'a  b #x'` → `'a b'`). | È il contratto collaudato di `remove_label` (§4.2) e riusarlo vale più di una seconda implementazione che conservi gli spazi. Va scritto nel metro come comportamento atteso, non scoperto in produzione. |

---

## 11. Fasi

Il piano per fase **non è più in questo task**: lo scrive la pipeline agentica
(task29-0) a partire dalla issue che cita questa specifica. Il gate umano fra
triage, piano, task e fasi resta, e il metro lo scrive l'utente prima che la
prima fase parta (§9).

I file `fasi/fase-0.md` … `fasi/fase-4.md` sono il piano a mano scritto il
2026-11-20, quando il task copriva la sola aggiunta: restano nel repo come
storia e **non** vanno eseguiti. Ciascuno lo dichiara in testa.

Resta vero, e va passato alla pipeline come vincolo, quello che il piano a mano
aveva stabilito sul **perimetro**: `repository.py`, `app.py` e la presentazione
(`ps-labels.js` + i due template) sono tre lavori separati, in quest'ordine,
perché ognuno ha un criterio di chiusura verificabile da solo — e perché la
presentazione non si giudica con un test: la verifica visiva in light e dark,
`./tools/build-css.sh` e le quattro suite di regressione di `CLAUDE.md` sono
l'ultimo passo, e lo fa chi guarda.

---

## 12. File toccati

| File | Che cosa |
|---|---|
| `pyspendless/test/test_gh25.py` | **nuovo** — il metro, 3 sezioni (§9) |
| `pyspendless/repository.py` | `bulk_update_movements`: parametri `add_labels` e `remove_labels`, append e rimozione per movimento, conteggio dei salti; lettura dei soli nomi del registro per le grafie di §7.1 |
| `pyspendless/app.py` | `api_bulk_update_movements`: validazione delle due liste, rifiuto della label in entrambe, risposta con `skipped`/`labels`/`removed`; `render_template('ps-show-mov.html')`: `max_labels_per_movement`, `max_note_length`, elenco delle label del resultset con i conteggi |
| `pyspendless/static/js/ps-labels.js` | `initField`: modalità standalone senza textarea, ritorno dell'istanza |
| `pyspendless/templates/ps-show-mov.html` | sezione delle label del resultset, campo `#bulk-labels`, init su `shown.bs.modal`, payload con le due liste, conferma e messaggio finale |
| `pyspendless/templates/ps-setting-labels.html` | avviso riscritto (sostituzione ≠ aggiunta ≠ rimozione mirata) |
| `pyspendless/static/css/ps-tailwind.css` | ricompilato **solo se** la presentazione ha introdotto classi nuove |
| `backlog/features.md` | riga del task28-0 |
| `backlog/00-task-minor-bugfix.md` | voce `MB-NNN` per R2 |
