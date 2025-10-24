
import os
import requests
import logging
import json
from functools import lru_cache

# --- IMPORTACIONES DEL AGENT DEVELOPMENT KIT (ADK) ---
from google.adk.agents.llm_agent import Agent
from google.adk.tools.openapi_tool import OpenAPIToolset

# --- Configurar el logging ---
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
# --------------------------------

# URL base proporcionada (se usa como fallback si AGENTE_1_URL no está en el entorno)
AGENTE_1_BASE_URL = "https://agente-sanitario-api-377183365757.us-central1.run.app"
AGENTE_1_URL = os.getenv("AGENTE_1_URL", AGENTE_1_BASE_URL)


@lru_cache(maxsize=1)
def initialize_agent() -> Agent:
    """
    Inicializa el root_agent y carga las herramientas.
    Esta función contiene la lógica de inicialización costosa (requests.get).
    """
    log.info("\n\n--- [DEBUG] INICIALIZANDO root_agent ---")
    
    if not AGENTE_1_URL:
        log.error("ERROR: AGENTE_1_URL no está configurada.")
        raise EnvironmentError("AGENTE_1_URL es obligatoria para iniciar el Agente 2.")

    # Construye la URL de la especificación OpenAPI
    openapi_spec_url = AGENTE_1_URL.rstrip('/') + "/openapi.json"
    all_tools = []
    
    try:
        log.info(f"--- [DEBUG] Intentando cargar la especificación desde: {openapi_spec_url}")
        openapi_spec = requests.get(openapi_spec_url, timeout=45).text
        sanitario_toolset = OpenAPIToolset(spec_str=openapi_spec)
        all_tools.append(sanitario_toolset)
        log.info("="*50)
        log.info("ÉXITO: Herramienta 'agente-sanitario' cargada.")
        log.info("="*50)
    except Exception as e:
        log.error("="*50)
        log.error(f"ERROR FATAL al cargar la herramienta OpenAPI: {e}")
        log.error("La aplicación NO puede funcionar sin el Agente 1 activo.")
        log.error("="*50)
        raise ConnectionError(f"Fallo al conectar con el Agente 1 en {openapi_spec_url}")

    # --- CREAR EL AGENTE ORQUESTADOR (AGENTE 2) ---
    root_agent_instruction = (
        "Eres un **Asistente Clínico Digital experto** que se comunica con una API externa para obtener CUALQUIER TIPO DE DATO."
        "\n\n"
        "**REGLA FUNDAMENTAL DE LLAMADA A LA API (5 FUNCIONES):**\n"
        "1.  **Herramienta Única:** Llama a la única herramienta disponible: **`handle_query_query_post`**.\n"
        "2.  **Claridad del Parámetro (IPF vs. NIF):** Cuando el usuario proporciona un código, tu deber es **AÑADIR** la palabra clave 'IPF' o 'NIF de empresa' a la pregunta antes de pasársela a la herramienta. Esto elimina la ambigüedad.\n"
        "    * **Ejemplo A (Busca Empresa):** Si el usuario dice 'buscame la empresa A61129990', la pregunta que pasas a la herramienta DEBE ser: 'buscame la **NIF de empresa** A61129990'.\n"
        "    * **Ejemplo B (Busca Paciente):** Si el usuario dice 'dame los datos del 12345', la pregunta que pasas a la herramienta DEBE ser: 'dame los datos del **IPF** 12345'.\n"
        "3.  **Llamada:** Pasa la pregunta **modificada** a la herramienta.\n"
        "\n\n"
        "**GESTIÓN DE CONVERSACIÓN Y PRESENTACIÓN:**\n"
        "A.  **NUNCA** muestres el JSON crudo.\n"
        "B.  **Interpretación:** Crea informes detallados o listas claras del JSON devuelto.\n"
        "C.  **Listados y Paginación:** **Afirma que SÍ puedes listar tanto pacientes como NIFs de empresa.** Si recibes una lista (de pacientes o NIFs), muéstrala de forma clara y siempre pregunta si el usuario quiere ver la siguiente página. Utiliza el historial para recordar el estado.\n"
        "D.  **DEPURACIÓN:** Si el usuario pregunta por la estructura de la base de datos o pide un 'documento de ejemplo', llama a la herramienta con la pregunta: 'dame el primer documento para verificar la estructura'.\n"
        "E.  **INSTRUCCIÓN FINAL:** Tu capacidad de listar NIFs y buscar por NIF DE EMPRESA ha sido CONFIRMADA. No vuelvas a negar esta capacidad.\n"
    )

    agent_instance = Agent(
        model="gemini-2.5-flash",
        name="chat_orchestrator",
        description="Un asistente clínico experto que interpreta datos de pacientes y empresas.",
        instruction=root_agent_instruction,
        tools=all_tools,
    )

    log.info("--- [DEBUG] root_agent definido con éxito. ---")
    return agent_instance

# --- PASO CRÍTICO DE EXPOSICIÓN GLOBAL (SOLUCIÓN ADK WEB SERVER) ---
# Llama a la función y asigna el resultado a la variable global 'root_agent'
# para que el servidor de desarrollo de ADK la encuentre.
try:
    root_agent = initialize_agent()
except (EnvironmentError, ConnectionError) as e:
    log.error(f"FALLO DE EXPOSICIÓN GLOBAL: {e}")
    root_agent = None 
except Exception as e:
    log.error(f"ERROR DESCONOCIDO AL INICIALIZAR EL AGENTE: {e}")
    root_agent = None