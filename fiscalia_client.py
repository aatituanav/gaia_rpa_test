import json 
import re 
import sys 
import time 
import requests 
from datetime import datetime 
from bs4 import BeautifulSoup 
from urllib.parse import quote


BASE_URL = "https://www.gestiondefiscalias.gob.ec"
ENDPOINT = "/siaf/comunes/noticiasdelito/info_mod.php"

HEADERS = {
    "accept": "*/*",
    "accept-language": "es-ES,es;q=0.9",
    "referer": f"{BASE_URL}/siaf/informacion/web/noticiasdelito/index.php",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}

ESTADOS_RELEVANTES = {"SOSPECHOSO", "APREHENDIDO", "PROCESADO"}


def limpiar_texto(texto: str) -> str:
    """Elimina espacios extra, saltos de línea y tabulaciones del texto extraído."""
    if not texto:
        return ""
    return re.sub(r"\s+", " ", texto).strip()


def estandarizar_fecha(fecha_str: str) -> str:
    """Intenta convertir cualquier formato de fecha recibido al estándar ISO (AAAA-MM-DD)."""
    fecha_str = limpiar_texto(fecha_str)
    for fmt in ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]:
        try:
            return datetime.strptime(fecha_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue # Si falla un formato, prueba el siguiente
    return fecha_str


def construir_businfo(cedula: str) -> str:
    """
    Construye un string serializado de PHP que el servidor requiere.
    La Fiscalía espera el parámetro 'businfo' en un formato específico de PHP (a:1:{...}).
    """
    longitud = len(cedula)
    return f'a:1:{{i:0;s:{longitud}:"{cedula}";}}'



def parsear_html(html: str, cedula: str) -> dict:
    """Analiza el HTML recibido y extrae la información de los casos penales."""
    soup = BeautifulSoup(html, "html.parser") 

    # Si el HTML contiene este texto, significa que la persona no tiene registros
    texto_completo = soup.get_text()
    if "No existen coincidencias" in texto_completo:
        return {
            "cedula": cedula,
            "tiene_antecedentes_relevantes": False,
            "total_casos": 0,
            "casos": []
        }

    # Cada caso en la web de fiscalía está dentro de un div con clase general
    bloques = soup.find_all("div", class_="general")
    casos_relevantes = []

    for bloque in bloques:
        # Dentro de cada bloque hay varias tablas
        tablas = bloque.find_all("table", recursive=False)
        if len(tablas) < 2:
            continue

        #  tabla 1 extraer metadatos del caso  número de denuncia, delito, fecha
        tabla_caso = tablas[0]
        thead = tabla_caso.find("thead")
        ndd = "" 
        if thead:
            th = thead.find("th")
            if th:
                # Usa regex para buscar el número después de 'Nro.'
                match = re.search(r"Nro\.\s*(\S+)", limpiar_texto(th.get_text()))
                ndd = match.group(1) if match else ""

        datos_caso = {}
        # buscar etiquetas  delito o fecha
        for fila in tabla_caso.find_all("tr"):
            celdas = fila.find_all("td")
            for i, celda in enumerate(celdas):
                texto = limpiar_texto(celda.get_text())
                if texto == "LUGAR" and i + 1 < len(celdas):
                    datos_caso["lugar"] = limpiar_texto(celdas[i + 1].get_text())
                elif texto == "FECHA" and i + 1 < len(celdas):
                    datos_caso["fecha"] = estandarizar_fecha(celdas[i + 1].get_text())
                elif texto == "DELITO:" and i + 1 < len(celdas):
                    delito_raw = limpiar_texto(celdas[i + 1].get_text())
                    datos_caso["delito"] = re.sub(r"\(\d+\)$", "", delito_raw).strip()
                elif texto == "ESTADO:" and i + 1 < len(celdas):
                    datos_caso["estado_proceso"] = limpiar_texto(celdas[i + 1].get_text())

        # Extraer quiénes están involucrados
        tabla_sujetos = tablas[1]
        for fila in tabla_sujetos.find_all("tr"):
            celdas = fila.find_all("td")
            if len(celdas) < 3:
                continue
            cedula_fila = limpiar_texto(celdas[0].get_text())
            nombre_fila = limpiar_texto(celdas[1].get_text())
            estado_fila = limpiar_texto(celdas[2].get_text()).upper()

            # cédula coincide y si el rol es uno de los relevantes
            if cedula_fila == cedula and estado_fila in ESTADOS_RELEVANTES:
                casos_relevantes.append({
                    "ndd": ndd,
                    "lugar": datos_caso.get("lugar", ""),
                    "fecha": datos_caso.get("fecha", ""),
                    "delito": datos_caso.get("delito", ""),
                    "estado_proceso": datos_caso.get("estado_proceso", ""),
                    "estado_en_caso": estado_fila,
                    "nombre_completo": nombre_fila
                })

    # Retorna el resumen final
    return {
        "cedula": cedula,
        "tiene_antecedentes_relevantes": len(casos_relevantes) > 0,
        "total_casos": len(casos_relevantes),
        "casos": casos_relevantes
    }



def consultar_fiscalia(cedula: str, timeout: int = 15, reintentos: int = 3) -> str:
    """Gestiona la petición web y maneja posibles errores de conexión."""
    cedula = cedula.strip()
    businfo = construir_businfo(cedula) 
    url = f"{BASE_URL}{ENDPOINT}"
    params = {"businfo": businfo}

    ultimo_error = None
    for intento in range(1, reintentos + 1):
        try:
            response = requests.get(
                url,
                headers=HEADERS,
                params=params,
                timeout=timeout,
                verify=True 
            )
            response.raise_for_status() 
            response.encoding = "utf-8" 

            #petición exitosa; procesamr el HTML
            resultado = parsear_html(response.text, cedula)
            return json.dumps(resultado, ensure_ascii=False, indent=2)

        except requests.exceptions.Timeout:
            ultimo_error = f"Timeout en intento {intento}/{reintentos}"
            time.sleep(2 * intento) # espera un poco, un poquito más

        except requests.exceptions.ConnectionError as e:
            ultimo_error = f"Error de conexión: {e}"
            time.sleep(2 * intento)

        except requests.exceptions.HTTPError as e:
            # Errores como 403 o 500 no se reintenta
            return json.dumps({
                "cedula": cedula,
                "error": f"HTTP {response.status_code}: {str(e)}",
                "tiene_antecedentes_relevantes": False,
                "total_casos": 0,
                "casos": []
            }, ensure_ascii=False, indent=2)

    return json.dumps({
        "cedula": cedula,
        "error": ultimo_error,
        "tiene_antecedentes_relevantes": False,
        "total_casos": 0,
        "casos": []
    }, ensure_ascii=False, indent=2)



if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python fiscalia_client.py <cedula>")
        sys.exit(1)

    cedula_arg = sys.argv[1]
    resultado = consultar_fiscalia(cedula_arg)
    print(resultado)