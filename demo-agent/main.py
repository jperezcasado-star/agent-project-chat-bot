from fastapi import FastAPI
from pydantic import BaseModel
from agent import run_agent_query # Importamos la función principal del agente

# --- ¡LA CORRECCIÓN ESTÁ AQUÍ! ---
# Define la URL pública de tu servicio de Cloud Run
server_url = "https://agente-sanitario-api-377183365757.us-central1.run.app"

app = FastAPI(
    title="Agente de Consultas Sanitarias",
    description="Interfaz web para interrogar la base de datos de pacientes (Firestore/MongoDB) con Vertex AI.",
    servers=[
        {
            "url": server_url,
            "description": "Servidor de producción en Cloud Run"
        }
    ]
)
# --- FIN DE LA CORRECCIÓN ---


# Definimos los modelos de datos para la request y la response
class QueryRequest(BaseModel):
    question: str

class QueryResponse(BaseModel):
    answer: str

@app.get("/")
def read_root():
    return {"status": "Agente sanitario activo. Usa el endpoint /query para preguntar."}

@app.post("/query", response_model=QueryResponse)
async def handle_query(request: QueryRequest):
    """
    Este endpoint recibe la pregunta del usuario, la pasa al agente
    y devuelve la explicación generada por el LLM.
    """
    
    # Llama a la lógica del agente de Vertex AI
    explanation = run_agent_query(request.question)
    
    return QueryResponse(answer=explanation)