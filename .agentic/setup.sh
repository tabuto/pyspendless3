#!/usr/bin/env bash
# Ambiente di progetto per il job `fasi` della pipeline agentica.
#
# E' il comando che il config dichiara in `setup` (issue #15). Prima erano tre
# step dentro .github/workflows/agent.yml, e sapere come si prepara QUESTO
# progetto era compito del workflow: ora il workflow invoca un comando e basta.
#
# Due cose che hanno un prezzo se si sbagliano, e per cui l'ordine qui conta:
#
# 1. Il venv del progetto serve davvero. "Fatto quando" e le regressioni girano
#    con `.venv/bin/python` (3.10, come il venv locale e il virtualenv del
#    server: CLAUDE.md, "Ambiente"), non con l'interprete di setup-python.
# 2. Il seme va DOPO il venv e PRIMA delle fasi. run_phases.py, dopo ogni fase,
#    rigira le regressioni, e test_task19_0.py LEGGE il database invece di
#    crearselo: senza schema e' OperationalError, con lo schema e senza dati e'
#    uno SkipTest. In entrambi i casi la verifica della fase fallisce per
#    assenza di dati, l'escalation brucia i tre tentativi e la issue finisce in
#    agent:blocked accusando l'agente di un difetto dell'infrastruttura.
#
# Il database e' usa-e-getta e lo dichiara questo script, non il workflow: e'
# il progetto a sapere che legge DATABASE_URL. Mai .env, mai data/. Quando gira
# dentro GitHub Actions lo riporta in GITHUB_ENV, perche' i passi successivi
# (le fasi, le regressioni) devono vederlo; fuori da Actions vale solo qui.

set -euo pipefail

cd "$(dirname "$0")/.."

: "${RUNNER_TEMP:=${TMPDIR:-/tmp}}"
export DATABASE_URL="${DATABASE_URL:-sqlite:///$RUNNER_TEMP/agent-ci.db}"
if [ -n "${GITHUB_ENV:-}" ]; then
  echo "DATABASE_URL=$DATABASE_URL" >> "$GITHUB_ENV"
fi

python3 -m venv pyspendless/.venv
pyspendless/.venv/bin/pip install -q -r pyspendless/requirements.txt
pyspendless/.venv/bin/python .agentic/seed_ci_db.py
