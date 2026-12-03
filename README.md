# Alerta temprana de crisis alimentarias · ODS 2

Pronóstico de IPC 3 o superior por distrito a 1, 2 y 3 años desde la última ronda del dataset, febrero de 2020. El [informe](reports/INFORME.md) presenta el método, las métricas y el alcance de los resultados.

![Flujo de Machine Learning del proyecto en 8 pasos: panorama, datos, exploración, preparación, selección, ajuste, presentación y despliegue](reports/diagramas/flujo-ml-azul-negro.png)

## Reproducir los pronósticos

Descarga `predicting_food_crises_data.zip` del [catálogo del Banco Mundial](https://microdata.worldbank.org/catalog/3811/get-microdata) y déjalo en la raíz. Usa Python 3.12.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r app_streamlit/requirements.txt
.venv/Scripts/python ejecutar_ml.py
```

Los notebooks 01–08 siguen la secuencia del curso. El 05 construye los pares anuales, el 06 llama al mismo entrenador que prepara los cuatro artefactos de la app y el 07 genera las métricas y los gráficos desde esos artefactos. El 08 verifica la coherencia de las salidas. El entrenador ajusta con `GridSearchCV` los hiperparámetros de Random Forest o Extra Trees, cuando uno de ellos resulta elegido, usando solo las ventanas de validación anteriores a la prueba. El notebook 06 guarda el modelo, los pronósticos y la validación dejando un país fuera ([validar_paises.py](validar_paises.py)) en `artifacts/`, que el repositorio incluye para que la app funcione sin reentrenar (unos 18 MB).

Si ya ejecutaste los notebooks 01–05 y conservas la carpeta `data/`, puedes regenerar los resultados con `python ejecutar_ml.py --desde 6`. Reinicia la API después de regenerar sus artefactos.

| Paso de la docente | Evidencia |
|---|---|
| 1. Panorama | Notebook 01 y pestaña **Metodología** |
| 2. Obtener datos | Notebook 02 y catálogo del Banco Mundial |
| 3. Explorar | Notebook 03, gráficos de cobertura y distribución |
| 4. Preparar | Notebook 04, matriz de entradas y pipeline del entrenador |
| 5. Seleccionar | Notebook 05, pares exactos y cortes temporales |
| 6. Ajustar y probar | Notebook 06, validación temporal, `GridSearchCV`, umbral y prueba anual |
| 7. Presentar | Notebook 07, informe y pestaña **Evaluación** |
| 8. Desplegar y supervisar | Notebook 08, disponibilidad de API y evaluación retrospectiva |

## Abrir el panel

```powershell
docker compose up -d --build
```

Abre el [panel React](http://127.0.0.1:8080) o la [documentación de la API](http://127.0.0.1:8080/api/docs). La API sirve los tres horizontes en `GET /pronosticos` y valida el artefacto al iniciar.

En el mapa, un borde oscuro grueso indica que el distrito supera o iguala el umbral de alerta. En **Evaluación** se muestran las rondas históricas y la prueba final por horizonte.

En Docker, las rutas HTTP llevan el prefijo `/api`. Usa `GET /api/modelo` para ver las métricas, `GET /api/distritos?buscar=Haiti` para consultar distritos y `GET /api/rondas/2020-02/riesgo?horizonte=3` para consultar un horizonte.

Para usar el prototipo Streamlit:

```powershell
.venv/Scripts/python -m streamlit run app_streamlit/anual.py
```

Abre [Streamlit](http://127.0.0.1:8501).


## Restringir el acceso

Define `CLAVE_ACCESO` en `.env` (Docker) o `clave_acceso` en `infra/terraform.tfvars` (AWS, mínimo 12 caracteres) para que el panel pida una contraseña compartida. La API exige `Authorization: Bearer <clave>` en las consultas salvo `/health`; la documentación sigue visible y permite autorizarse con el botón **Authorize**. Tras 10 intentos fallidos en un minuto, el visitante debe esperar. Sin contraseña el acceso es libre.

## Analizar un distrito

Selecciona un distrito en React y abre **Ver pronóstico, señales y fuentes**. La ficha muestra las atribuciones SHAP, los valores de origen frente a la mediana del país, la sensibilidad al cambiar una sola variable, la comparación histórica con el IPC observado y el chat.

Debajo, **Ensayar entradas con el modelo entrenado** calcula el riesgo con valores ingresados a mano:

- **Distrito del dataset:** los campos vacíos conservan sus valores de febrero de 2020 y los ingresados deben estar dentro del rango del país.
- **País fuera del dataset:** la fase IPC actual y la anterior son obligatorias, los demás campos vacíos toman la mediana de 2020 y el modelo ignora el país. El resultado es orientativo y se muestra junto a la validación con países no vistos.

Para habilitar **Chat de explicabilidad con Gemini**, copia [`.env.example`](.env.example) a `.env` en la raíz del repositorio:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Abre `.env`, escribe tu clave después de `GEMINI_API_KEY=` y aplica la configuración con `docker compose up -d --build`. Git incluye la plantilla y excluye el archivo local `.env`. El modelo predeterminado es `gemini-3.5-flash-lite` y se puede ajustar con `GEMINI_MODEL`.

Sin clave el chat queda desactivado y lo indica en pantalla; el resto del panel no se ve afectado.

Para que el chat sea fiable detrás de API Gateway (corta a los 30 s), el servidor trabaja con un presupuesto de 25 s. Si la búsqueda externa falla, tarda o no devuelve fuentes, responde solo con los datos del proyecto y lo avisa en la respuesta. Tras un límite de uso de Gemini evita la búsqueda durante 15 minutos. La primera pregunta de cada distrito se guarda en caché (1 hora, 6 horas si lleva fuentes) y no consume cupo. Para cuidar la clave hay un límite de 8 preguntas por minuto y visitante, 40 por minuto en total y 4 consultas simultáneas. Todos los valores se pueden ajustar con las variables `GEMINI_PRESUPUESTO_S`, `GEMINI_TIMEOUT_BUSQUEDA_S`, `CHAT_LIMITE_CLIENTE`, `CHAT_LIMITE_GLOBAL` y `GEMINI_MAX_CONCURRENTES`.

El chat conserva hasta tres intercambios como contexto para cada consulta. El panel pide explicaciones basadas solo en los datos del proyecto. La API admite además `"buscar": true` para consultar fuentes externas con Google Search, sujeto a la cuota del plan de Google; si Search está limitado, responde con los datos del proyecto.

La evidencia nacional que aporte una búsqueda da contexto y tiene un alcance distinto al de una evaluación distrital. La búsqueda no cambia las predicciones del modelo.

## Integración y despliegue

[CI](.github/workflows/ci.yml) valida Python, notebooks, métricas, frontend, Compose y Terraform. Una prueba de integración entrena con datos sintéticos y consulta en la API el pronóstico, la ficha, los escenarios y la entrada libre.

El despliegue en AWS está en [`infra/`](infra) (Terraform) y se publica con [deploy.yml](.github/workflows/deploy.yml). En cada push a `main` el workflow valida el código, sube `artifacts/` a S3, publica la API en ECR y ECS Fargate, y sube el frontend a Amplify.

```
GitHub (push a main) -> CI -> API: ECR -> ECS Fargate <- Cloud Map <- VPC Link <- API Gateway (HTTPS)
                      -> Web: zip -> Amplify Hosting (HTTPS) --- el navegador llama a API Gateway (CORS)
                      -> Modelo: artifacts/ -> S3 -> ECS al arrancar
```

Pasos (solo se hacen una vez):

1. En AWS crea un usuario IAM `terraform-admin` con `AdministratorAccess` y una access key, y ejecuta `aws configure`.
2. `cd infra`, copia `terraform.tfvars.example` a `terraform.tfvars` y pon `github_repo` (`owner/repo`) y, si quieres el chat, `gemini_api_key`.
3. `terraform init` y `terraform apply`.
4. En GitHub, Settings > Secrets and variables > Actions > Variables, crea `AWS_ROLE_ARN` con el valor de `terraform output AWS_ROLE_ARN`. Si usas otra región que `us-east-1`, crea también `AWS_REGION`.
5. Haz push a `main`. El workflow hace el resto y la URL final aparece con `terraform output url`. Si falla con `Not authorized to perform sts:AssumeRoleWithWebIdentity`, revisa en CloudTrail el `sub` que envía GitHub: si incluye identificadores numéricos, pon `github_repo` con ese formato (`owner@ID/repo@ID`) y repite `terraform apply`.
6. Al acabar la demo: `terraform destroy` y elimina el usuario IAM.

Para actualizar el modelo, ejecuta `python ejecutar_ml.py`, haz commit de `artifacts/` y push.
