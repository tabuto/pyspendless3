# gh-9 — Copertura di test del primo login

*Cosa e perché.* Il contratto di questo lavoro, scritto **prima** del test e non
dopo. Il giro della pipeline non c'è stato: questa issue non è delegabile,
perché il suo deliverable **è** il metro di misura, e il metro non si delega
(`CLAUDE.md`, "Delega a subagent", regola 1). Quindi non ci sono file di fase e
non c'è un branch `agent/9-*`.

## Il problema

`UserRepository.create_user_from_oauth` (`pyspendless/repository.py:57`) decide
**chi entra nell'applicazione e in quale account atterra**. Non aveva nessun
test. L'unico file che lo nominava era `test_task1_3.py`, rimosso con MB-014:
senza `assert`, senza `sys.exit`, e con il database di `.env` aperto in
scrittura. Copertura apparente, copertura zero.

È la stessa area dei tre findings di priorità Alta di
`backlog/task24-0-auth-assessment.md`.

## Cosa verifica il metro

`pyspendless/test/test_gh9.py`, tre sezioni selezionabili, SQLite in-memory,
`conf` mai importato — quindi `.env` non viene nemmeno letto.

| Sezione | Cosa fissa |
|---|---|
| `whitelist` | email fuori whitelist → `UnauthorizedError` **e nessuna riga creata**; payload senza email → stessa cosa, non un crash; confronto esatto sull'email; la whitelist vale anche per chi è già dentro, quindi è una revoca e non solo un invito |
| `creazione` | al primo login nascono un `Account` chiamato come l'utente, un `User` `owner` con `public_uid` proprio, e una `Category` per ogni `CategoryTemplate` con `name`, `type` e `template_id` copiati; un secondo socio in whitelist atterra in un **account suo** |
| `limiti` | secondo login idempotente (stesso utente, nessun account in più, nessuna categoria duplicata); `google_id` diverso sulla stessa email → riaggancio; membro invitato → `member`, nessuna categoria nuova; guasto nella copia delle categorie → nessun account orfano |

## I due comportamenti che il metro FISSA senza giudicarli

Scritti qui perché un test che fissa una scelta implicita deve dire che lo sta
facendo, altrimenti il primo che la cambia pensa di aver rotto qualcosa invece
di aver deciso qualcosa.

1. **Il confronto sull'email in whitelist è esatto.** `is_email_whitelisted` usa
   `filter_by(email=...)`, quindi una grafia con maiuscole diverse **non entra**.
   È il verso prudente: renderlo insensibile alle maiuscole allargherebbe la
   porta, e va deciso, non scoperto.
2. **L'identità è l'email, non l'account Google.** Con la stessa email e un
   `sub` diverso, l'utente esistente viene riagganciato al nuovo `google_id`,
   che viene sovrascritto e committato — perché la ricerca per email precede
   quella per `google_id`.

## Fuori scope, di proposito

- `complete_onboarding`, che è un'altra funzione e merita il suo giro;
- la rotta `/auth/callback` e il giro OAuth vero: qui si misura il repository,
  non Flask né Google;
- la decisione se quel test entri fra le suite di regressione di `CLAUDE.md`.
  Oggi sono quattro; diventerebbero cinque, e va deciso quando questo file ha
  qualche settimana di vita.

## Come si verifica

```bash
cd pyspendless
.venv/bin/python test/test_gh9.py            # 29 controlli, exit 0
.venv/bin/python test/test_gh9.py whitelist  # una sezione
```

In CI gira da sé: `ci.yml` ricava il metro dalla cartella `issue/gh-<n>/`
toccata dalla PR, oltre che dal nome del branch `agent/<n>-<slug>`.

**Mutanti uccisi** (la prova che il metro misura): salto del controllo di
whitelist (5 rossi), membro invitato che nasce `owner`, categorie create anche
per il membro invitato, `rollback` rimosso dal gestore dell'errore, ricerche
dell'utente esistente che non trovano mai niente (3 rossi).
