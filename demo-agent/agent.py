import os
import json
from dotenv import load_dotenv
import vertexai
from vertexai.generative_models import (
    GenerativeModel, Tool, Part, FunctionDeclaration, Content
)
# --- Importamos AMBAS funciones de la base de datos ---
# Importamos la nueva función de depuración: get_first_document
from database import get_patient_by_ipf, list_all_patients, get_patients_by_nif, list_unique_nifs, get_first_document

# --- 1. Cargar configuración y Inicializar Vertex AI ---
load_dotenv()
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION")
if not PROJECT_ID or not LOCATION:
    raise EnvironmentError("Faltan las variables de entorno GOOGLE_CLOUD_PROJECT o GOOGLE_CLOUD_LOCATION.")
vertexai.init(project=PROJECT_ID, location=LOCATION)


# --- 2. DEFINICIÓN DE HERRAMIENTAS ACTUALIZADA ---

# Herramienta 1: Buscar paciente individual
buscar_paciente_tool = FunctionDeclaration(
    name="buscar_informacion_paciente",
    description="Busca los datos de UN SOLO paciente usando su IPF. Devuelve todos los datos del expediente.",
    parameters={
        "type": "object",
        "properties": {"ipf": {"type": "string", "description": "El IPF del paciente."}},
        "required": ["ipf"]
    },
)

# Herramienta 2: Listar pacientes con paginación
listar_pacientes_tool = FunctionDeclaration(
    name="listar_pacientes_disponibles",
    description="Obtiene una lista paginada de todos los pacientes disponibles en el sistema. Es útil si el usuario pide ver el listado de pacientes. Devuelve IPF y NAF.",
    parameters={
        "type": "object",
        "properties": {
            "page": {
                "type": "integer",
                "description": "El número de página que se desea obtener. Por defecto es 1."
            },
            "limit": {
                "type": "integer",
                "description": "El número de pacientes por página. Por defecto es 20."
            }
        }
    },
)

# Herramienta 3: Buscar pacientes por NIF de Empresa
buscar_pacientes_nif_tool = FunctionDeclaration(
    name="buscar_pacientes_por_nif",
    description="Busca todos los pacientes que están asociados a una empresa específica usando su NIF.",
    parameters={
        "type": "object",
        "properties": {"nif": {"type": "string", "description": "El NIF de la empresa."}},
        "required": ["nif"]
    },
)

# Herramienta 4: Listar NIFs de Empresas
listar_nifs_tool = FunctionDeclaration(
    name="listar_nifs_disponibles",
    description="Obtiene una lista paginada de todos los NIFs de empresas únicos encontrados en el sistema. Es útil si el usuario pide el listado de empresas.",
    parameters={
        "type": "object",
        "properties": {
            "page": {
                "type": "integer",
                "description": "El número de página que se desea obtener. Por defecto es 1."
            },
            "limit": {
                "type": "integer",
                "description": "El número de NIFs por página. Por defecto es 10."
            }
        }
    },
)

# Herramienta 5: DEBUG - Ver el primer documento (NUEVA)
ver_datos_ejemplo_tool = FunctionDeclaration(
    name="ver_datos_ejemplo",
    description="Herramienta de depuración. Recupera el primer documento de paciente completo de la base de datos sin filtros. Útil para verificar la estructura de la base de datos (campos, subdocumentos, etc.).",
    parameters={"type": "object", "properties": {}},
)


# Agrupamos todas las herramientas
tool_config = Tool(
    function_declarations=[
        buscar_paciente_tool, 
        listar_pacientes_tool, 
        buscar_pacientes_nif_tool, 
        listar_nifs_tool,
        ver_datos_ejemplo_tool # Añadida
    ],
)

# Mapeamos los nombres a las funciones de Python
available_tools = {
    "buscar_informacion_paciente": get_patient_by_ipf,
    "listar_pacientes_disponibles": list_all_patients,
    "buscar_pacientes_por_nif": get_patients_by_nif,
    "listar_nifs_disponibles": list_unique_nifs,
    "ver_datos_ejemplo": get_first_document # Añadida
}

# --- 3. PROMPT DEL AGENTE 1 (SIMPLIFICADO) ---
SYSTEM_PROMPT = """
Eres un bot de recuperación de datos. Tu única función es llamar a la herramienta correcta y devolver el JSON completo que te da la herramienta, sin añadir NADA más. Si te piden revisar la estructura, usa 'ver_datos_ejemplo'.
"""

# --- 4. Inicialización del Modelo ---
GEMINI_VERSION = os.getenv("GEMINI_VERSION", "gemini-1.5-flash")
model = GenerativeModel(GEMINI_VERSION, system_instruction=SYSTEM_PROMPT)

# --- 5. FUNCIÓN 'run_agent_query' (Optimizada) ---
def run_agent_query(user_query: str) -> str:
    print(f"\n[Agente - Experto] Recibida consulta: '{user_query}'")
    try:
        response = model.generate_content(user_query, tools=[tool_config])
        response_part = response.candidates[0].content.parts[0]

        if not response_part.function_call:
            return response_part.text

        function_call = response_part.function_call
        function_name = function_call.name

        if function_name not in available_tools:
            return f'{{"error": "Herramienta no válida: {function_name}"}}'

        function_to_call = available_tools[function_name]
        tool_args = {key: value for key, value in function_call.args.items()}
        print(f"[Agente - Experto] Llamando a: {function_name}({tool_args})")

        # EJECUCIÓN DIRECTA DE LA HERRAMIENTA
        tool_response = function_to_call(**tool_args)
        
        if tool_response is None:
            # Manejo de paciente no encontrado
            if function_name == "buscar_informacion_paciente":
                 tool_response = {"error": f"No se encontró el paciente con IPF: {tool_args.get('ipf', 'N/A')}"}
            elif function_name == "ver_datos_ejemplo":
                 tool_response = {"error": "La colección está vacía. No se pudo recuperar ningún documento."}
            else:
                 tool_response = {"error": "El recurso solicitado no fue encontrado."}
        
        # Convertimos la respuesta de la herramienta (lista o dict) a un string JSON
        json_tool_response = json.dumps(tool_response, ensure_ascii=False)
        
        print(f"[Agente - Experto] Devolviendo JSON directo: {json_tool_response[:150]}...")
        
        # DEVOLVER DIRECTAMENTE EL JSON, EVITANDO LA SEGUNDA LLAMADA A GEMINI
        return json_tool_response

    except Exception as e:
        print(f"[Agente - Experto] Error inesperado: {e}")
        # Los errores de Gemini (como permisos 403 o modelo no encontrado 404) llegan aquí
        return f'{{"error": "Error interno del servidor: {e}"}}'