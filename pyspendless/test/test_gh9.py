#!/usr/bin/env python3
"""Copertura del primo login OAuth: whitelist, account, categorie (issue #9).

Non e' pytest (il progetto non lo usa): e' uno script di controllo con assert
espliciti, Checker e sys.exit(0/1), su SQLite **in-memory** creato al volo.
Non tocca in nessun caso il database configurato in .env.

Nasce dalla rimozione di test_task1_3.py (MB-014), che mostrava questo stesso
flusso senza misurarlo: nessun assert, nessun sys.exit, e il database di .env
aperto in scrittura. Qui si verifica il comportamento di
UserRepository.create_user_from_oauth, che e' il punto in cui si decide **chi
entra nell'applicazione e in quale account atterra**.

    .venv/bin/python test/test_gh9.py whitelist   # la porta
    .venv/bin/python test/test_gh9.py creazione   # cosa nasce al primo login
    .venv/bin/python test/test_gh9.py limiti      # secondo login, membri, guasti
    .venv/bin/python test/test_gh9.py             # tutte

Due comportamenti attuali vengono **fissati** qui senza essere giudicati, con
il motivo scritto accanto: il confronto esatto sull'email in whitelist, e il
riaggancio del google_id quando cambia. Se un giorno si decide di cambiarli,
questo file va cambiato con una decisione esplicita, non di straforo.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)

EMAIL_OK = 'socio@example.invalid'
EMAIL_ALTRO = 'altro-socio@example.invalid'
EMAIL_FUORI = 'estraneo@example.invalid'


# ===========================================================================
# Infrastruttura
# ===========================================================================

class Checker:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.failures = []

    def section(self, titolo):
        print('\n== {} =='.format(titolo))

    def check(self, descrizione, condizione, dettaglio=''):
        if condizione:
            self.passed += 1
            print('  OK   {}'.format(descrizione))
        else:
            self.failed += 1
            self.failures.append(descrizione)
            print('  FAIL {}{}'.format(
                descrizione, ' -> {}'.format(dettaglio) if dettaglio else ''))

    def missing(self, cosa, dettaglio=''):
        self.failed += 1
        self.failures.append(cosa)
        print('  FAIL manca {}{}'.format(
            cosa, ' -> {}'.format(dettaglio) if dettaglio else ''))

    def summary(self):
        print('\n' + '-' * 68)
        print('{} controlli superati, {} falliti'.format(self.passed, self.failed))
        if self.failures:
            print('\nFalliti:')
            for f in self.failures:
                print('  - {}'.format(f))
        return 0 if self.failed == 0 else 1


def in_memory_factory():
    """Engine in-memory, senza passare da conf: qui .env non serve.

    repository.py importa solo models, quindi non si carica conf e non si
    rischia di leggere il database di sviluppo. E' la differenza con
    test_task1_3.py, che apriva get_db_session().
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from models import Base

    engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)


TEMPLATE = [('Spesa casa', 'expense'), ('Trasporti', 'expense'),
            ('Stipendio', 'income'), ('Giroconto', 'transfer')]


def semina(db, whitelist=(EMAIL_OK,)):
    """Whitelist e template di categoria: il minimo perche' il flusso esista."""
    from models import EmailWhitelist, CategoryTemplate

    for email in whitelist:
        db.add(EmailWhitelist(email=email))
    for nome, tipo in TEMPLATE:
        db.add(CategoryTemplate(name=nome, type=tipo))
    db.commit()


def oauth(email, sub=None, name='Socio Uno'):
    """Il dizionario che arriva da Google: sub, email, name."""
    return {'sub': sub or 'google-{}'.format(email), 'email': email, 'name': name}


def conta(db, classe):
    return db.query(classe).count()


def prova(fn, *args, **kwargs):
    """Chiama e ritorna (valore, errore): un guasto diventa un FAIL leggibile.

    Senza questo, un'implementazione rotta fa uscire uno stack trace e la
    sezione si interrompe a meta': il file direbbe "rotto" senza dire DOVE.
    """
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:                   # noqa: BLE001 - e' il dato
        return None, '{}: {}'.format(type(exc).__name__, exc)


# ===========================================================================
# SEZIONE 'whitelist' — la porta
# ===========================================================================

