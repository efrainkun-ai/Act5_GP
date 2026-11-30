# Operación de AI SupportAssist en Fase III

El servicio de triaje financiero deriva tickets de prueba a soporte financiero humano o soporte general. Usa el paquete versionado `act6-nb-financial-v1` con umbral 0.24. La inferencia aprovecha la matriz TF-IDF ya calculada y conserva el resultado de MultinomialNB. Los casos fuera del alcance evaluado, incluidos tickets que declaran español, requieren atención humana. La API no ejecuta transacciones.

## Flujo de promoción

La rama `fase3-ai-supportassist` conserva el estado deseado, la revisión del modelo y el workflow. GitHub Actions corre las regresiones, la comparación de inferencia, el despliegue Docker en el runner y las sondas del servicio, además de los dos incidentes aislados. El job de Render requiere que el flujo de validación concluya correctamente. Comprueba que el SHA aprobado siga siendo el de la rama, solicita ese SHA a Render, espera el estado live y comprueba revisión, versión y huella publicadas por `/ready`. La evidencia se vincula al ID de ejecución y, en Render, al ID de despliegue.

El manifiesto candidato se encuentra en `deploy/render-fase3.yaml`. Para habilitar la promoción en nube, provisiona o conecta un servicio **de Fase III** con esa configuración y desactiva el despliegue directo por cambios del repositorio. El Blueprint existente en la raíz corresponde a la Fase II. En GitHub, crea el entorno `fase3-render` restringido a esta rama, guarda el secreto `RENDER_API_KEY` y las variables `RENDER_SERVICE_ID` y `RENDER_SERVICE_URL`, y habilita `RENDER_FASE3_ENABLED=true` como variable de repositorio. Configura la revisión del entorno según el control de cambios del equipo. Las ejecuciones sin esa variable prueban el despliegue aislado y omiten el job de nube.

## Reproducción

Ejecuta desde `Fase2` con Python 3.12 y Docker Compose. Usa una ruta de evidencia nueva en cada corrida.

```sh
python -m pip install -r requirements-ops.txt
export APP_REVISION="$(git rev-parse HEAD)"
python -m pytest -q tests observabilidad/test_monitor.py
docker compose up -d --build --wait
python -m scripts.release local --url http://127.0.0.1:8000 --revision "$APP_REVISION" --output fase3-evidence/pipeline-local.json
docker compose down
python -m observabilidad.execute --interval 1 --output fase3-evidence/simulacion
python -m scripts.compare_inference --output fase3-evidence/inferencia.json
```

`scripts.compare_inference --csv RUTA` acepta el CSV fijado en `scripts/rebuild_model.py` y verifica la huella antes de comparar el conjunto histórico. `python -m observabilidad.dashboard --evidence fase3-evidence/simulacion` muestra la corrida en loopback. El archivo resumen conserva el run ID de MLflow. Los JSON y JSONL se pueden consultar sin iniciar MLflow. Una corrida nueva reconstruye rutas locales válidas.

## Operación y auditoría

```sh
python -m observabilidad.watch --url "$SERVICE_URL" --latency-ms "$LATENCY_LIMIT" --output fase3-evidence/sondas.jsonl
```

El observador solo usa tickets sintéticos. Calibra el objetivo de latencia para el entorno observado. Los objetivos de 99 % y el umbral mínimo de 25 ms de la simulación provienen del ejercicio local. Las solicitudes registran un ID de traza, ruta, resultado, duración, revision y versión sin el cuerpo del ticket. Render puede capturar estos eventos en stdout. Si se usa el servicio públicamente, monitorea disponibilidad y latencia con sondas externas y conserva las evidencias que se requieran durante el periodo de auditoría.

La simulación realiza la reversión del paquete local con RB-01 y deriva casos fuera de vocabulario a revisión humana con RB-02. En un incidente real conserva el ID del despliegue y el último despliegue sano. Si la versión nueva provoca una regresión, el responsable de operación decide la reversión en Render y comprueba `/ready` y las dos rutas sintéticas. Corrige o revierte la configuración Git para reconciliar el estado deseado con el recuperado. La alerta de cobertura léxica orienta investigación, muestreo con etiquetas y revisión humana. Considera reentrenar tras verificar degradación y validar por segmento. Publica un paquete nuevo, metadatos y evidencia en el mismo cambio. Limita la evidencia de equidad a los segmentos y conjuntos efectivamente evaluados.

## Fuentes técnicas

- Actividad 8, commit [b8cae1f](https://github.com/efrainkun-ai/Act8_AI_SupportAssist_Publico/commit/b8cae1fa1be53737f7127786aad8e0c1397db48e). Código de instrumentación, dashboard y runbooks adaptados.
- Render. [API para solicitar despliegues por commit](https://api-docs.render.com/reference/create-deploy).
- GitHub. [Entornos de despliegue](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments).
