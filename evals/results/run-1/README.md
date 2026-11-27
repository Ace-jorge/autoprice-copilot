# Corrida 1 (archivada)

Primera corrida de la fase 4 (2026-11-26 UTC), hecha con el código del commit `54d99af` y el prompt `c261f27c47a9`. La variante `nvidia_nim-thinking` quedó en 52 de 60 turnos.

Encontró dos bugs de código: el agente no ejecutaba herramientas cuyo nombre llegaba con espacios (`" estimate_price"`, de Gemini), y `search_similar_listings` no encontraba "Huracán" con acento. Se arreglaron y la evaluación se repitió en las mismas condiciones (corrida 2, en `evals/results/`). `run_evals.py --report` ya no lee esta carpeta. Resumen en `docs/EVALS.md`, sección "Corrida 1".