def check_whitelist(checker):
    checker.section('whitelist -- chi entra e chi no')

    try:
        from models import Account, User, Category
        from repository import UserRepository, UnauthorizedError
    except Exception as exc:
        checker.missing('repository.UserRepository / UnauthorizedError',
                        '{}: {}'.format(type(exc).__name__, exc))
        return

    engine, factory = in_memory_factory()
    db = factory()
    semina(db)
    repo = UserRepository(db)

    # 1. Email fuori whitelist: eccezione E nessuna riga creata. Non basta che
    #    l'eccezione arrivi: se arrivasse dopo aver creato l'account, la porta
    #    sarebbe chiusa ma la stanza occupata.
    alzata = None
    try:
        repo.create_user_from_oauth(oauth(EMAIL_FUORI))
    except UnauthorizedError as exc:
        alzata = exc
    except Exception as exc:
        alzata = exc
    checker.check('email fuori whitelist: UnauthorizedError',
                  isinstance(alzata, UnauthorizedError),
                  '{}: {}'.format(type(alzata).__name__, alzata) if alzata else 'nessuna eccezione')
    db.rollback()
    checker.check('email fuori whitelist: non crea NIENTE (ne\' account, ne\' utente, '
                  'ne\' categorie)',
                  (conta(db, Account), conta(db, User), conta(db, Category)) == (0, 0, 0),
                  (conta(db, Account), conta(db, User), conta(db, Category)))

    # 2. Email assente dal payload: la porta resta chiusa. filter_by(email=None)
    #    non trova righe, quindi si cade nel ramo giusto - ma e' un caso che
    #    vale fissare, perche' dipende da un dettaglio di SQLAlchemy.
    alzata = None
    try:
        repo.create_user_from_oauth({'sub': 'google-senza-email', 'name': 'Anonimo'})
    except Exception as exc:
        alzata = exc
    checker.check('payload senza email: UnauthorizedError, non un crash',
                  isinstance(alzata, UnauthorizedError),
                  '{}: {}'.format(type(alzata).__name__, alzata) if alzata else 'nessuna eccezione')
    db.rollback()

    # 3. Il confronto sull'email e' ESATTO (is_email_whitelisted usa
    #    filter_by(email=...)). Una grafia diversa viene rifiutata. Lo fisso
    #    perche' e' il verso prudente: rendere il confronto insensibile alle
    #    maiuscole allargherebbe la porta, e va deciso, non scoperto.
    alzata = None
    try:
        repo.create_user_from_oauth(oauth(EMAIL_OK.upper()))
    except Exception as exc:
        alzata = exc
    checker.check('whitelist: confronto esatto, una grafia diversa non entra '
                  '(comportamento fissato, non giudicato)',
                  isinstance(alzata, UnauthorizedError),
                  '{}: {}'.format(type(alzata).__name__, alzata) if alzata else 'nessuna eccezione')
    db.rollback()

    # 4. La whitelist si controlla PRIMA dell'esistenza dell'utente: togliere
    #    un'email dalla whitelist chiude la porta anche a chi era gia' dentro.
    #    E' la proprieta' che rende la whitelist una revoca e non solo un
    #    invito.
    from models import EmailWhitelist
    utente = repo.create_user_from_oauth(oauth(EMAIL_OK))
    checker.check('utente in whitelist: entra', utente is not None and utente.id is not None)
    db.query(EmailWhitelist).filter_by(email=EMAIL_OK).delete()
    db.commit()
    alzata = None
    try:
        repo.create_user_from_oauth(oauth(EMAIL_OK))
    except Exception as exc:
        alzata = exc
    checker.check('email togliere dalla whitelist: non entra piu\', benche\' l\'utente '
                  'esista (la whitelist e\' una revoca)',
                  isinstance(alzata, UnauthorizedError),
                  '{}: {}'.format(type(alzata).__name__, alzata) if alzata else 'nessuna eccezione')
    db.rollback()
    db.close()


# ===========================================================================
# SEZIONE 'creazione' — cosa nasce al primo login
# ===========================================================================

