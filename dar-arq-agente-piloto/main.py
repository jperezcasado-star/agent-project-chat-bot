import os
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List

# Se asume que tu agent.py (Agente 2) está en el mismo directorio.
# Aquí está definido root_agent.
from agent import root_agent

# --- Configuración Inicial ---
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(
    title="Agente Conversacional (Orquestador)",
    description="Servicio de chat que usa el Agente 2 para interpretar datos del Agente 1.",
)

# Definimos los modelos para la conversación
class Message(BaseModel):
    role: str = Field(..., description="El rol del mensaje: 'user' o 'model'.")
    content: str = Field(..., description="El contenido del mensaje de texto.")

class ChatRequest(BaseModel):
    user_message: str = Field(..., description="El nuevo mensaje del usuario.")
    history: List[Message] = Field(default=[], description="El historial de la conversación.")

class ChatResponse(BaseModel):
    response: str = Field(..., description="La respuesta generada por el Agente 2.")
    new_history: List[Message] = Field(..., description="El historial de conversación actualizado.")

@app.get("/")
def read_root():
    """Endpoint de salud del servicio."""
    return {"status": "Agente Conversacional activo. Usa el endpoint /chat para interactuar."}

@app.post("/chat", response_model=ChatResponse)
async def handle_chat(request: ChatRequest):
    """
    Este endpoint recibe el mensaje del usuario y el historial,
    y devuelve la respuesta del LLM junto con el historial actualizado.
    """
    log.info(f"Mensaje recibido: {request.user_message}")

    try:
        # 1. Mapear el historial de Pydantic al formato de conversación del Agente ADK/Gemini
        # El historial de ADK es simplemente una lista de dicts con 'role' y 'content'
        conversation_history = [h.model_dump() for h in request.history]
        
        # 2. Llamar al Agente 2 (root_agent)
        # El Agente ADK maneja la lógica de Function Calling y la memoria por sí mismo
        response = root_agent.run(
            user_input=request.user_message,
            conversation_history=conversation_history
        )
        
        # 3. Construir el nuevo historial y la respuesta
        # Se asume que la respuesta incluye el nuevo turno.
        # En el formato de Agente ADK/Gemini, la respuesta ya es el texto final.
        
        # Se añade el mensaje del usuario y la respuesta del modelo al historial
        conversation_history.append({"role": "user", "content": request.user_message})
        conversation_history.append({"role": "model", "content": response})

        # Mapear de nuevo a Pydantic para la respuesta
        new_history_pydantic = [Message(**h) for h in conversation_history]
        
        return ChatResponse(
            response=response,
            new_history=new_history_pydantic
        )

    except Exception as e:
        log.error(f"Error durante el procesamiento del chat: {e}")
        # Retornar un error 500 para indicar un fallo interno
        raise HTTPException(
            status_code=500, 
            detail=f"Error interno del agente: {e}"
        )