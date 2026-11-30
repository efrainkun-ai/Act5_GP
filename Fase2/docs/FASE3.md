# Operación de AI SupportAssist en Fase III

El servicio de triaje financiero deriva tickets de prueba a soporte financiero humano o soporte general. Usa el paquete versionado `act6-nb-financial-v1` con umbral 0.24. La inferencia aprovecha la matriz TF-IDF ya calculada y conserva el resultado de MultinomialNB. Los casos fuera del alcance evaluado, incluidos tickets que declaran español, requieren atención humana. La API no ejecuta transacciones.

## Despliegue público verificado

El servicio [ai-supportassist-fase3](https://ai-supportassist-fase3.onrender.com/) se publicó en Render mediante el Blueprint versionado en [deploy/render-fase3.yaml](../deploy/render-fase3.yaml). Render registró el despliegue inicial como **Live** el 29 de noviembre de 2026. Usa Docker en el plan Free.

| Evidencia | Resultado |
|---|---|
| Revisión publicada | [`4cf6532a599c6d3e9611a90c9e7cef659444ed6a`](https://github.com/efrainkun-ai/Act5_GP/commit/4cf6532a599c6d3e9611a90c9e7cef659444ed6a) |
| Despliegue inicial | [`dep-dc6e0j95efls738i4ieg`](https://dashboard.render.com/web/srv-dc6e0j15efls738i4hn0/deploys/dep-dc6e0j95efls738i4ieg) |
| Identidad del modelo | [`/ready`](https://ai-supportassist-fase3.onrender.com/ready) reportó el commit y `act6-nb-financial-v1` con SHA-256 `3bcdf28fb22781d16bb2840ac9bd2f1861c7aae2853e7f4fc40695e1c8553790`. |
| Integración continua | [Ejecución 46338770869](https://github.com/efrainkun-ai/Act5_GP/actions/runs/46338770869). El runner aprobó 38 pruebas automatizadas, 10 comprobaciones HTTP y dos simulaciones de incidentes. |
| Verificación pública | 10 comprobaciones HTTP aprobadas. El reembolso se dirigió a atención financiera humana y el problema de acceso a soporte general. El texto vacío y el ticket declarado en español devolvieron HTTP 422 esperado. |

La ejecución de GitHub Actions validó el commit en el runner. El job de promoción a Render quedó omitido en esa ejecución. El Blueprint inició la publicación pública y la verificación posterior confirmó el mismo SHA. Las mediciones de latencia e incidentes del laboratorio se conservan como evidencia aislada. La comprobación pública acredita funcionalidad básica y trazabilidad.

## Flujo de promoción

La rama `fase3-ai-supportassist` conserva el estado deseado, la revisión del modelo y el workflow. GitHub Actions corre las regresiones, la comparación de inferencia, el despliegue Docker en el runner y las sondas del servicio, además de los dos incidentes aislados. El job de Render requiere que el flujo de validación concluya correctamente. Comprueba que el SHA aprobado siga siendo el de la rama, solicita ese SHA a Render, espera el estado live y comprueba revisión, versión y huella publicadas por `/ready`. La evidencia se vincula al ID de ejecución y, en Render, al ID de despliegue.

El servicio de Fase III ya está provisionado con `deploy/render-fase3.yaml` y `autoDeployTrigger: off`. El Blueprint de la raíz corresponde a la Fase II. Para habilitar la promoción automática en el servicio de Fase III, agrega la configuración de GitHub Actions indicada a continuación. En GitHub, crea el entorno `fase3-render` restringido a esta rama, guarda el secreto `RENDER_API_KEY` y las variables `RENDER_SERVICE_ID` y `RENDER_SERVICE_URL`, y habilita `RENDER_FASE3_ENABLED=true` como variable de repositorio. Configura la revisión del entorno según el control de cambios del equipo. Las ejecuciones sin esa variable prueban el despliegue aislado y omiten el job de nube.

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

El observador solo usa tickets sintéticos. Calibra el objetivo de latencia para el entorno observado. Los objetivos de 99 % y el umbral mínimo de 25 ms de la simulación provienen del ejercicio local. Las solicitudes registran un ID de traza, ruta, resultado, duración, revisión y versión sin el cuerpo del ticket. Render confirmó eventos JSON de preparación en stdout durante la verificación de la API pública. Para observar disponibilidad y latencia dentro de un periodo, ejecuta sondas externas con objetivos calibrados para el entorno y conserva las evidencias que se requieran durante la auditoría.

La simulación realiza la reversión del paquete local con RB-01 y deriva casos fuera de vocabulario a revisión humana con RB-02. En un incidente real conserva el ID del despliegue y el último despliegue sano. Si la versión nueva provoca una regresión, el responsable de operación decide la reversión en Render y comprueba `/ready` y las dos rutas sintéticas. Corrige o revierte la configuración Git para reconciliar el estado deseado con el recuperado. La alerta de cobertura léxica orienta investigación, muestreo con etiquetas y revisión humana. Considera reentrenar tras verificar degradación y validar por segmento. Publica un paquete nuevo, metadatos y evidencia en el mismo cambio. Limita la evidencia de equidad a los segmentos y conjuntos efectivamente evaluados.

## Fuentes técnicas

- Actividad 8, commit [b8cae1f](https://github.com/efrainkun-ai/Act8_AI_SupportAssist_Publico/commit/b8cae1fa1be53737f7127786aad8e0c1397db48e). Código de instrumentación, dashboard y runbooks adaptados.
- Render. [API para solicitar despliegues por commit](https://api-docs.render.com/reference/create-deploy).
- GitHub. [Entornos de despliegue](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments).
