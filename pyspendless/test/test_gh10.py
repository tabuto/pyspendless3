#!/usr/bin/env python3
"""Il metro di /version: versione dell'app e dell'interprete (issue #10).

Non e' pytest (il progetto non lo usa): e' uno script di controllo con Checker
e sys.exit(0/1).

    .venv/bin/python test/test_gh10.py

/version non apre nessuna connessione al database, quindi qui non si tocca
nessun DB e non serve ne' un engine in-memory ne' il monkeypatch di
get_db_session: si importa app e si usa il test client di Flask. Importare app
fa leggere .env a conf, ma nessuna query parte.

Tre cose che questo file fissa, e perche':

- `version` deve restare **identico** a _APP_VERSION. E' il passo 6 della
  procedura di rilascio e dev_mcp_check.py:490 interroga l'endpoint: il campo
  nuovo si aggiunge accanto, non al posto di quello che c'era.
- le chiavi devono essere **esattamente due**. E' il modo di far fallire il
  prossimo "gia' che ci sono" che aggiunge dati d'ambiente a un endpoint
  pubblico e senza autenticazione.
- `python` deve essere **solo il numero** (3.10.12), non sys.version: quello
  porta dietro compilatore e data di build, cioe' informazione sull'host che
  la issue vieta esplicitamente.

Il confronto e' con platform.python_version() dell'interprete che esegue il
test, non con un valore fisso: la proprieta' utile e' che l'endpoint riporti
*il proprio* interprete, e un valore fisso andrebbe riscritto a ogni upgrade.
"""

import io
import os
import platform
import re
import sys

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PKG)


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

    def riepilogo(self):
        print('\n' + '-' * 68)
        print('{} controlli superati, {} falliti'.format(self.passed, self.failed))
        if self.failures:
            print('\nFalliti:')
            for f in self.failures:
                print('  - {}'.format(f))
        return 1 if self.failed else 0


def main():
    checker = Checker()
    checker.section('version -- versione app e interprete')

    import app as app_module

    atteso_app = app_module._APP_VERSION
    atteso_py = platform.python_version()

    with app_module.app.test_client() as client:
        risposta = client.get('/version')

    checker.check('/version risponde 200',
                  risposta.status_code == 200, risposta.status_code)
    corpo = risposta.get_json(silent=True)
    checker.check('/version risponde con un oggetto JSON',
                  isinstance(corpo, dict), repr(corpo))
    if not isinstance(corpo, dict):
        return checker.riepilogo()

    checker.check('il corpo ha esattamente le chiavi version e python '
                  '(un endpoint pubblico non accumula dati d\'ambiente)',
                  set(corpo.keys()) == set(['version', 'python']),
                  sorted(corpo.keys()))
    checker.check('version e\' identico a _APP_VERSION (lo legge la procedura '
                  'di rilascio e dev_mcp_check.py)',
                  corpo.get('version') == atteso_app,
                  '{!r} invece di {!r}'.format(corpo.get('version'), atteso_app))
    checker.check('python e\' la versione dell\'interprete che sta eseguendo '
                  'l\'app, non un valore fisso',
                  corpo.get('python') == atteso_py,
                  '{!r} invece di {!r}'.format(corpo.get('python'), atteso_py))
    valore = corpo.get('python')
    # Non si ancora a ^\d+\.\d+\.\d+$ perche' una prerelease legittima
    # (3.11.0rc1) lo farebbe fallire a torto. La proprieta' vera e' un'altra:
    # niente spazi (sys.version porta compilatore e data di build) e niente
    # separatori di percorso (sys.executable porta l'albero del filesystem).
    checker.check('python e\' solo la versione: niente compilatore, data di build '
                  'o percorsi (sys.version e sys.executable sono vietati)',
                  isinstance(valore, str)
                  and re.match(r'^\d+\.\d+\.\d+', valore) is not None
                  and re.search(r'\s', valore) is None
                  and '/' not in valore and '\\' not in valore,
                  repr(valore))

    # Il mutante che sopravvive a tutto il resto: 'python': '3.10.12' scritto a
    # mano. In locale e in CI l'interprete E' 3.10.12, quindi il confronto con
    # platform.python_version() passerebbe, e il campo mentirebbe il giorno
    # dell'upgrade - cioe' esattamente quando serve. L'utente ha deciso che il
    # valore si ricava, non si scrive: qui si pretende la chiamata nel
    # sorgente, senza imporre se avvenga a import o a ogni richiesta.
    sorgente = io.open(os.path.join(PKG, 'app.py'), encoding='utf-8').read()
    checker.check('il campo si ricava da platform.python_version(), non e\' una '
                  'costante scritta a mano in app.py',
                  'platform.python_version()' in sorgente,
                  'una costante uguale per caso all\'interprete locale '
                  'passerebbe tutti gli altri controlli')

    return checker.riepilogo()


if __name__ == '__main__':
    sys.exit(main())
