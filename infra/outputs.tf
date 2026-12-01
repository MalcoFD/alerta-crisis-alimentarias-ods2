output "url" {
  description = "URL publica de la aplicacion (frontend en Amplify)."
  value       = local.web_url
}

output "api_url" {
  description = "URL de la API (API Gateway). El frontend se compila con ella como VITE_API_URL."
  value       = aws_apigatewayv2_api.api.api_endpoint
}

output "AWS_ROLE_ARN" {
  description = "Variable de GitHub AWS_ROLE_ARN."
  value       = aws_iam_role.github.arn
}

output "AWS_REGION" {
  description = "Variable de GitHub AWS_REGION (solo si no es us-east-1)."
  value       = var.region
}
