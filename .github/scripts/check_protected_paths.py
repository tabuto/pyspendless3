#!/usr/bin/env python3
"""Blocca le PR dei branch agent/* che toccano path protetti (task29-0, fase 5).

CODEOWNERS chiede la review, ma non blocca: questo script e' il presidio che
fa fallire il check. Riceve la lista dei file modificati dalla PR su stdin
(una riga per path, da `git diff --name-only --no-renames`) e stampa le
violazioni. Exit 0 se non ce ne sono, 1 altrimenti.

Il giudizio e' **per commit, non sul diff appiattito** della PR. Ogni commit
di fase porta la fase nel soggetto (`[#<issue>][F<k>]`, lo scrive
`run_phases.commit_message`), e questo basta a distinguere chi esegue da chi
no:

- **commit di fase** -> nessun path protetto, mai. E' l'esecutore: se potesse
  toccare il metro, avrebbe il modo piu' diretto di dichiararsi riuscito.
- **commit del gate** (soggetto che comincia con `[gate]`) -> puo' **aggiungere
  e modificare** il metro e il contratto, e nient'altro di protetto. E' il
  commit dell'utente che tiene il metro, e lo dichiara nel soggetto.
- **ogni altro commit** -> l'aggiunta dei due file che la pipeline deve creare
  da se' e' lecita (il contratto che scrive il `tasker`, il metro che l'utente
  scrive al gate); la modifica e la cancellazione no, e di nessun altro path
  protetto si puo' nemmeno creare.

Il gradino di mezzo e' nato dalla issue #20: la regola a due livelli vietava la
`M` sul metro a chiunque, quindi anche a chi il metro lo tiene. La correzione
che avrebbe fatto vedere in CI il difetto di quella issue non era committabile
sul branch (issue #23, difetto 4). Il `tasker` non puo' spacciarsi per il gate
perche' il soggetto dei suoi commit lo scrive il prompt e non contiene `[gate]`,
e perche' il metro lui non lo scrive affatto: glielo vieta il suo mandato e, se
lo scrivesse, lo vedrebbe la review del gate - che e' il passo in cui l'utente
legge quel commit prima di dare `/approve`.

Senza questa distinzione il presidio bocciava la pipeline per i file che la
pipeline deve creare: `issue/gh-10/spec.md` risultava violazione sulla PR
della prima issue pilota.

La logica e' pura - `protected_violations`, `judge_commit`, `parse_stream`,
`stream_violations` - e la sezione `ci` del test la verifica senza rete e
senza un repo finto.

**Da dove vengono i path protetti** (issue #15): da `.agentic/config.json`, non
piu' da quattro liste scritte qui. Questo modulo deve restare autonomo - la CI
lo estrae dal branch di base con `git show` e lo esegue da RUNNER_TEMP, fuori
dall'albero del repo - quindi la CI gli mette accanto anche `agentic_config.py`
e il config, e gli passa il percorso in `AGENTIC_CONFIG`. Prima dell'autonomia
veniva la duplicazione: la stessa lista ricopiata a mano qui e in
run_phases.py, con un commento che chiedeva di tenerle allineate.
"""

import importlib.util
import os
import posixpath
import re
import sys

_SPEC_CFG = importlib.util.spec_from_file_location(
    'agentic_config', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'agentic_config.py'))
agentic_config = importlib.util.module_from_spec(_SPEC_CFG)
_SPEC_CFG.loader.exec_module(agentic_config)

CFG = agentic_config.carica()

# L'eccezione va valutata PRIMA delle regex: docs/agentic/ e' protetto per
# prefisso, ma runs.md e' l'unico file che la Fase 6 scrive (una riga per fase
# eseguita). Dichiararla per nome nel config, e non lasciarla come effetto di un
# prefisso scritto male, rende la scelta leggibile e verificabile.
ECCEZIONI = tuple(CFG['protected']['exceptions'])

# `always` + `ci_extra`: il perimetro di una fase non puo' MAI toccare il metro,
# il contratto approvato, CLAUDE.md e il config; la PR dell'agente, in piu', non
# porta i workflow ne' la documentazione della pipeline, nemmeno se un file di
# fase glieli concedesse. La differenza fra le due viste e' voluta, e la
# tabella di test_task29_0.py (sezione `ci`) e di test_gh15.py la fissa.
#
# La cartella dei test e' protetta per intero, non per forma del nome: il metro
# sono anche i dati su cui gira. fixtures/labels_cases.json porta i 116 casi di
# una suite e il totale atteso viene dalla fixture stessa: svuotandola la suite
# dice "OK (0/0 casi)" nove volte e resta verde.
#
# La cartella delle fasi NON e' protetta: una fase che chiarisce il proprio
# mandato e' lecita, cambiare il metro o il contratto no.
PROTETTI_REGEX = tuple(re.compile(r) for r in agentic_config.protetti(CFG, ci=True))

# Il soggetto che scrive run_phases.commit_message: '[#<issue>][F<k>] <titolo>'.
# La forma e' ricopiata qui perche' il modulo non puo' importare run_phases, e
# il metro confronta le due: se il prefisso cambia da una parte sola, quel
# controllo diventa rosso invece di spegnere il presidio in silenzio.
RE_COMMIT_FASE = re.compile(r'^\[#\d+\]\[F\d+\]')

