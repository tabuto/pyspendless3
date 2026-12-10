# Registro dei run

Una riga per **esecuzione di fase** — non per run e non per issue, altrimenti
l'escalation si perde nella media. Le righe le appende la pipeline
(`.github/scripts/metrics.py`); qui sotto c'è solo l'intestazione.

Nel record non entra testo della issue, del piano o dell'output dell'agente:
sono metriche. `modello` è quello usato **davvero**, che dopo un'escalation non
è quello del profilo.

| issue | fase | profilo | modello | turni | tentativi | escalation | durata (s) | esito | run |
|---|---|---|---|---|---|---|---|---|---|
