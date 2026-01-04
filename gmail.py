import os.path
import base64
from bs4 import BeautifulSoup # Importamos la nueva librería

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# If modifying these scopes, delete the file token.json.
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

def authenticate_gmail():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def get_message():
    # Asegúrate de que el asunto coincida EXACTAMENTE con tus correos
    query_string = 'subject:"Comprobante Transferencia de fondos" label:INBOX'
    
    # Quitamos el While True infinito, no es necesario para una ejecución simple
    try:
        service = authenticate_gmail()
        results = service.users().messages().list(userId="me", labelIds=["INBOX"], q=query_string, maxResults=10).execute()
        messages = results.get("messages", [])
        return messages
    except HttpError as error:
        print(f"An error occurred: {error}")
        return []
    
def get_body_content(payload):
    body_data = None
    if 'parts' in payload:
        for part in payload['parts']:
            if part['mimeType'] == 'text/html':
                body_data = part['body'].get('data')
                break
    elif 'body' in payload:
        body_data = payload['body'].get('data')

    if body_data:
        return base64.urlsafe_b64decode(body_data).decode('utf-8')
    return None

# 2. Lógica específica para el HTML de Santander
def parse_santander_html(html_content):
    soup = BeautifulSoup(html_content, 'html.parser')
    monto = "No encontrado"
    destinatario = "No encontrado"

    # A. Extraer Monto (Busca "Monto transferido" y toma el siguiente tag <strong>)
    label_monto = soup.find(string=lambda text: text and "Monto transferido" in text)
    if label_monto:
        valor_monto = label_monto.find_next("strong")
        if valor_monto:
            monto = valor_monto.get_text(strip=True)

    # B. Extraer Destinatario (Busca "Datos de destino" -> "Nombre" -> Siguiente Celda)
    header_destino = soup.find(string=lambda text: text and "Datos de destino" in text)
    if header_destino:
        # Buscamos la etiqueta "Nombre" que esté DESPUÉS del título "Datos de destino"
        label_nombre = header_destino.find_next(string=lambda text: text and "Nombre" in text.strip())
        if label_nombre:
            # Subimos al <td> y buscamos el siguiente <td> hermano
            celda_nombre = label_nombre.find_parent('td')
            if celda_nombre:
                celda_valor = celda_nombre.find_next('td')
                if celda_valor:
                    destinatario = celda_valor.get_text(strip=True)
    
    return monto, destinatario

# 3. Tu función principal modificada
def extract_metadata(messages_list):
    # NOTA: Es recomendable autenticar una sola vez fuera y pasar el 'service' como argumento.
    # Si prefieres mantenerlo aquí, instanciamos el servicio:
    service = authenticate_gmail() 
    
    datos_extraidos = []

    try:
        if not messages_list:
            print("No se encontraron mensajes para procesar.")
            return []

        print(f"Procesando {len(messages_list)} correos...")

        for msg in messages_list:
            # IMPORTANTE: format='full' es necesario para obtener el cuerpo del correo
            msg_full = service.users().messages().get(userId='me', id=msg['id'], format='full').execute()
            payload = msg_full.get('payload', {})
            headers = payload.get('headers', [])

            # Extraer fecha y asunto de los headers
            date = next((h['value'] for h in headers if h['name'] == 'Date'), 'Desconocido')
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'Desconocido')

            # Extraer y analizar el cuerpo HTML
            html_body = get_body_content(payload)
            
            monto = "N/A"
            destinatario = "N/A"

            if html_body:
                monto, destinatario = parse_santander_html(html_body)

            # Guardar resultados
            datos_extraidos.append({
                'id': msg['id'],
                'date': date,
                'subject': subject,
                'destinatario': destinatario, # Dato extraído del HTML
                'monto': monto                # Dato extraído del HTML
            })

        return datos_extraidos

    except HttpError as error:
        print(f"Ocurrió un error en la API: {error}")
        return []


def main():  
    try:
        print("Buscando correos...")
        message_list = get_message()
        result = extract_metadata(message_list)
        
        if result:
            for item in result:
                print(f"--- Transferencia ---")
                print(f"Fecha: {item['date']}")
                print(f"Destinatario: {item['destinatario']}")
                print(f"Monto: {item['monto']}")
            print("\nProceso terminado.")
        else:
            print("No se encontraron datos.")
            
    except Exception as error:
        print(f"Error general: {error}")


if __name__ == "__main__":
    main()