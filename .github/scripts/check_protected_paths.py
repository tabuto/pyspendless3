#!/usr/bin/env python3
"""Blocca le PR dei branch agent/* che toccano path protetti (task29-0, fase 5).

CODEOWNERS chiede la review, ma non blocca: questo script e' il presidio che
fa fallire il check. Riceve la lista dei file modificati dalla PR su stdin
(una riga per path, da `git diff --name-only --no-renames`) e stampa le
violazioni. Exit 0 se non ce ne sono, 1 altrimenti.

La logica e' in `protected_violations`, pura: la sezione `ci` del test la
verifica senza rete e senza un repo finto.
"""

import posixpath
import re
import sys

# L'eccezione va valutata PRIMA dei prefissi: docs/agentic/ e' protetto per
# prefisso, ma runs.md e' l'unico file che la Fase 6 scrive (una riga per fase
# eseguita). Dichiararla qui per nome, e non lasciarla come effetto di un
# prefisso scritto male, rende la scelta leggibile e verificabile.
ECCEZIONI = ('docs/agentic/runs.md',)

PROTETTI_PREFISSO = ('.github/workflows/', 'docs/agentic/')
PROTETTI_ESATTI = ('CLAUDE.md',)
PROTETTI_REGEX = (
    # Il test del task in corso e' il metro di misura: chi e' misurato non lo
    # tiene. Vale per QUALUNQUE file sotto test/, non solo per la suite del task
    # aperto: lo script non sa quale task e' in corso, e un agente non ha motivo
    # di toccare un test, nemmeno per cancellarlo. Le due cifre separate sono
    # volute (test_task1_3.py conta quanto test_task29_0.py).
    #
    # Queste tre righe devono dire la STESSA cosa di PROTETTI in run_phases.py:
    # quello e' il perimetro di una fase, questo e' il blocco in CI. Finche' il
    # modulo deve restare autonomo - la CI lo legge dal branch di base con
    # git show, quindi non puo' importare nulla - l'unico modo di tenerli
    # allineati e' il metro, che li confronta su una tabella di percorsi.
    re.compile(r'^pyspendless/test/test_task\d+_\d+\.py$'),
    # Il contratto approvato al gate: cambiarlo a meta' significa cambiare
    # cio' che si doveva ottenere.
    re.compile(r'^backlog/task\d+-\d+-[^/]+/task\d+-spec\.md$'),
    # Gli stessi due, per il lavoro che nasce da una issue: il metro
    # test_gh<n>.py e lo spec di issue/gh-<n>/. La cartella delle fasi NON e'
    # protetta: una fase che chiarisce il proprio mandato e' lecita, cambiare
    # il metro o il contratto no.
    re.compile(r'^pyspendless/test/test_gh\d+\.py$'),
    re.compile(r'^issue/gh-\d+/spec\.md$'),
)


def _normalizza(path):
    """Porta il path nella forma di git: slash, niente './' e niente '..'.

    Senza questo, `./CLAUDE.md` o `docs/agentic/../agentic/workflow.md`
    passerebbero il controllo sui prefissi.
    """
    return posixpath.normpath(path.strip().replace('\\', '/'))


def protected_violations(changed):
    """I path protetti fra quelli modificati. Lista vuota = nessuna violazione."""
    violazioni = []
    for raw in changed:
        if not raw.strip():
            continue
        p = _normalizza(raw)
        if p in ECCEZIONI:
            continue
        if (p in PROTETTI_ESATTI
                or p.startswith(PROTETTI_PREFISSO)
                or any(r.match(p) for r in PROTETTI_REGEX)):
            violazioni.append(p)
    return violazioni


def main():
    righe = sys.stdin.read().splitlines()
    violazioni = protected_violations(righe)
    if violazioni:
        print('La PR tocca path protetti, che un agente non puo\' modificare:',
              file=sys.stderr)
        for p in violazioni:
            print('  - {}'.format(p), file=sys.stderr)
        return 1
    print('Nessun path protetto toccato.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
