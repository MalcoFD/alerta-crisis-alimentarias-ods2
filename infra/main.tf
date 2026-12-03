data "aws_caller_identity" "actual" {}

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

locals {
  tiene_gemini = var.gemini_api_key != ""
  tiene_clave  = nonsensitive(var.clave_acceso != "")
  secretos     = concat(aws_ssm_parameter.gemini[*].arn, aws_ssm_parameter.acceso[*].arn)
  # Dos subredes bastan para el ALB y evitan pagar una IP publica por cada zona.
  subnets = slice(sort(data.aws_subnets.default.ids), 0, 2)
}

# ---------- Imágenes ----------

resource "aws_ecr_repository" "api" {
  name                 = "${var.name}-api"
  force_delete         = true
  image_tag_mutability = "MUTABLE"
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conserva las 3 imágenes más recientes"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 3
      }
      action = { type = "expire" }
    }]
  })
}

# ---------- Artefactos del modelo ----------

resource "aws_s3_bucket" "artifacts" {
  bucket        = "${var.name}-artifacts-${data.aws_caller_identity.actual.account_id}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ---------- Secreto ----------

resource "aws_ssm_parameter" "gemini" {
  count = local.tiene_gemini ? 1 : 0
  name  = "/${var.name}/gemini_api_key"
  type  = "SecureString"
  value = var.gemini_api_key
}

resource "aws_ssm_parameter" "acceso" {
  count = local.tiene_clave ? 1 : 0
  name  = "/${var.name}/clave_acceso"
  type  = "SecureString"
  value = var.clave_acceso
}

# ---------- Logs ----------

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.name}"
  retention_in_days = 3
}

# ---------- Red ----------

resource "aws_security_group" "task" {
  name        = "${var.name}-task"
  description = "Trafico del VPC Link de API Gateway hacia la API"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.vpclink.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------- ECS ----------

resource "aws_ecs_cluster" "app" {
  name = var.name
}

resource "aws_ecs_task_definition" "app" {
  family                   = var.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  # Volumen efímero compartido entre el contenedor que descarga y la API.
  volume {
    name = "artifacts"
  }

  container_definitions = jsonencode([
    {
      name      = "init-artifacts"
      image     = "public.ecr.aws/aws-cli/aws-cli:latest"
      essential = false
      command   = ["s3", "sync", "s3://${aws_s3_bucket.artifacts.bucket}/artifacts", "/artifacts"]
      mountPoints = [{
        sourceVolume  = "artifacts"
        containerPath = "/artifacts"
        readOnly      = false
      }]
      logConfiguration = local.logs["init"]
    },
    {
      name      = "api"
      image     = "${aws_ecr_repository.api.repository_url}:latest"
      essential = true
      environment = [
        { name = "ARTIFACTS_DIR", value = "/artifacts" },
        { name = "CORS_ORIGINS", value = local.web_url },
        { name = "GEMINI_MODEL", value = var.gemini_model },
      ]
      secrets = concat(
        [for p in aws_ssm_parameter.gemini : { name = "GEMINI_API_KEY", valueFrom = p.arn }],
        [for p in aws_ssm_parameter.acceso : { name = "CLAVE_ACCESO", valueFrom = p.arn }],
      )
      dependsOn = [{ containerName = "init-artifacts", condition = "SUCCESS" }]
      mountPoints = [{
        sourceVolume  = "artifacts"
        containerPath = "/artifacts"
        readOnly      = true
      }]
      healthCheck = {
        command  = ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
        interval = 15
        timeout  = 5
        retries  = 5
        # Margen para que el init termine y la API cargue los modelos.
        startPeriod = 60
      }
      portMappings     = [{ containerPort = 8000, protocol = "tcp" }]
      logConfiguration = local.logs["api"]
    },
  ])
}

locals {
  logs = {
    for k in ["init", "api"] : k => {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = k
      }
    }
  }
}

resource "aws_ecs_service" "app" {
  name            = var.name
  cluster         = aws_ecs_cluster.app.id
  task_definition = aws_ecs_task_definition.app.arn
  launch_type     = "FARGATE"
  # Arranca en 0: aun no hay imagenes ni artefactos. El workflow de deploy lo sube a 1.
  desired_count = 0

  network_configuration {
    subnets          = local.subnets
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = true
  }

  service_registries {
    registry_arn   = aws_service_discovery_service.api.arn
    container_name = "api"
    container_port = 8000
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [desired_count]
  }
}
