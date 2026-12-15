#!/usr/bin/env python3
"""Rigenera il subset delle icone Bootstrap Icons di PySpendless (issue #20).

Sul modello di tools/build-css.sh: produce due file versionati,
pyspendless/static/fonts/ps-icons.woff2 e pyspendless/static/css/ps-icons.css,
a partire dalle sole classi bi-* che il progetto usa davvero. Il font completo
non entra mai nel repo: lo zip sta in tools/, fuori da git (spec.md, D1).

Uso (dalla radice del repo):

    pyspendless/.venv/bin/python tools/build-icons.py --censisci
        stampa le classi bi-* usate, una per riga. Non scarica e non importa
        nulla di esterno: e' cio' che esegue test/test_gh20.py scan.

    pyspendless/.venv/bin/python tools/build-icons.py --controlla bi-hash
        verifica che le classi indicate esistano nel set completo di Bootstrap
        Icons. Scarica lo zip se manca. Esce 1, senza traceback, se una classe
        non esiste: un rifiuto governato, non un crash.

    pyspendless/.venv/bin/python tools/build-icons.py
        rigenera ps-icons.woff2 e ps-icons.css. Richiede fonttools e brotli,
        strumenti di sviluppo fuori da requirements.txt (spec.md, D2).
"""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PKG = os.path.join(ROOT, 'pyspendless')
CSS_OUT = os.path.join(PKG, 'static', 'css', 'ps-icons.css')
WOFF2_OUT = os.path.join(PKG, 'static', 'fonts', 'ps-icons.woff2')

# Fonte fissata (spec.md, D1 e punto 7). Gli hash si verificano prima di usare
# qualunque byte dello zip: un file alterato o sostituito non entra mai nel
# subset. Il font e' un binario che nessuno rilegge nel diff, quindi l'hash
# e' l'unico controllo che conta: piu' rigido di build-css.sh di proposito.
VERSIONE = '1.13.1'
ZIP_NOME = 'bootstrap-icons-{}.zip'.format(VERSIONE)
ZIP_URL = 'https://github.com/twbs/icons/releases/download/v{}/{}'.format(
    VERSIONE, ZIP_NOME)
ZIP_SHA256 = '999021e12fab5c9ede5e4e7072eb176122be798b2f99195acf5dda47aef8fc93'
ZIP_PATH = os.path.join(TOOLS, ZIP_NOME)
FONT_IN = 'bootstrap-icons-{}/fonts/bootstrap-icons.woff'.format(VERSIONE)
FONT_SHA256 = 'f55513b7b591cb84a3b87ff0e34ea24d4831d6fedc22e54b911ca64b5b544a15'
JSON_IN = 'bootstrap-icons-{}/bootstrap-icons.json'.format(VERSIONE)

# Misura del 2026-12-13 (spec.md, "Cosa deve succedere"): il conto e' esatto,
# e' un numero scritto a mano di proposito. Se il censimento cambia, lo si
# ferma e lo si segnala: non si allarga la regex per far tornare i conti.
CLASSI_ATTESE = 60

# Limiti del peso del woff2: un subset di 60 glifi pesa circa 5 KB, il font
# completo in woff2 circa 134 KB. Fuori da questa forchetta l'output e' vuoto
# (un bug) oppure e' il font intero (un errore di selezione): in entrambi i
# casi non si scrive niente. Stessi limiti della sezione `files` del metro.
PESO_MIN = 1024
PESO_MAX = 60000

# Il censimento e' DUPLICATO, di proposito, in test/test_gh20.py: il metro non
# importa lo script (importarlo lo costringerebbe a dipendere da fonttools, e
# un metro che chiede allo script "quanto fa" non misura niente). Qui e la'
# le due definizioni devono coincidere, e il metro lo verifica.
RE_CLASSE = re.compile(r'bi-[a-z0-9-]+')
ALBERI = [
    os.path.join(PKG, 'templates'),
    os.path.join(PKG, 'static', 'js'),
]

# Una regola generata da questo script: .bi-x::before{content:"\f000"}.
RE_REGOLA_CSS = re.compile(r'\.bi-[a-z0-9-]+::before\{content:"\\[0-9a-f]{4}"\}')
RE_SRC = re.compile(r'src:[^;}]*')
SRC_WOFF2 = 'src:url("../fonts/ps-icons.woff2") format("woff2")'


