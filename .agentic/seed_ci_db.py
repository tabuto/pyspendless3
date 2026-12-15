#!/usr/bin/env python3
"""Semina il database usa-e-getta che serve alle suite di regressione in CI.

test_task19_0.py non usa SQLite in-memory come le altre suite: fa un
_fake_login sul "primo utente presente nel DB locale". In CI quel database
non esiste, e senza schema la suite solleva OperationalError. Con lo schema
ma senza dati si limita a uno SkipTest, che non e' un test verde.

Il seme e' il minimo che fa passare il contratto DOM del task19-0: il select
delle spese ricorrenti di ps-add-mov.html legge gli attributi data-* dalle
RecurrentMovement, quindi senza una ricorrente la pagina e' vuota e il
contratto risulta violato per assenza di dati.

Idempotente: ogni elemento viene creato solo se manca, riconoscendolo per la
sua chiave naturale. Rilanciarlo non duplica nulla.

Il percorso del database arriva SOLO da DATABASE_URL. Non si legge .env e non
si scrive mai in data/pyspendless.db: conf.py, se la variabile manca, ripiega
proprio su quel file.
"""

import datetime
import os
import sys
import uuid

# Il controllo va fatto PRIMA di importare conf: conf carica .env e, senza
# DATABASE_URL nell'ambiente, usa il database di sviluppo. Qui si ferma prima.
URL = os.environ.get('DATABASE_URL', '')
if not URL:
    sys.exit('seed_ci_db: DATABASE_URL non impostata, rifiuto di scrivere '
             'nel database di default')
if 'pyspendless.db' in URL:
    sys.exit('seed_ci_db: DATABASE_URL punta a pyspendless.db (il database di '
             'sviluppo), rifiuto')

# Il file sta in .agentic/, quindi il repo e' UN livello sopra. Finche' stava in
# .github/scripts/ i livelli erano due, e spostandolo (issue #15) il percorso e'
# rimasto indietro: `import conf` falliva con ModuleNotFoundError dentro il
# setup, cioe' prima che qualunque fase partisse. Si ricava dalla cartella del
# file e non si scrive a mano, cosi' spostarlo di nuovo non lo rompe.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'pyspendless'))

import conf  # noqa: E402  (deve venire dopo i controlli sopra e il sys.path)
import models  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

EMAIL_CI = 'ci@example.invalid'


def semina(db):
    """Crea ciascun elemento del seme se manca. Restituisce i nomi creati."""
    creati = []

    account = db.query(models.Account).filter_by(name='CI').first()
    if account is None:
        account = models.Account(name='CI')
        db.add(account)
        db.flush()
        creati.append('account')

    if db.query(models.User).filter_by(email=EMAIL_CI).first() is None:
        db.add(models.User(public_uid='ci-uid', google_id='ci-google',
                           email=EMAIL_CI, name='CI',
                           account_id=account.id, role='admin'))
        creati.append('utente')

    wallet = db.query(models.Wallet).filter_by(code='CI').first()
    if wallet is None:
        wallet = models.Wallet(code='CI', name='Cassa CI', currency='EUR',
                               account_id=account.id, order_index=0)
        db.add(wallet)
        creati.append('wallet')

    spesa = db.query(models.Category).filter_by(name='Spesa CI').first()
    if spesa is None:
        spesa = models.Category(name='Spesa CI', account_id=account.id,
                                type='expense', order_index=0)
        db.add(spesa)
        creati.append('categoria spesa')

    entrata = db.query(models.Category).filter_by(name='Entrata CI').first()
    if entrata is None:
        entrata = models.Category(name='Entrata CI', account_id=account.id,
                                  type='income', order_index=1)
        db.add(entrata)
        creati.append('categoria entrata')

    # Serve che wallet e categorie abbiano id prima di referenziarli.
    db.flush()

    if db.query(models.Movement).filter_by(note='movimento di CI').first() is None:
        oggi = datetime.date.today()
        db.add(models.Movement(id=str(uuid.uuid4()), move_date=oggi,
                               move_year=oggi.year, move_month=oggi.month,
                               category=str(spesa.id), wallet=wallet.code,
                               expense=10, note='movimento di CI',
                               user=EMAIL_CI, account_id=account.id,
                               category_id=spesa.id, wallet_id=wallet.id))
        creati.append('movimento')

    if db.query(models.RecurrentMovement).filter_by(name='Ricorrente CI').first() is None:
        db.add(models.RecurrentMovement(name='Ricorrente CI',
                                        category_id=spesa.id,
                                        wallet_id=wallet.id, expense=25,
                                        note='ricorrente di CI',
                                        account_id=account.id))
        creati.append('ricorrente')

    return creati


def main():
    engine = conf.get_db_engine()
    models.Base.metadata.create_all(engine)

    db = sessionmaker(bind=engine)()
    try:
        creati = semina(db)
        db.commit()
    finally:
        db.close()

    if creati:
        print('seed: creati {}'.format(', '.join(creati)))
    else:
        print('seed: gia presente, nessuna modifica')


if __name__ == '__main__':
    main()
