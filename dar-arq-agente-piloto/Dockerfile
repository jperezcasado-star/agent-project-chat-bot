# Usa una imagen base de Python
FROM python:3.11-slim

# Establece el directorio de trabajo
WORKDIR /app

# Copia e instala las dependencias (asume que has actualizado requirements.txt con google-adk)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia el código del Agente 2 (incluyendo el agent.py y el nuevo main_agent2.py)
COPY . .

# Expone el puerto que Cloud Run espera
ENV PORT 8080

# Comando para iniciar el servidor, apuntando al nuevo archivo main_agent2
CMD ["gunicorn", "-w", "1", "-k", "uvicorn.workers.UvicornWorker", "main_agent2:app", "--bind", "0.0.0.0:8080"]