class ErroreScript(Exception):
    """Un errore che lo script ha deciso: messaggio in italiano, exit 1."""


def _leggi(percorso):
    return io.open(percorso, encoding='utf-8', errors='replace').read()


def censimento():
    """Le classi bi-* usate nel progetto, come insieme.

    Cerca ovunque e non solo dentro class="...": bi-chevron-right e
    bi-chevron-down compaiono in ps-nav.html anche come stringhe passate a
    classList.add/remove (MB-009, note). Il '-' finale dei prefissi si scarta:
    e' il segno di un nome costruito a pezzi, non di una classe.
    """
    trovate = set()
    for albero in ALBERI:
        for cartella, _, nomi in os.walk(albero):
            for nome in nomi:
                for token in RE_CLASSE.findall(_leggi(os.path.join(cartella, nome))):
                    trovate.add(token.rstrip('-'))
    # Solo il primo livello di pyspendless/: il .venv e' fuori di proposito,
    # i pacchetti installati contengono 'bi-' dentro parole inglesi.
    for nome in sorted(os.listdir(PKG)):
        if nome.endswith('.py'):
            for token in RE_CLASSE.findall(_leggi(os.path.join(PKG, nome))):
                trovate.add(token.rstrip('-'))
    return set(c for c in trovate if len(c) > len('bi-'))


def _controlla_hash(dati, atteso, nome):
    """Il SHA-256 dei byte deve essere quello fissato: altrimenti si ferma tutto."""
    trovato = hashlib.sha256(dati).hexdigest()
    if trovato != atteso:
        raise ErroreScript(
            'SHA-256 di {} non corrisponde: atteso {}, trovato {}. Non uso il '
            'file. Se e\' un download interrotto, cancellalo e riprova.'.format(
                nome, atteso, trovato))


def _assicura_zip():
    """I byte dello zip, scaricato solo se manca, con SHA-256 verificato.

    Il download va in un .tmp e si sposta sul nome buono solo dopo la verifica:
    un download interrotto o alterato non lascia mai uno zip col nome giusto e
    il contenuto sbagliato. Stessa cura di build-css.sh, piu' l'hash.
    """
    if not os.path.exists(ZIP_PATH):
        tmp = ZIP_PATH + '.tmp'
        print('Scarico {} da {}'.format(ZIP_NOME, ZIP_URL))
        try:
            codice = subprocess.call(
                ['curl', '-fsSL', '--retry', '3', '-o', tmp, ZIP_URL])
        except OSError:
            raise ErroreScript('curl non disponibile: serve per scaricare lo zip.')
        if codice != 0:
            _rimuovi(tmp)
            raise ErroreScript('download fallito (curl exit {}).'.format(codice))
        with open(tmp, 'rb') as f:
            dati = f.read()
        try:
            _controlla_hash(dati, ZIP_SHA256, ZIP_NOME)
        except ErroreScript:
            _rimuovi(tmp)
            raise
        os.replace(tmp, ZIP_PATH)
        return dati
    with open(ZIP_PATH, 'rb') as f:
        dati = f.read()
    _controlla_hash(dati, ZIP_SHA256, ZIP_NOME)
    return dati


def _rimuovi(percorso):
    if os.path.exists(percorso):
        os.remove(percorso)


def _zip_aperto():
    """Lo zip verificato, aperto con zipfile (stdlib)."""
    return zipfile.ZipFile(io.BytesIO(_assicura_zip()))


def _codepoint_json(nome, valore):
    """Il codepoint di una voce di bootstrap-icons.json, come intero.

    Il json 1.13.1 scrive i codepoint come interi decimali (es. 'sun': 62882,
    che e' 0xf5a2). Un valore di altro tipo o fuori dall'intervallo Unicode
    vuol dire che il formato e' cambiato a monte: si ferma, non si indovina.
    """
    if isinstance(valore, int) and not isinstance(valore, bool) and 0 <= valore <= 0x10FFFF:
        return valore
    raise ErroreScript('valore di {} in {} non leggibile come codepoint: {!r}.'.format(
        nome, JSON_IN, valore))


