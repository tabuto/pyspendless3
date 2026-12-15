#!/usr/bin/env python3
"""Il metro delle icone: subset rigenerabile e guardia sulle bi-* (issue #20).

Non e' pytest (il progetto non lo usa): e' uno script di controllo con Checker
e sys.exit(0/1). Qui non si tocca nessun database e non si importa l'app: il
problema e' tutto fra i file sorgente, il CSS e il font.

    cd pyspendless
    .venv/bin/python test/test_gh20.py            tutte le sezioni (CI della PR)
    .venv/bin/python test/test_gh20.py scan       il solo "Fatto quando" di F1
    .venv/bin/python test/test_gh20.py refuse css files

Le sezioni esistono perche' questo metro misura cose che diventano verdi in
momenti diversi (spec.md, "Come si verifica"):

- `scan`   il censimento dello script coincide col censimento di questo test.
           Niente rete, niente fonttools/brotli: e' l'unico gate di F1, e una
           verifica che dipende dalla rete brucerebbe i tre tentativi
           dell'escalation accusando l'agente di un guasto d'infrastruttura
           (la lezione gia' scritta in .github/workflows/agent.yml:285-292).
- `refuse` lo script rifiuta una classe che a monte non esiste. Serve l'elenco
           completo dei nomi, quindi scarica lo zip: NON e' gate di F1, ma sta
           nella corsa completa, che e' quella che la CI della PR esegue.
- `css`    ogni classe usata e' definita in ps-icons.css, e il src: non cita
           piu' il .woff. Resta ROSSA fino a U1: deve esserlo.
- `files`  ps-icons.woff non esiste piu' e il woff2 c'e'. Rossa fino a U2.

Tre scelte di questo file, e il perche':

- Il censimento e' **duplicato** di proposito, non importato dallo script:
  importare lo script significherebbe dipendere da fonttools (spec.md D2), e
  soprattutto un metro che chiede allo script "quanto fa" usando la funzione
  dello script non misura piu' niente. Qui le due definizioni si confrontano.
- Il numero 60 e' **fissato a mano**: e' una misura di oggi, non una legge. Chi
  aggiunge un'icona legittima aggiorna questa riga e rigenera il subset; la
  guardia che vale per sempre e' `css` ("usate e' sottoinsieme di definite"),
  che non ha numeri dentro.
- `scan` pretende che il censimento NON scarichi niente: lo verifica guardando
  se `git status` resta pulito dopo averlo eseguito, non fidandosi del codice.
"""

import io
import os
import re
import subprocess
import sys

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PKG)

SCRIPT = os.path.join(ROOT, 'tools', 'build-icons.py')
CSS = os.path.join(PKG, 'static', 'css', 'ps-icons.css')
WOFF = os.path.join(PKG, 'static', 'fonts', 'ps-icons.woff')
WOFF2 = os.path.join(PKG, 'static', 'fonts', 'ps-icons.woff2')
PYTHON = os.path.join(PKG, '.venv', 'bin', 'python')

# L'icona della issue: la voce "Labels" di ps-nav.html:127. Il codepoint viene
# da due fonti indipendenti - la storia git (commit 726cd6f, il CSS completo di
# Bootstrap Icons 1.13.1) e bootstrap-icons.json dello zip upstream.
CLASSE_ISSUE = 'bi-hash'
CODEPOINT_ISSUE = 'f40a'

# Misura del 2026-12-13. Vedi la docstring: si aggiorna di proposito.
CLASSI_ATTESE = 60

# Una classe che a monte non esiste di sicuro: serve a `refuse`, e non viene
# mai scritta in un file versionato.
CLASSE_FINTA = 'bi-questa-icona-non-esiste-gh20'

