import os
import json
from google.cloud import storage
import requests
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
URL_BASE_TAXI_DATA = "https://d37ci6vzurychx.cloudfront.net/trip-data"
SERVICE_TYPE = "yellow"
STATE_FILE_PATH = "state/ingestion_state.json" 

def read_state(client, bucket_name):
    """Lê o ficheiro de estado do GCS para saber qual mês processar."""
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(STATE_FILE_PATH)
    
    try:
        print(f"🔹 A ler o ficheiro de estado de gs://{bucket_name}/{STATE_FILE_PATH}...")
        state_data = json.loads(blob.download_as_string())
        print(f"✅ Último estado processado: {state_data['year']}-{state_data['month']:02d}")
        return state_data['year'], state_data['month']
    except Exception as e:
        print(f"⚠️ Ficheiro de estado não encontrado. A começar do início (Dezembro de 2019).")
        return 2019, 12

def write_state(client, bucket_name, year, month):
    """Atualiza o ficheiro de estado no GCS com o último mês processado."""
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(STATE_FILE_PATH)
    
    new_state = {"year": year, "month": month}
    blob.upload_from_string(json.dumps(new_state))
    print(f"✅ Ficheiro de estado atualizado para: {year}-{month:02d}")

def main():
    """Função principal que orquestra o pipeline de ingestão sequencial."""
    storage_client = storage.Client()
    
    last_year, last_month = read_state(storage_client, GCS_BUCKET_NAME)
    
    next_date = datetime(last_year, last_month, 1) + relativedelta(months=1)
    year, month = next_date.year, next_date.month
    
    if next_date > datetime.now():
        print(f"🏁 Todos os dados históricos até à data atual foram processados. Pipeline em modo de espera.")
        return

    print(f"\n--- INICIANDO INGESTÃO SEQUENCIAL PARA {month:02d}/{year} ---")
    
    url = f"{URL_BASE_TAXI_DATA}/{SERVICE_TYPE}_tripdata_{year}-{month:02d}.parquet"
    local_filename = f"/tmp/{SERVICE_TYPE}_tripdata_{year}-{month:02d}.parquet"

    print(f"📥 A descarregar de: {url}...")
    try:
        response = requests.get(url, timeout=300)
        response.raise_for_status()
        
        with open(local_filename, 'wb') as f:
            f.write(response.content)
        print(f"✅ Download concluído.")

        gcs_path = f"bronze/{SERVICE_TYPE}_taxi/ano={year}/mes={month:02d}/{os.path.basename(local_filename)}"
        
        bucket = storage_client.bucket(GCS_BUCKET_NAME)
        blob = bucket.blob(gcs_path)
        blob.upload_from_filename(local_filename, timeout=600)
        print(f"✅ Ficheiro carregado para gs://{GCS_BUCKET_NAME}/{gcs_path}")

        write_state(storage_client, GCS_BUCKET_NAME, year, month)

    except requests.exceptions.HTTPError as e:
        print(f"💥 Falha no download. O ficheiro para {year}-{month:02d} pode não estar disponível. A tentar novamente na próxima execução. Erro: {e}")
    except Exception as e:
        print(f"💥 Erro inesperado: {e}")
    finally:
        if os.path.exists(local_filename):
            os.remove(local_filename)
            print(f"🧹 Ficheiro local removido.")

if __name__ == "__main__":
    main()