def check_creazione(checker):
    checker.section('creazione -- account, utente e categorie al primo login')

    try:
        from models import Account, User, Category, CategoryTemplate
        from repository import UserRepository
    except Exception as exc:
        checker.missing('repository.UserRepository',
                        '{}: {}'.format(type(exc).__name__, exc))
        return

    engine, factory = in_memory_factory()
    db = factory()
    semina(db, whitelist=(EMAIL_OK, EMAIL_ALTRO))
    repo = UserRepository(db)

    utente, errore = prova(repo.create_user_from_oauth, oauth(EMAIL_OK, name='Socio Uno'))
    if errore or utente is None:
        checker.missing('il primo login non riesce affatto', errore)
        db.close()
        return

    checker.check('primo login: nasce un utente con ruolo owner',
                  utente.role == 'owner', utente.role)
    checker.check('primo login: public_uid valorizzato (e diverso dal google_id)',
                  bool(utente.public_uid) and utente.public_uid != utente.google_id,
                  utente.public_uid)
    checker.check('primo login: google_id e email sono quelli del payload',
                  (utente.google_id, utente.email) == (oauth(EMAIL_OK)['sub'], EMAIL_OK),
                  (utente.google_id, utente.email))
    checker.check('primo login: nasce UN solo account', conta(db, Account) == 1,
                  conta(db, Account))

    account = db.query(Account).one()
    checker.check('l\'account prende il nome dell\'utente ("Account di <nome>")',
                  account.name == 'Account di Socio Uno', account.name)
    checker.check('l\'utente e\' legato a quell\'account',
                  utente.account_id == account.id, (utente.account_id, account.id))

    # Le categorie: una per template, con name, type e template_id copiati.
    # Il conteggio da solo non basterebbe: va verificato che copi i valori
    # giusti, non che crei il numero giusto di righe vuote.
    categorie = db.query(Category).filter_by(account_id=account.id).all()
    checker.check('una categoria per ogni CategoryTemplate',
                  len(categorie) == conta(db, CategoryTemplate),
                  (len(categorie), conta(db, CategoryTemplate)))
    atteso = sorted(TEMPLATE)
    ottenuto = sorted((c.name, c.type) for c in categorie)
    checker.check('le categorie copiano name e type dal template',
                  ottenuto == atteso, ottenuto)
    checker.check('ogni categoria punta al template da cui viene (template_id)',
                  all(c.template_id is not None for c in categorie),
                  [c.template_id for c in categorie])

    # Isolamento: un secondo socio in whitelist non atterra nell'account del
    # primo. E' il vincolo che CLAUDE.md mette prima di tutti gli altri.
    secondo, errore = prova(repo.create_user_from_oauth, oauth(EMAIL_ALTRO, name='Socio Due'))
    if errore or secondo is None:
        checker.missing('il secondo utente in whitelist non riesce a entrare', errore)
        db.close()
        return
    checker.check('un secondo utente in whitelist nasce in un account SUO, non '
                  'in quello del primo',
                  secondo.account_id != utente.account_id,
                  (secondo.account_id, utente.account_id))
    checker.check('e con le sue categorie, non quelle del primo',
                  db.query(Category).filter_by(account_id=secondo.account_id).count()
                  == len(TEMPLATE),
                  db.query(Category).filter_by(account_id=secondo.account_id).count())
    db.close()


# ===========================================================================
# SEZIONE 'limiti' — secondo login, membri invitati, guasti
# ===========================================================================