# Il soggetto con cui l'utente dichiara il commit del gate. Lo scrive a mano, ed
# e' il punto: la deroga sul metro si chiede, non si eredita da chi sei.
RE_COMMIT_GATE = re.compile(r'^\[gate\]', re.I)

# I due soli file che la pipeline deve CREARE da se': il contratto, che il
# tasker scrive dal piano approvato, e il metro, che l'utente scrive al gate
# prima di /approve. In un commit che non e' di una fase, aggiungerli e'
# lecito; modificarli o cancellarli no. Per ogni altro path protetto non c'e'
# eccezione: nemmeno crearlo (un workflow nuovo e' un workflow).
CREABILI = tuple(re.compile(r) for r in agentic_config.creabili(CFG))


def _normalizza(path):
    """Porta il path nella forma di git: slash, niente './' e niente '..'.

    Senza questo, `./CLAUDE.md` o `docs/agentic/../agentic/workflow.md`
    passerebbero il controllo sui prefissi.
    """
    return posixpath.normpath(path.strip().replace('\\', '/'))


def _stato_e_path(voce):
    """Da 'A\tpath' a ('A', 'path').

    Una voce senza stato si giudica come modifica: un input che non si capisce
    non deve diventare un permesso.
    """
    if '\t' in voce:
        stato, _, resto = voce.partition('\t')
        stato = (stato.strip().upper() or 'M')[:1]
        return stato, resto
    return 'M', voce


def _protetto(p):
    if p in ECCEZIONI:
        return False
    return any(r.match(p) for r in PROTETTI_REGEX)


def protected_violations(changed, fase=True, gate=False):
    """I path protetti fra quelli toccati. Lista vuota = nessuna violazione.

    `changed` sono righe 'STATUS\tpath' (git diff/log --name-status) oppure
    semplici path. `fase=True` e' il criterio dell'esecutore - nessun path
    protetto, mai - ed e' il default: chi chiama senza dire niente ottiene il
    giudizio piu' severo. `gate=True` e' il commit dell'utente che tiene il
    metro: sui CREABILI ammette anche la modifica, mai la cancellazione.
    """
    violazioni = []
    for raw in changed:
        if not raw.strip():
            continue
        stato, grezzo = _stato_e_path(raw)
        p = _normalizza(grezzo)
        if not _protetto(p):
            continue
        if not fase and any(r.match(p) for r in CREABILI):
            if stato == 'A' or (gate and stato == 'M'):
                continue
        violazioni.append(p)
    return violazioni


def is_phase_commit(soggetto):
    """Vero se il soggetto e' quello di un commit scritto da una fase."""
    return RE_COMMIT_FASE.match((soggetto or '').strip()) is not None


def is_gate_commit(soggetto):
    """Vero se il soggetto dichiara il commit del gate ('[gate] ...').

    Un commit di fase che cominciasse con [gate] resta un commit di fase: il
    prefisso della fase lo scrive lo script, non l'agente, ma se l'agente
    riuscisse a infilarlo nel titolo non deve comprarsi la deroga.
    """
    if is_phase_commit(soggetto):
        return False
    return RE_COMMIT_GATE.match((soggetto or '').strip()) is not None


def judge_commit(soggetto, changed):
    """Le violazioni di UN commit, col criterio che gli spetta."""
    if is_gate_commit(soggetto):
        return protected_violations(changed, fase=False, gate=True)
    return protected_violations(changed, fase=is_phase_commit(soggetto))


def parse_stream(righe):
    """[(sha, soggetto, [voci name-status])] dal flusso di
    `git log --format='commit %H %s' --name-status`."""
    commit = []
    for riga in righe:
        riga = riga.rstrip('\n')
        if riga.startswith('commit '):
            sha, _, soggetto = riga[len('commit '):].strip().partition(' ')
            commit.append((sha, soggetto, []))
            continue
        if not riga.strip() or not commit:
            continue
        commit[-1][2].append(riga)
    return commit


def stream_violations(righe):
    """[(sha, soggetto, [path])] per i soli commit che violano qualcosa."""
    esiti = []
    for sha, soggetto, voci in parse_stream(righe):
        violazioni = judge_commit(soggetto, voci)
        if violazioni:
            esiti.append((sha, soggetto, violazioni))
    return esiti


def main():
    righe = sys.stdin.read().splitlines()

    if any(r.startswith('commit ') for r in righe):
        esiti = stream_violations(righe)
        if not esiti:
            print('Nessun path protetto toccato.')
            return 0
        print('Path protetti toccati:', file=sys.stderr)
        for sha, soggetto, violazioni in esiti:
            ruolo = ('commit di fase: l\'esecutore non tocca il metro'
                     if is_phase_commit(soggetto)
                     else 'fuori fase: creare si\', modificare no')
            print('  {} ({})\n    {}'.format(sha[:8], ruolo, soggetto),
                  file=sys.stderr)
            for p in violazioni:
                print('    - {}'.format(p), file=sys.stderr)
        return 1

    # Formato vecchio: solo nomi di file, nessuna nozione di commit. Si giudica
    # col criterio piu' severo, perche' non si sa chi ha toccato cosa.
    violazioni = protected_violations(righe, fase=True)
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
