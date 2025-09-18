# Este ficheiro funciona como o nosso "painel de controlo".
# Todas as configurações importantes do projeto estão centralizadas aqui.

variable "project_id" {
  description = "O ID do seu novo projeto na GCP."
  type        = string
  # IMPORTANTE: Substitua este valor pelo ID do seu novo projeto
  default     = "<seu-id-do-projeto>"
}

variable "region" {
  description = "A região onde os recursos serão criados."
  type        = string
  default     = "us-central1"
}

variable "credentials_file_path" {
  description = "O caminho para o ficheiro de credenciais JSON que o Terraform irá utilizar.(apenas para execução local)"
  type        = string
  # O .. sobe um nível para sair da pasta terraform e encontrar a pasta keys
  default     = "../keys/gcp-credentials.json"
}

variable "gcs_bucket_name" {
  description = "O nome do bucket no Google Cloud Storage. Deve ser único globalmente."
  type        = string
  # IMPORTANTE: Crie um nome único, por exemplo, com as suas iniciais
  default     = "<nome-do-seu-bucket>"
}

variable "bq_dataset_id" {
  description = "O ID do dataset no BigQuery para a camada de staging."
  type        = string
  default     = "<seu-is-bigquery>"
}

variable "service_account_name" {
  description = "O nome da conta de serviço que será criada para o pipeline."
  type        = string
  default     = "Sua-account name"
}