def check_limiti(checker):
    checker.section('limiti -- idempotenza, membri invitati, guasto a meta\'')

    try:
        from sqlalchemy.exc import SQLAlchemyError
        from models import Account, User, Category
        from repository import UserRepository
    except Exception as exc:
        checker.missing('repository.UserRepository',
                        '{}: {}'.format(type(exc).__name__, exc))
        return

    engine, factory = in_memory_factory()
    db = factory()
    semina(db, whitelist=(EMAIL_OK, EMAIL_ALTRO))
    repo = UserRepository(db)

    primo, errore = prova(repo.create_user_from_oauth, oauth(EMAIL_OK))
    if errore or primo is None:
        checker.missing('il primo login non riesce affatto', errore)
        db.close()
        return
    id_primo, account_primo = primo.id, primo.account_id

    # 1. Secondo login: ritorna lo stesso utente, non ne crea un altro e non
    #    duplica le categorie. E' il caso che capita a ogni accesso.
    di_nuovo, errore = prova(repo.create_user_from_oauth, oauth(EMAIL_OK))
    checker.check('secondo login: ritorna lo stesso utente',
                  errore is None and di_nuovo is not None and di_nuovo.id == id_primo,
                  errore or (di_nuovo.id if di_nuovo else None, id_primo))
    if errore:
        db.rollback()
    checker.check('secondo login: nessun account in piu\'', conta(db, Account) == 1,
                  conta(db, Account))
    checker.check('secondo login: nessuna categoria duplicata',
                  db.query(Category).filter_by(account_id=account_primo).count()
                  == len(TEMPLATE),
                  db.query(Category).filter_by(account_id=account_primo).count())

    # 2. Stessa email, google_id diverso: il codice RIAGGANCIA l'utente al
    #    nuovo google_id e committa, perche' cerca per email prima che per
    #    google_id. Lo fisso qui perche' e' una decisione implicita: significa
    #    che l'identita' e' l'email, non l'account Google. Se un giorno si
    #    vuole il contrario, questo controllo deve diventare rosso e farsi
    #    cambiare di proposito.
    riagganciato, errore = prova(repo.create_user_from_oauth,
                                 oauth(EMAIL_OK, sub='google-sub-nuovo'))
    checker.check('stessa email con google_id diverso: riaggancia lo stesso utente '
                  '(l\'identita\' e\' l\'email - comportamento fissato)',
                  errore is None and riagganciato is not None
                  and riagganciato.id == id_primo,
                  errore or (riagganciato.id if riagganciato else None, id_primo))
    checker.check('e il google_id viene aggiornato sulla riga esistente',
                  riagganciato is not None and riagganciato.google_id == 'google-sub-nuovo',
                  riagganciato.google_id if riagganciato else errore)
    if errore:
        db.rollback()
    checker.check('senza creare un secondo utente', conta(db, User) == 1, conta(db, User))

    # 3. Membro invitato: con account_id si entra in un account esistente, come
    #    'member', e NON si creano categorie nuove - sarebbero doppioni di
    #    quelle dell'account che ospita.
    categorie_prima = db.query(Category).filter_by(account_id=account_primo).count()
    membro, errore = prova(repo.create_user_from_oauth,
                           oauth(EMAIL_ALTRO, name='Socio Due'),
                           account_id=account_primo)
    if errore or membro is None:
        checker.missing('l\'invito di un membro in un account esistente non riesce',
                        errore)
        db.rollback()
        db.close()
        return
    checker.check('membro invitato: ruolo member, non owner',
                  membro.role == 'member', membro.role)
    checker.check('membro invitato: nell\'account che lo ospita',
                  membro.account_id == account_primo,
                  (membro.account_id, account_primo))
    checker.check('membro invitato: nessun account nuovo', conta(db, Account) == 1,
                  conta(db, Account))
    checker.check('membro invitato: nessuna categoria nuova (sarebbero doppioni)',
                  db.query(Category).filter_by(account_id=account_primo).count()
                  == categorie_prima,
                  db.query(Category).filter_by(account_id=account_primo).count())
    db.close()

    # 4. Guasto a meta': se la copia delle categorie fallisce, non resta un
    #    account orfano. L'account viene flushato PRIMA delle categorie, quindi
    #    senza il rollback resterebbe in sessione e il prossimo commit lo
    #    scriverebbe. Si forza il guasto sostituendo il metodo privato: non
    #    esiste un modo realistico di far fallire la copia a comando, e il
    #    comportamento che interessa e' quello del gestore dell'errore.
    # Engine NUOVO, non solo una sessione nuova: in_memory_factory usa
    # StaticPool, quindi due sessioni dello stesso engine vedono lo stesso
    # database e la semina andrebbe in UNIQUE constraint failed.
    engine2, factory2 = in_memory_factory()
    db2 = factory2()
    semina(db2)
    repo2 = UserRepository(db2)

    def esplode(_account_id):
        raise SQLAlchemyError('copia delle categorie fallita a meta\'')

    repo2._create_default_categories = esplode
    alzata = None
    try:
        repo2.create_user_from_oauth(oauth(EMAIL_OK))
    except Exception as exc:
        alzata = exc
    checker.check('guasto nella copia delle categorie: l\'errore arriva al chiamante',
                  isinstance(alzata, SQLAlchemyError),
                  '{}: {}'.format(type(alzata).__name__, alzata) if alzata else 'nessuna eccezione')
    # Qui il rollback NON lo fa il test: e' proprio quello che si misura.
    # L'account viene flushato prima delle categorie, quindi senza il rollback
    # del repository resta in sessione, e il primo commit successivo - un'altra
    # operazione nella stessa richiesta, o il teardown - lo scriverebbe. Si
    # simula quel commit e si conta da una sessione nuova.
    #
    # Prima questa verifica faceva db2.rollback() e poi contava: passava anche
    # togliendo il rollback dal repository, cioe' misurava se stessa.
    _, errore_commit = prova(db2.commit)
    db2.rollback()
    db2.close()
    verifica = factory2()
    checker.check('guasto nella copia: nessun account orfano nemmeno dopo un commit '
                  'successivo (il rollback lo fa il repository)',
                  (conta(verifica, Account), conta(verifica, User)) == (0, 0),
                  (conta(verifica, Account), conta(verifica, User), errore_commit))
    verifica.close()


# ===========================================================================

SECTIONS = {
    'whitelist': check_whitelist,
    'creazione': check_creazione,
    'limiti': check_limiti,
}


def main():
    richiesta = sys.argv[1] if len(sys.argv) > 1 else None
    if richiesta is not None and richiesta not in SECTIONS:
        print('sezioni: {}'.format(', '.join(sorted(SECTIONS))), file=sys.stderr)
        return 2
    nomi = [richiesta] if richiesta else ['whitelist', 'creazione', 'limiti']

    checker = Checker()
    for nome in nomi:
        SECTIONS[nome](checker)
    return checker.summary()


if __name__ == '__main__':
    sys.exit(main())
