# Pipeline de Dados de Corridas de Táxi de NYC no Google Cloud

## 1. Visão Geral do Projeto
Este projeto implementa um pipeline de dados completo e automatizado no **Google Cloud Platform (GCP)** para a ingestão, transformação e análise dos dados públicos de corridas de táxis de Nova Iorque.

A arquitetura é 100% gerida como **Infraestrutura como Código (IaC)** usando **Terraform**, garantindo reprodutibilidade e escalabilidade.  
O pipeline processa os dados históricos de forma sequencial e carrega os dados limpos e enriquecidos para o **BigQuery**, prontos para serem analisados com ferramentas de **Business Intelligence** como o **Looker Studio**.

### Arquitetura
- **Ingestão de Dados**: Um **Cloud Run Job** agendado diariamente (**Cloud Scheduler**) descarrega os ficheiros Parquet de cada mês a partir de Abril de 2020 e deposita-os numa zona *bronze* do **Google Cloud Storage (GCS)**.  
- **Transformação de Dados**: Um segundo **Cloud Run Job**, agendado a cada 15 minutos, verifica a zona *bronze*, processa os ficheiros novos, limpa, enriquece os dados e carrega o resultado para o **BigQuery**.  
- **Orquestração**: **Cloud Scheduler** para a execução agendada dos pipelines.  
- **Infraestrutura como Código**: **Terraform** para a gestão de todos os recursos da nuvem.  

---

## Guia de Implementação: Do Zero à Produção

### Passo 1: Configuração Inicial do Projeto
1. **Crie um Novo Projeto GCP**:
   - Acesse a página de criação de projetos do Google Cloud.
   - Dê um nome ao seu projeto.
   - Anote o **ID do projeto**.
   - Certifique-se de que uma conta de faturação está associada ao novo projeto.

2. **Crie uma Conta de Serviço para o Terraform**:
   - No Console do GCP, navegue para **IAM e Administração > Contas de Serviço**.
   - IMPORTANTE: Certifique-se de que o seu novo projeto está selecionado.
   - Clique em **+ CRIAR CONTA DE SERVIÇO**.
   - Nome: `terraform-admin`.
   - Conceda a esta conta o papel de **Editor**.

3. **Configure os Ficheiros Locais**:
   - Abra o ficheiro `terraform/variables.tf` e atualize principalmente:
     - `project_id`: ID do seu novo projeto.
     - `gcs_bucket_name`: nome único global para o bucket (ex: `nyc-taxi-final-bucket-sp`).
     - `E quaisquer outras váriaveis que precisem de modificação`. 

---

## Passo 2: Implementação via Cloud Shell 
Para simplificar a implementação e evitar gestão de credenciais, use o **Cloud Shell**.

1. **Prepare o Ambiente no Cloud Shell**:
   - Compacte as pastas `services/` e `terraform/` em `.zip`.
   - Abra o **Cloud Shell**.
   - Defina o seu projeto como padrão:
     ```bash
     gcloud config set project SEU_NOVO_ID_DE_PROJETO
     ```
   - Faça o upload e descompacte os ficheiros `.zip`.

![](./images/zips.png)

2. **Execute a Sequência de Construção Completa**  
   Copie e cole no **Cloud Shell**:

   ```bash
   # PASSO 1: HABILITAR TODAS AS APIS NECESSÁRIAS
   gcloud services enable iam.googleapis.com storage.googleapis.com bigquery.googleapis.com artifactregistry.googleapis.com run.googleapis.com cloudbuild.googleapis.com cloudscheduler.googleapis.com cloudresourcemanager.googleapis.com

   # PASSO 2: CRIAR O REPOSITÓRIO DE IMAGENS ("A GARAGEM")
   echo "--- Criando o repositório no Artifact Registry..."
   gcloud artifacts repositories create nyc-taxi-repo --repository-format=docker --location=us-central1 --description="Repositório para imagens do pipeline"
   ```

![](./images/repo-ar.png)


   ```bash
   # PASSO 3: CONSTRUIR AS IMAGENS DOS PIPELINES ("OS ROBÔS")
   echo "--- Construindo a imagem de ingestão..."
   cd services/ingestao && gcloud builds submit --tag us-central1-docker.pkg.dev/gcloud config get-value project)/nyc-taxi-repo/
   pipeline-ingestao:v3 && cd ../..
   echo "--- Construindo a imagem de transformação..."
   cd services/transformacao && gcloud builds submit --tag us-central1-docker.pkg.dev/gcloud config get-value project)/nyc-taxi-repo/
   pipeline-transformacao:v4 && cd ../..
   ```

![](./images/images.png)

   ```bash
   # PASSO 4: EXECUTAR O TERRAFORM ("A FÁBRICA")
   echo "--- Construindo a infraestrutura com o Terraform..."
   cd terraform
   terraform init
   terraform apply --auto-approve
   ```
**Confirme se a infra está disponível no seu projeto**


### Ponto importante:
   Depois de subir a infra com Terraform, na barra de pesquisa do console, busque por Cloud Scheduler, agora você precisa alterar uma configuração dos schedulers. Clique em um dos schedulers, procure por __Configurar a Execução__, em __Cabeçalho de Auth__, troque __Adicionar token de OIDC__ por __Adicionar token de OAuth__.


![](./images/auth_ingestao.png)

![](./images/auth_transformacao.png)

## Importante

Para testar e ter certeza de que tudo estar funcionando, force a execução.
Busque por Cloud Scheduler, no scheduler de ingestão, clique nos 3 pontos e force a execução. Vá para a página de jobs, entre no job __job-ingestao-dados-bronze-tf__

![](./images/forca_exec_ingest.png)

![](./images/ingest_executado.png)

Vá para o bucket, agora é possivel ver o arquivo disponível.

![](./images/arquivo_ingest_bucket.png)

Faça o mesmo processo de forçar execução no job de transformação.

![](./images/forca_exec_trans.png)

![](./images/trans_executado.png)

Esse processo move os arquivos da pasta original para a archive.

![](./images/arquivo_trasn_bucket.png)

### E finalmente, vá para a página do Big Query e procure sua tabela transformada e particionada.

![](./images/bigquery.png)