def _nomi_completi(zf):
    """Nome icona -> codepoint, da bootstrap-icons.json: la sola fonte di verita'.

    Il json e' stdlib: `--controlla` non ha bisogno di fonttools, e la CI della
    PR nel venv del job non lo ha. Il cmap del font NON e' una fonte per il
    nome: a un codepoint il font puo' dare un nome diverso (sun -> brightness-high,
    0xf5a2). Il cmap serve solo a confermare, in generazione, che il codepoint
    letto dal json esista nel font.
    """
    try:
        dati = zf.read(JSON_IN)
    except KeyError:
        raise ErroreScript('nello zip manca {}.'.format(JSON_IN))
    try:
        oggetto = json.loads(dati.decode('utf-8'))
    except ValueError:
        raise ErroreScript('{} non e\' JSON valido.'.format(JSON_IN))
    if not isinstance(oggetto, dict) or not oggetto:
        raise ErroreScript('formato di {} inatteso: mi aspettavo un oggetto.'.format(
            JSON_IN))
    return dict((nome, _codepoint_json(nome, valore))
                for nome, valore in oggetto.items())


def _e_classe(c):
    return re.match(r'^bi-[a-z0-9-]+$', c) is not None


def _risolvi(classi, nomi):
    """La UNICA risoluzione classe -> codepoint, usata da --controlla e dalla generazione.

    Ritorna (trovati, mancanti): trovati e' {classe: codepoint}, mancanti la
    lista delle classi che il set completo non ha. Le due modalita' devono
    passare di qui: se risolvessero in due modi, --controlla potrebbe dire di
    si' dove la generazione fallisce, ed e' proprio il caso che il metro non vede.
    """
    trovati, mancanti = {}, []
    for c in classi:
        if _e_classe(c) and c[3:] in nomi:
            trovati[c] = nomi[c[3:]]
        else:
            mancanti.append(c)
    return trovati, mancanti


def _controlla(classi):
    """Rifiuta le classi che il set completo non ha. Esce 0 o 1, mai crash."""
    _, mancanti = _risolvi(classi, _nomi_completi(_zip_aperto()))
    if mancanti:
        for c in mancanti:
            print('ERRORE: la classe {} non esiste in Bootstrap Icons {}.'.format(
                c, VERSIONE), file=sys.stderr)
        return 1
    print('OK: {} classi presenti in Bootstrap Icons {}.'.format(
        len(classi), VERSIONE))
    return 0


def _ignorato_da_git(percorso):
    """True se git ignora il file. Senza git non si puo' dire: non blocca."""
    try:
        return subprocess.call(
            ['git', 'check-ignore', '-q', percorso], cwd=ROOT) == 0
    except OSError:
        print('Nota: git non disponibile, controllo di .gitignore saltato.')
        return False


