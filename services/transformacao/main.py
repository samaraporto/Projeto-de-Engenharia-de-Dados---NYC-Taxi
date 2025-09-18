import os
from io import BytesIO
import pandas as pd
from google.cloud import bigquery, storage
from google.cloud.exceptions import NotFound
import pyarrow.parquet as pq

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
BIGQUERY_DATASET_ID = os.getenv("BIGQUERY_DATASET_ID")
TABELA_VIAGENS_GOLD = os.getenv("TABELA_VIAGENS_GOLD")
URL_ZONAS = "https://d37ci6vzurychx.cloudfront.net/misc/taxi+_zone_lookup.csv"

storage_client = storage.Client()
bq_client = bigquery.Client(project=GCP_PROJECT_ID)


def garantir_dataset_existe(id_dataset):
    """Verifica se um dataset existe no BigQuery e o cria caso não exista."""
    id_completo_dataset = f"{GCP_PROJECT_ID}.{id_dataset}"
    try:
        bq_client.get_dataset(id_completo_dataset)
    except NotFound:
        print(f"!!! Dataset {id_completo_dataset} não encontrado. Criando...")
        dataset = bigquery.Dataset(id_completo_dataset)
        dataset.location = "us-central1"
        bq_client.create_dataset(dataset, timeout=30)
        print(f"+++ Dataset {id_completo_dataset} criado com sucesso.")


def carregar_dimensao_zonas():
    """Baixa, transforma e retorna um DataFrame com os dados das zonas."""
    print("!!! Iniciando carga da dimensão de zonas...")
    try:
        df_zonas = pd.read_csv(URL_ZONAS)
        df_zonas.rename(columns={'LocationID': 'location_id', 'Borough': 'bairro', 'Zone': 'zona'}, inplace=True)
        df_zonas['location_id'] = df_zonas['location_id'].astype('Int64')
        return df_zonas[['location_id', 'bairro', 'zona']]
    except Exception as e:
        print(f"---ERROR--- Erro ao carregar dimensão de zonas: {e}")
        raise


def renomear_e_selecionar_colunas(df):
    """Renomeia as colunas originais e seleciona as que serão utilizadas."""
    dicionario_renomear = {
        'VendorID': 'id_vendedor', 'tpep_pickup_datetime': 'data_hora_partida',
        'tpep_dropoff_datetime': 'data_hora_chegada', 'passenger_count': 'contagem_passageiros',
        'trip_distance': 'distancia_viagem', 'RatecodeID': 'id_codigo_tarifa',
        'store_and_fwd_flag': 'indicador_armazenar_encaminhar', 'PULocationID': 'id_local_partida',
        'DOLocationID': 'id_local_chegada', 'payment_type': 'tipo_pagamento',
        'fare_amount': 'valor_tarifa', 'extra': 'valor_extra', 'mta_tax': 'taxa_mta',
        'tip_amount': 'valor_gorjeta', 'tolls_amount': 'valor_pedagios',
        'improvement_surcharge': 'sobretaxa_melhoria', 'total_amount': 'valor_total',
        'congestion_surcharge': 'sobretaxa_congestionamento', 'airport_fee': 'taxa_aeroporto'
    }
    df = df.rename(columns=dicionario_renomear)
    
    colunas_para_manter = [
        'data_hora_partida', 'data_hora_chegada', 'contagem_passageiros',
        'distancia_viagem', 'id_local_partida', 'id_local_chegada', 'tipo_pagamento',
        'valor_tarifa', 'valor_extra', 'taxa_mta', 'valor_gorjeta', 'valor_pedagios',
        'sobretaxa_melhoria', 'valor_total'
    ]
    return df[[col for col in colunas_para_manter if col in df.columns]]

def limpar_dados_viagem(df):
    """Aplica as regras de limpeza e validação dos dados da viagem."""
    df['contagem_passageiros'] = df['contagem_passageiros'].fillna(1)
    df.loc[df['contagem_passageiros'] == 0, 'contagem_passageiros'] = 1
    df = df[df['contagem_passageiros'].between(1, 8)]
    
    condicao_invalida = (df['distancia_viagem'] <= 0) & (df['valor_tarifa'] <= 0)
    df = df[~condicao_invalida]
    
    df = df.dropna(subset=['valor_tarifa', 'distancia_viagem', 'valor_total'])
    df['data_hora_partida'] = pd.to_datetime(df['data_hora_partida'])
    df['data_hora_chegada'] = pd.to_datetime(df['data_hora_chegada'])
    df = df[df['data_hora_chegada'] >= df['data_hora_partida']]
    return df

