# Este ficheiro é o "plano de construção".
# Ele descreve todos os recursos que o Terraform deve criar no GCP.

# 1. Recurso: Bucket no Google Cloud Storage
resource "google_storage_bucket" "data_lake_bucket" {
  name          = var.gcs_bucket_name
  location      = var.region
  storage_class = "STANDARD"
  force_destroy = true
}

# 2. Recurso: Dataset no BigQuery
resource "google_bigquery_dataset" "staging_dataset" {
  dataset_id = var.bq_dataset_id
  project    = var.project_id
  location   = var.region
  delete_contents_on_destroy = true

}

# 3. Recurso: Conta de Serviço para os nossos pipelines
resource "google_service_account" "pipeline_runner" {
  account_id   = var.service_account_name
  display_name = "Service Account for NYC Taxi Pipeline"
}

# 4. Permissões (IAM Bindings) para a Conta de Serviço

# Permissão para ler e escrever no GCS
resource "google_project_iam_member" "storage_admin" {
  project = var.project_id
  role    = "roles/storage.admin" # Usamos o papel de Admin para garantir todas as permissões
  member  = "serviceAccount:${google_service_account.pipeline_runner.email}"
}

# Permissão para criar jobs e ler dados no BigQuery
resource "google_project_iam_member" "bigquery_user" {
  project = var.project_id
  role    = "roles/bigquery.user"
  member  = "serviceAccount:${google_service_account.pipeline_runner.email}"
}

# Permissão para criar e editar tabelas no BigQuery
resource "google_project_iam_member" "bigquery_data_editor" {
  project = var.project_id
  role    = "roles/bigquery.dataEditor"
  member  = "serviceAccount:${google_service_account.pipeline_runner.email}"
}