def _genera():
    classi = sorted(censimento())
    if len(classi) != CLASSI_ATTESE:
        raise ErroreScript(
            'il censimento dà {} classi, non {}: {}. Non genero nulla: se e\' '
            'un\'icona nuova, aggiorna CLASSI_ATTESE qui e in test_gh20.py.'.format(
                len(classi), CLASSI_ATTESE, classi))

    # Gli import pesanti stanno qui dentro, non in testa al file (spec.md, D2):
    # il job costruisce il venv dal solo requirements.txt, e un import in testa
    # farebbe fallire anche --censisci prima di eseguire una riga.
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        import brotli  # noqa: F401  (serve a fonttools per il flavor woff2)
    except ImportError as e:
        raise ErroreScript(
            'mancano gli strumenti di sviluppo ({}). Installali nel venv: '
            '`pyspendless/.venv/bin/pip install fonttools brotli`. Non vanno in '
            'requirements.txt (spec.md, D2).'.format(e.name))

    zf = _zip_aperto()
    try:
        font_dati = zf.read(FONT_IN)
    except KeyError:
        raise ErroreScript('nello zip manca {}.'.format(FONT_IN))
    _controlla_hash(font_dati, FONT_SHA256, FONT_IN)

    # Classe -> codepoint dal JSON, con la stessa funzione di --controlla.
    codepoint, mancanti = _risolvi(classi, _nomi_completi(zf))
    if mancanti:
        raise ErroreScript(
            'le classi {} non esistono nel set completo di Bootstrap Icons {}.'.format(
                ', '.join(mancanti), VERSIONE))

    # Il cmap si interroga PER CODEPOINT, mai per nome (il nome del glifo non e'
    # il nome dell'icona: bi-sun -> 0xf5a2 -> glifo 'brightness-high'). Il cmap
    # ha 2.078 mappature e 2.077 glifi: qui conta la mappatura.
    font = TTFont(io.BytesIO(font_dati))
    cmap = font.getBestCmap()
    assenti = [c for c, cp in sorted(codepoint.items()) if cp not in cmap]
    if assenti:
        raise ErroreScript(
            'i codepoint di {} non esistono nel font {}: non genero nulla.'.format(
                ', '.join(assenti), FONT_IN))

    # Il sottoinsieme: solo i codepoint usati. Il woff2 si scrive in memoria,
    # e nulla tocca il disco finche' tutte le verifiche non sono passate.
    opzioni = subset.Options()
    sottoinsieme = subset.Subsetter(options=opzioni)
    sottoinsieme.populate(unicodes=sorted(codepoint.values()))
    sottoinsieme.subset(font)
    font.flavor = 'woff2'
    buf = io.BytesIO()
    font.save(buf)
    woff2 = buf.getvalue()
    if not PESO_MIN < len(woff2) < PESO_MAX:
        raise ErroreScript(
            'ps-icons.woff2 peserebbe {} byte, fuori da {}..{}: output anormale, '
            'non scrivo nulla.'.format(len(woff2), PESO_MIN, PESO_MAX))

    # Il CSS: intestazione e regola base restano com'erano; si cambia solo il
    # src (solo woff2: il fallback woff e' tolto, MB-009 punto 1) e si
    # riscrivono le regole, una per classe usata.
    if not os.path.exists(CSS_OUT):
        raise ErroreScript('manca {}: il CSS base va preservato.'.format(CSS_OUT))
    css = _leggi(CSS_OUT)
    if '@font-face{' not in css:
        raise ErroreScript('{} non ha il blocco @font-face atteso.'.format(CSS_OUT))
    taglio = RE_REGOLA_CSS.search(css)
    fine_base = taglio.start() if taglio else len(css)
    base, n_src = RE_SRC.subn(SRC_WOFF2, css[:fine_base])
    if n_src != 1:
        raise ErroreScript('attesa una sola dichiarazione src: in {}, trovate {}.'.format(
            CSS_OUT, n_src))
    regole = ''.join(
        '.{}::before{{content:"\\{:04x}"}}'.format(c, cp)
        for c, cp in sorted(codepoint.items(), key=lambda x: x[1]))
    nuovo_css = base + regole

    # Un output ignorato da git non arriva in produzione: il deploy e' un
    # git pull. Lo si controlla PRIMA di scrivere (come build-css.sh, dopo).
    for percorso in (WOFF2_OUT, CSS_OUT):
        if _ignorato_da_git(percorso):
            raise ErroreScript(
                '{} risulta IGNORATO da git: il deploy e\' un git pull, in '
                'produzione mancherebbe. Non scrivo nulla.'.format(percorso))

    _scrivi(WOFF2_OUT, woff2)
    _scrivi(CSS_OUT, nuovo_css.encode('utf-8'))
    print('Scritto {} ({} byte)'.format(os.path.relpath(WOFF2_OUT, ROOT), len(woff2)))
    print('Scritto {} ({} regole)'.format(os.path.relpath(CSS_OUT, ROOT), len(codepoint)))
    return 0


def _scrivi(percorso, dati):
    """Scrive via .tmp e sposta: un'interruzione non lascia un file a meta'."""
    tmp = percorso + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(dati)
    os.replace(tmp, percorso)


def main(argv):
    try:
        if not argv:
            return _genera()
        if argv == ['--censisci']:
            for c in sorted(censimento()):
                print(c)
            return 0
        if argv[0] == '--controlla' and len(argv) > 1:
            return _controlla(argv[1:])
        print('Uso: build-icons.py [--censisci | --controlla CLASSE...]',
              file=sys.stderr)
        return 2
    except ErroreScript as e:
        print('ERRORE: {}'.format(e), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
