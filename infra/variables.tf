variable "region" {
  description = "Región de AWS."
  type        = string
  default     = "us-east-1"
}

variable "name" {
  description = "Prefijo de los recursos."
  type        = string
  default     = "ods2"
}

variable "github_repo" {
  description = "Repositorio de GitHub autorizado a desplegar, con formato owner/repo."
  type        = string

  validation {
    condition     = can(regex("^[^/]+/[^/]+$", var.github_repo))
    error_message = "Usa el formato owner/repo."
  }
}

variable "create_oidc_provider" {
  description = "Crea el proveedor OIDC de GitHub. Pon false si la cuenta ya tiene uno."
  type        = bool
  default     = true
}

variable "gemini_api_key" {
  description = "Clave de Gemini para el chat (opcional)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "gemini_model" {
  description = "Modelo de Gemini."
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "task_cpu" {
  description = "CPU de la tarea Fargate."
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "Memoria (MiB) de la tarea Fargate."
  type        = number
  default     = 2048
}