def traduzir_colunas_categoricas(df):
    """Traduz os códigos numéricos para texto."""
    mapa_pagamentos = {1: 'Cartão de Crédito', 2: 'Dinheiro', 3: 'Sem Cobrança', 4: 'Disputa'}
    df['tipo_pagamento'] = df['tipo_pagamento'].replace(mapa_pagamentos)
    valores_numericos_restantes = pd.to_numeric(df['tipo_pagamento'], errors='coerce').notna()
    df.loc[valores_numericos_restantes, 'tipo_pagamento'] = 'Não especificado'
    return df

def enriquecer_com_zonas(df, df_zonas):
    """Adiciona as informações de bairro e zona."""
    df = pd.merge(df, df_zonas, left_on='id_local_partida', right_on='location_id', how='left')
    df.rename(columns={'bairro': 'bairro_partida', 'zona': 'zona_partida'}, inplace=True)
    df = pd.merge(df, df_zonas, left_on='id_local_chegada', right_on='location_id', how='left')
    df.rename(columns={'bairro': 'bairro_chegada', 'zona': 'zona_chegada'}, inplace=True)
    return df.drop(columns=['location_id_x', 'location_id_y'], errors='ignore')

def transformar_e_enriquecer_chunk(df_chunk, df_zonas):
    """Orquestra a sequência de todas as transformações para um chunk."""
    df = renomear_e_selecionar_colunas(df_chunk)
    df = limpar_dados_viagem(df)
    df = traduzir_colunas_categoricas(df)
    df = enriquecer_com_zonas(df, df_zonas)
    return df


def carregar_para_bigquery(df, nome_tabela):
    """Carrega um DataFrame para uma tabela particionada no BigQuery."""
    if df.empty: return

    id_tabela = f"{GCP_PROJECT_ID}.{BIGQUERY_DATASET_ID}.{nome_tabela}"
    job_config = bigquery.LoadJobConfig(
        write_disposition="WRITE_APPEND",
        time_partitioning=bigquery.TimePartitioning(type_=bigquery.TimePartitioningType.DAY, field="data_hora_partida"),
        create_disposition="CREATE_IF_NEEDED",
    )
    job = bq_client.load_table_from_dataframe(df, id_tabela, job_config=job_config)
    job.result()
    print(f"+++ {len(df)} linhas carregadas para a tabela particionada {id_tabela}.")


def mover_ficheiro(bucket, blob, pasta_destino):
    """Move um ficheiro para uma pasta de destino (archive ou error)."""
    caminho_origem = blob.name
    caminho_destino = caminho_origem.replace('bronze/', f'{pasta_destino}/', 1)
    
    bucket.copy_blob(blob, bucket, caminho_destino)
    blob.delete()
    print(f" Ficheiro movido de {caminho_origem} para {caminho_destino}")


def main():
    """Função principal que orquestra o pipeline de transformação."""
    print("\n INICIANDO PIPELINE DE TRANSFORMAÇÃO AGENDADO ")
    bucket = storage_client.bucket(GCS_BUCKET_NAME)
    
    garantir_dataset_existe(BIGQUERY_DATASET_ID)
    df_zonas = carregar_dimensao_zonas()
    
    blobs_para_processar = list(bucket.list_blobs(prefix="bronze/"))
    
    files_found = False
    for blob in blobs_para_processar:
        if not blob.name.endswith(".parquet"): continue 
        
        files_found = True
        print(f"\n🔄 Processando ficheiro em chunks: {blob.name}...")
 
        try:
            dados_brutos = blob.download_as_bytes()
            parquet_file = pq.ParquetFile(BytesIO(dados_brutos))
            
            for i, batch in enumerate(parquet_file.iter_batches(batch_size=100000)):
                print(f"  - Processando chunk {i+1}...")
                df_chunk = batch.to_pandas()
                df_silver_chunk = transformar_e_enriquecer_chunk(df_chunk, df_zonas)
                carregar_para_bigquery(df_silver_chunk, TABELA_VIAGENS_GOLD)
            
            mover_ficheiro(bucket, blob, "archive")

        except Exception as e:
            print(f"---ERROR--- Erro fatal ao processar o ficheiro {blob.name}: {e}")
            print("!!! A mover o ficheiro para a pasta de erro.")
            mover_ficheiro(bucket, blob, "error")

    if not files_found:
        print("✅ Nenhum ficheiro .parquet novo na pasta bronze para processar.")

    print("\n PIPELINE DE TRANSFORMAÇÃO CONCLUÍDO ")

if __name__ == "__main__":
    main()