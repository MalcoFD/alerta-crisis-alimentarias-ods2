# Amplify Hosting sirve el frontend estatico con HTTPS. No se conecta a GitHub (no hace falta
# token): el workflow compila el frontend con la URL de la API y lo sube con
# `aws amplify create-deployment`. El navegador llama directo a API Gateway (otro dominio), por
# eso el backend permite este origen por CORS (CORS_ORIGINS).

resource "aws_amplify_app" "frontend" {
  name     = var.name
  platform = "WEB"

  # SPA con rutas del navegador: toda ruta sin extension de archivo devuelve index.html.
  custom_rule {
    source = "</^[^.]+$|\\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>"
    target = "/index.html"
    status = "200"
  }

  custom_headers = <<-EOT
    customHeaders:
      - pattern: '**'
        headers:
          - key: Referrer-Policy
            value: strict-origin-when-cross-origin
          - key: X-Content-Type-Options
            value: nosniff
          - key: X-Frame-Options
            value: DENY
  EOT
}

resource "aws_amplify_branch" "main" {
  app_id            = aws_amplify_app.frontend.id
  branch_name       = "main"
  stage             = "PRODUCTION"
  enable_auto_build = false
}

locals {
  web_url = "https://${aws_amplify_branch.main.branch_name}.${aws_amplify_app.frontend.default_domain}"
}
