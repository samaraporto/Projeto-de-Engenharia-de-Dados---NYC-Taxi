# Este ficheiro define os recursos para a orquestração do pipeline.

# 1. Recurso: Repositório no Artifact Registry (A nossa "garagem" para os robôs)
resource "google_artifact_registry_repository" "repo" {
  location      = var.region
  repository_id = "nyc-taxi-repo"
  description   = "Repositório para imagens do pipeline NYC Taxi"
  format        = "DOCKER"
}

# 2. Recurso: Conta de Serviço para os Agendadores
# Esta é a identidade que o Cloud Scheduler usará para "acordar" os nossos robôs.
resource "google_service_account" "scheduler_invoker" {
  account_id   = "scheduler-job-invoker-sa"
  display_name = "Service Account for Cloud Scheduler"
}

# 3. Permissão para a Conta de Serviço dos Agendadores
# Damos-lhe a permissão para executar Cloud Run Jobs.
resource "google_project_iam_member" "scheduler_run_invoker" {
  project = var.project_id
  role    = "roles/run.invoker" # Este papel permite executar Jobs e invocar Serviços
  member  = "serviceAccount:${google_service_account.scheduler_invoker.email}"
}

# 4. Recurso: O "Robô" de Ingestão (Cloud Run Job)
resource "google_cloud_run_v2_job" "ingestao" {
  name     = "job-ingestao-dados-bronze-tf"
  location = var.region

  template {
    template {
      # O Job irá usar a identidade que já criámos no main.tf
      service_account = google_service_account.pipeline_runner.email
        timeout="3000s"
      containers {
        # IMPORTANTE: A imagem precisa de ser construída antes de executar 'terraform apply'
        image = "${var.region}-docker.pkg.dev/${var.project_id}/nyc-taxi-repo/pipeline-ingestao:v3"
        env {
          name  = "GCS_BUCKET_NAME"
          value = var.gcs_bucket_name
        }
      }
    }
  }

  # Garante que a permissão é criada antes do job
  depends_on = [google_project_iam_member.scheduler_run_invoker]
}

# 5. Recurso: O "Robô" de Transformação (Cloud Run Job)
resource "google_cloud_run_v2_job" "transformacao" {
  name     = "job-transformacao-dados-silver-tf"
  location = var.region

  template {
    template {
      service_account = google_service_account.pipeline_runner.email

      # Aumentamos a memória e o tempo limite, como aprendemos na depuração manual
      containers {
        image = "${var.region}-docker.pkg.dev/${var.project_id}/nyc-taxi-repo/pipeline-transformacao:v4"

        env {
          name  = "GCP_PROJECT_ID"
          value = var.project_id
        }
        env {
          name  = "GCS_BUCKET_NAME"
          value = var.gcs_bucket_name
        }
        env {
          name  = "BIGQUERY_DATASET_ID"
          value = var.bq_dataset_id
        }
        env {
          name  = "TABELA_VIAGENS_GOLD"
          value = "fct_viagens_enriquecidas"
        }

        resources {
          limits = {
            cpu    = "1"
            memory = "4Gi"
          }
        }
      }
      timeout = "7200s" # 2 horas
    }
  }
  depends_on = [google_project_iam_member.scheduler_run_invoker]
}

# 6. Recurso: O "Despertador" de Ingestão (Cloud Scheduler)
resource "google_cloud_scheduler_job" "ingestao_diario" {
  name        = "agendador-ingestao-diario-tf"
  description = "Executa a ingestão sequencial de dados históricos uma vez por dia."
  schedule    = "0 5 * * *" # Todos os dias às 5 da manhã
  time_zone   = "America/Sao_Paulo"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.ingestao.name}:run"
    
    oidc_token {
      service_account_email = google_service_account.scheduler_invoker.email
      audience              = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.ingestao.name}:run"
    }
  }
}

# 7. Recurso: O "Despertador" de Transformação (Cloud Scheduler)
resource "google_cloud_scheduler_job" "transformacao_15min" {
  name        = "agendador-transformacao-15min-tf"
  description = "Executa o pipeline de transformação a cada 15 minutos."
  schedule    = "*/15 * * * *" # A cada 15 minutos
  time_zone   = "America/Sao_Paulo"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.transformacao.name}:run"

    oidc_token {
      service_account_email = google_service_account.scheduler_invoker.email
      audience              = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.transformacao.name}:run"
    }
  }
}

# 8. MELHORIA: Criar o ficheiro de estado inicial do pipeline de ingestão
resource "google_storage_bucket_object" "initial_state" {
  name    = "state/ingestion_state.json"
  bucket  = var.gcs_bucket_name
  content = "{\"year\": 2020, \"month\": 4}"

  # Garante que o ficheiro só é criado depois de o bucket existir
  depends_on = [google_storage_bucket.data_lake_bucket]
}