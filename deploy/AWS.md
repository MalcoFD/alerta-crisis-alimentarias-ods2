# Publicar el prototipo en AWS

La publicación crea dos imágenes privadas en ECR. El despliegue en EC2 se ejecuta manualmente y usa un directorio privado de artefactos. El dataset original se usa solo para el entrenamiento.

## 1. Preparar AWS y GitHub

- Crea dos repositorios ECR privados, `ods2-api` y `ods2-frontend`, en la misma región.
- Configura un proveedor OIDC de GitHub Actions y un rol para publicar solo en ambos repositorios. Restringe el sujeto de confianza a `repo:ORG/REPO:environment:aws` y la audiencia a `sts.amazonaws.com`. En GitHub, crea el entorno `aws`, restringe su despliegue a `main` y define sus variables `AWS_REGION` y `AWS_ECR_ROLE_ARN`. El rol requiere `ecr:GetAuthorizationToken` y permisos de lectura y subida de imagen en los dos repositorios.
- Prepara una instancia EC2 Linux **x86_64** con Docker Engine, Docker Compose v2 y AWS CLI v2. Asigna un perfil de instancia con acceso de lectura a las dos imágenes. Usa Systems Manager Session Manager o un proxy HTTPS con el acceso que acuerde el equipo. Compose solo escucha en loopback. Mantén Gemini desactivado para una demo pública sin control de acceso.
- Ejecuta **Publicar imágenes en Amazon ECR** desde `main`. GitHub corre CI antes de subir las dos imágenes con el SHA completo del commit.

[OIDC entre GitHub y AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) · [Autenticación en ECR](https://docs.aws.amazon.com/cli/latest/reference/ecr/get-login-password.html)

## 2. Preparar y transferir artefactos

En el mismo commit etiquetado, ejecuta `python ejecutar_ml.py` con el ZIP oficial disponible. Transfiere por un canal privado autorizado los cuatro archivos de `artifacts/` a un directorio de la instancia, por ejemplo `/opt/ods2/artifacts/<SHA>`:

- `pronosticos_anuales.json`
- `modelos_anuales.joblib`
- `entradas_anuales.parquet`
- `prueba_anual.parquet`

Usa únicamente el pipeline serializado generado por el equipo. Una opción de transferencia es S3 privado con permisos limitados al prefijo del proyecto, si el acceso y la licencia del dataset lo permiten.

## 3. Levantar y comprobar

Desde la raíz del repositorio en EC2, ejecuta `cp deploy/aws.env.example .env` y limita permisos con `chmod 600 .env`. Completa el registro, la región, el SHA publicado y la ruta absoluta a sus artefactos. Para conectar Docker y lanzar la app:

```bash
set -euo pipefail
set -a
. ./.env
set +a
aws ecr get-login-password --region "$AWS_REGION" |
  docker login --username AWS --password-stdin "$ECR_REGISTRY"
for f in pronosticos_anuales.json modelos_anuales.joblib entradas_anuales.parquet prueba_anual.parquet; do
  test -s "$ARTIFACTS_PATH/$f"
done
docker compose -f deploy/compose.aws.yml pull
docker compose -f deploy/compose.aws.yml up -d --wait
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS http://127.0.0.1:8080/api/modelo
curl -fsS 'http://127.0.0.1:8080/api/distritos/944/analisis?horizonte=1'
```

Verifica en el navegador los tres años, el panel Evaluación y la ficha de un distrito. Para regresar a una versión previa, restaura el SHA y la ruta de artefactos correspondientes en `.env` y vuelve a ejecutar `pull` y `up -d --wait`. Conserva el último despliegue sano y sus artefactos.


Desde tu equipo, con Session Manager Plugin instalado, puedes abrir el puerto local sin exponer el servicio de Compose:

```bash
aws ssm start-session --target i-ID_DE_LA_INSTANCIA   --document-name AWS-StartPortForwardingSession   --parameters '{"portNumber":["8080"],"localPortNumber":["8080"]}'
```

Abre http://127.0.0.1:8080. El IAM de tu usuario necesita autorización para iniciar esa sesión y la instancia debe aparecer como nodo administrado.