# Dove si cercano le classi. Mirror di fase-1.md punto 4; il .venv resta fuori
# perche' i pacchetti installati contengono 'bi-' in mezzo a parole inglesi
# (matplotlib, numpy, sqlalchemy, PIL): un censimento ricorsivo sui .py lo
# pescherebbe e il conto non tornerebbe mai.
ALBERI = [
    os.path.join(PKG, 'templates'),
    os.path.join(PKG, 'static', 'js'),
]
RE_CLASSE = re.compile(r'bi-[a-z0-9-]+')
RE_REGOLA = re.compile(r'\.(bi-[a-z0-9-]+)::before')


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
    for nome in sorted(os.listdir(PKG)):
        if nome.endswith('.py'):
            for token in RE_CLASSE.findall(_leggi(os.path.join(PKG, nome))):
                trovate.add(token.rstrip('-'))
    return set(c for c in trovate if len(c) > len('bi-'))


def definite():
    """Le classi con una regola .bi-xxx::before in ps-icons.css."""
    if not os.path.exists(CSS):
        return set()
    return set(RE_REGOLA.findall(_leggi(CSS)))


def _esegui(argomenti, timeout=180):
    """Lo script con gli argomenti dati: (returncode, stdout, stderr)."""
    eseguibile = PYTHON if os.path.exists(PYTHON) else sys.executable
    try:
        p = subprocess.Popen([eseguibile, SCRIPT] + argomenti,
                             cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        p.kill()
        return None, '', 'timeout dopo {}s'.format(timeout)


def _git_sporco():
    """I path che git vede cambiati o non tracciati, come lista."""
    p = subprocess.Popen(['git', 'status', '--porcelain'], cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, _ = p.communicate()
    return [r for r in out.decode('utf-8', 'replace').split('\n') if r.strip()]


# --------------------------------------------------------------------------
# scan: il censimento dello script coincide col nostro. Nessuna rete.
# --------------------------------------------------------------------------
def sezione_scan(checker):
    checker.section('scan -- il censimento dello script (gate di F1)')

    nostre = censimento()
    checker.check('il censimento del metro trova {} classi '
                  '(se hai aggiunto un\'icona, aggiorna CLASSI_ATTESE e '
                  'rigenera il subset)'.format(CLASSI_ATTESE),
                  len(nostre) == CLASSI_ATTESE,
                  '{} classi: {}'.format(len(nostre), sorted(nostre)))
    checker.check('{} e\' fra le classi censite (e\' l\'icona della issue: un '
                  'censimento che la perde renderebbe la guardia inutile)'.format(
                      CLASSE_ISSUE),
                  CLASSE_ISSUE in nostre)

    checker.check('tools/build-icons.py esiste', os.path.exists(SCRIPT), SCRIPT)
    if not os.path.exists(SCRIPT):
        return

    # Gli import pesanti devono stare dentro le funzioni (spec.md D2): il job
    # costruisce il venv dal solo requirements.txt, quindi un import in testa
    # farebbe fallire --censisci prima di eseguire una riga.
    sorgente = _leggi(SCRIPT)
    in_testa = [r for r in sorgente.split('\n')
                if re.match(r'^(import|from)\s+(fontTools|fonttools|brotli)\b', r)]
    checker.check('fontTools e brotli non sono importati in testa al file, ma '
                  'dentro le funzioni di generazione (agent.yml:283: il venv '
                  'del job ha solo requirements.txt)',
                  not in_testa, in_testa)

    sporco_prima = _git_sporco()
    codice, out, err = _esegui(['--censisci'])
    checker.check('--censisci esce con 0',
                  codice == 0, 'exit={} stderr={}'.format(codice, err.strip()[:200]))

    sue = set(r.strip() for r in out.split('\n') if r.strip())
    checker.check('--censisci stampa una classe per riga, niente altro',
                  bool(sue) and all(RE_CLASSE.match(c) and ' ' not in c for c in sue),
                  sorted(sue)[:5] if sue else 'nessuna riga')
    checker.check('il censimento dello script e\' ESATTAMENTE quello del metro '
                  '(e\' il confronto che conta: due definizioni indipendenti '
                  'che devono coincidere)',
                  sue == nostre,
                  'solo nello script: {} | solo nel metro: {}'.format(
                      sorted(sue - nostre), sorted(nostre - sue)))

    # I due mutanti che sopravvivono a tutto il resto, presi con un colpo solo:
    # --censisci che stampa un elenco scritto a mano uguale per caso a quello
    # di oggi, e --censisci che cerca solo dentro class="...". La classe finta
    # si pianta SOLO dentro una classList.add, mai in un attributo class: oggi
    # i due censimenti danno lo stesso insieme (bi-chevron-* compare in
    # entrambe le forme), quindi senza questo innesto la differenza non si
    # vedrebbe - e fase-1.md chiede "ovunque, non solo in class=".
    finto = os.path.join(PKG, 'templates', '_metro_gh20_tmp.html')
    try:
        io.open(finto, 'w', encoding='utf-8').write(
            u'<script>document.body.classList.add({!r});</script>\n'.format(
                str(CLASSE_FINTA)))
        codice2, out2, _ = _esegui(['--censisci'])
        sue2 = set(r.strip() for r in out2.split('\n') if r.strip())
        checker.check('--censisci legge davvero i file e cerca OVUNQUE: una '
                      'classe che compare solo dentro una classList.add, mai '
                      'in un attributo class, finisce nell\'output',
                      codice2 == 0 and CLASSE_FINTA in sue2,
                      'exit={} la classe nuova {}'.format(
                          codice2, 'c\'e\'' if CLASSE_FINTA in sue2 else 'NON c\'e\''))
    finally:
        if os.path.exists(finto):
            os.remove(finto)
    checker.check('il file temporaneo del controllo precedente e\' stato tolto',
                  not os.path.exists(finto), finto)

    checker.check('--censisci non scarica e non scrive niente: git resta come '
                  'prima (se lo zip finisse fuori da .gitignore, comparirebbe)',
                  _git_sporco() == sporco_prima,
                  'nuovi: {}'.format([r for r in _git_sporco()
                                      if r not in sporco_prima]))


# --------------------------------------------------------------------------
# refuse: lo script rifiuta una classe inesistente a monte. Scarica lo zip.
# --------------------------------------------------------------------------
def sezione_refuse(checker):
    checker.section('refuse -- lo script rifiuta una classe che non esiste')

    checker.check('tools/build-icons.py esiste', os.path.exists(SCRIPT), SCRIPT)
    if not os.path.exists(SCRIPT):
        return

    codice, out, err = _esegui(['--controlla', CLASSE_ISSUE])
    checker.check('--controlla {} esce con 0: la classe esiste nel set '
                  'completo a monte (U+{} in Bootstrap Icons 1.13.1)'.format(
                      CLASSE_ISSUE, CODEPOINT_ISSUE.upper()),
                  codice == 0,
                  'exit={} stderr={}'.format(codice, err.strip()[:300]))

    codice, out, err = _esegui(['--controlla', CLASSE_FINTA])
    # Non basta "esce diverso da 0": un traceback esce 1 come un rifiuto, e
    # uno script che va in crash su tutto passerebbe questa sezione dicendo di
    # saper rifiutare. Si pretende un rifiuto *governato* - exit 1 e nessun
    # traceback - cioe' un errore che lo script ha deciso, non subito.
    checker.check('--controlla di una classe inesistente esce 1 SENZA '
                  'traceback: il rifiuto e\' governato, non un crash '
                  '(e\' il motivo per cui lo script esiste)',
                  codice == 1 and 'Traceback' not in err,
                  'exit={} stderr={}'.format(codice, err.strip()[:200]))
    checker.check('il messaggio di rifiuto nomina la classe rifiutata',
                  CLASSE_FINTA in (out + err),
                  (out + err).strip()[:200])

    codice, out, err = _esegui(['--controlla', CLASSE_ISSUE, CLASSE_FINTA])
    checker.check('una sola classe inesistente basta a far fallire il '
                  'controllo di un elenco buono, sempre senza traceback',
                  codice == 1 and 'Traceback' not in err,
                  'exit={} stderr={}'.format(codice, err.strip()[:200]))

    checker.check('lo zip scaricato non compare in git: sta in un percorso '
                  'ignorato (spec.md D1, come tools/tailwindcss)',
                  not [r for r in _git_sporco()
                       if 'tools/' in r and ('.zip' in r or '.tmp' in r)],
                  _git_sporco())


# --------------------------------------------------------------------------
# css: la guardia vera e propria. Rossa finche' U1 non rigenera.
# --------------------------------------------------------------------------
def sezione_css(checker):
    checker.section('css -- ogni classe usata e\' definita in ps-icons.css')

    checker.check('ps-icons.css esiste', os.path.exists(CSS), CSS)
    if not os.path.exists(CSS):
        return

    usate = censimento()
    presenti = definite()
    mancanti = sorted(usate - presenti)
    checker.check('ogni bi-* usata ha la sua regola ::before nel CSS '
                  '(e\' la guardia che vale per sempre: senza regola il '
                  'glifo non si disegna, e non c\'e\' nessun 404)',
                  not mancanti, 'mancano: {}'.format(mancanti))
    checker.check('{} e\' definita e punta a \\{} (l\'icona della voce '
                  'Labels)'.format(CLASSE_ISSUE, CODEPOINT_ISSUE),
                  re.search(r'\.' + CLASSE_ISSUE + r'::before\{content:"\\'
                            + CODEPOINT_ISSUE + r'"\}', _leggi(CSS)) is not None,
                  'regola assente o con un altro codepoint')

    testo = _leggi(CSS)
    checker.check('il src: non cita piu' ' ps-icons.woff: il fallback e\' stato '
                  'tolto (MB-009 punto 1) e il file non esiste piu\'',
                  'ps-icons.woff"' not in testo and "ps-icons.woff'" not in testo,
                  'il CSS cita ancora il .woff')
    checker.check('il src: cita il woff2',
                  'ps-icons.woff2' in testo)


# --------------------------------------------------------------------------
# files: cosa deve esistere su disco. Rossa finche' U2 non cancella.
# --------------------------------------------------------------------------
def sezione_files(checker):
    checker.section('files -- il font completo non sta piu\' nel repo')

    checker.check('ps-icons.woff non esiste piu\' (180.288 byte di set '
                  'completo che nessun browser scarica: tutti supportano '
                  'woff2)', not os.path.exists(WOFF), WOFF)
    checker.check('ps-icons.woff2 esiste', os.path.exists(WOFF2), WOFF2)
    if os.path.exists(WOFF2):
        peso = os.path.getsize(WOFF2)
        # Il subset di 59 glifi pesa 5.220 byte; il font completo in woff2 ne
        # pesa 134.044. La forchetta distingue un subset da "ho committato il
        # font intero" e da "l'output e' uscito vuoto".
        checker.check('ps-icons.woff2 ha il peso di un subset, non del font '
                      'completo (1 KB < peso < 60 KB)',
                      1024 < peso < 60000, '{} byte'.format(peso))


SEZIONI = [
    ('scan', sezione_scan),
    ('refuse', sezione_refuse),
    ('css', sezione_css),
    ('files', sezione_files),
]


def main(argomenti):
    nomi = [n for n, _ in SEZIONI]
    scelte = argomenti or nomi
    sconosciute = [s for s in scelte if s not in nomi]
    if sconosciute:
        print('Sezioni sconosciute: {}. Disponibili: {}'.format(
            ', '.join(sconosciute), ', '.join(nomi)), file=sys.stderr)
        return 2

    checker = Checker()
    for nome, funzione in SEZIONI:
        if nome in scelte:
            funzione(checker)
    return checker.riepilogo()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
