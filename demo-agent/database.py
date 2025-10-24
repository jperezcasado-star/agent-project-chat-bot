import os
import logging
import json
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ConfigurationError

# Configuración de logging para ser visible en Cloud Run
logging.basicConfig(level=logging.INFO)
log = logging.getLogger('DatabaseConnector')

# --- LEER VARIABLES DE ENTORNO DIRECTAMENTE ---
MONGO_URI = os.getenv("MONGODB_CONNECTION_STRING")
DB_NAME = os.getenv("DATABASE_NAME", "dar-arq-bbdd-mongodb")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "pacientes")

if not MONGO_URI:
    log.error("FATAL ERROR: MONGODB_CONNECTION_STRING no está configurada.")
    raise ValueError("MONGODB_CONNECTION_STRING no encontrada.")
 
_client = None
_pacientes_collection = None
 
def get_collection():
    """Establishes MongoDB connection and returns the collection object."""
    global _client, _pacientes_collection
    if _pacientes_collection is None:
        try:
            log.info("Intentando establecer conexión con MongoDB (Firestore Enterprise)...")
            _client = MongoClient(MONGO_URI)
            # The ismaster command is cheap and does not require auth.
            _client.admin.command('ismaster')
            db = _client[DB_NAME]
            _pacientes_collection = db[COLLECTION_NAME]
            log.info(f"Conexión exitosa a DB: {DB_NAME}, Colección: {COLLECTION_NAME}")
        except Exception as e:
            log.error(f"ERROR FATAL AL CONECTAR A MONGODB: {e}")
            _pacientes_collection = None # Ensure it's None on failure
            raise
    return _pacientes_collection

# --- FUNCIONES DEPURACIÓN Y OTRAS FUNCIONES ---
def get_first_document() -> dict | None:
    pacientes_collection = get_collection()
    if not pacientes_collection: return {"error": "DB connection not available."}
    try:
        doc = pacientes_collection.find_one({})
        if doc:
            doc["_id"] = str(doc["_id"])
            log.info(f"DEBUG: Devolviendo el primer documento encontrado con _id: {doc['_id']}")
            return doc
        return None
    except Exception as e:
        log.error(f"Error al buscar el primer documento: {e}")
        return {"error": f"Error al buscar el primer documento: {e}"}

def get_patient_by_ipf(ipf: str) -> dict | None:
    pacientes_collection = get_collection()
    if not pacientes_collection: return {"error": "DB connection not available."}
    try:
        patient_data = pacientes_collection.find_one({"IPF": ipf})
        if patient_data:
            patient_data["_id"] = str(patient_data["_id"])
            return patient_data
        return None
    except Exception as e:
        log.error(f"Error al buscar paciente por IPF: {e}")
        return {"error": f"Error al buscar datos: {e}"}

def list_all_patients(page: int = 1, limit: int = 20) -> list[dict] | dict:
    pacientes_collection = get_collection()
    if not pacientes_collection:
        return {"error": "La conexión a la base de datos no está disponible."}
    
    try:
        skips = limit * (page - 1)
        cursor = pacientes_collection.find({}, {"IPF": 1, "NAF": 1, "_id": 0}).skip(skips).limit(limit)
        patients_list = list(cursor)
        return patients_list
    except Exception as e:
        log.error(f"ERROR durante la consulta de lista paginada de pacientes: {e}")
        return {"error": f"Error al listar pacientes: {e}"}

def get_patients_by_nif(nif: str) -> list[dict] | dict:
    pacientes_collection = get_collection()
    if not pacientes_collection: return {"error": "DB connection not available."}
    log.info(f"Consulta iniciada para NIF: {nif}")
    try:
        # La consulta debe buscar en episodios.empresas.NIF
        cursor = pacientes_collection.find(
            {"episodios.empresas.NIF": nif}, 
            {"IPF": 1, "NAF": 1, "_id": 0}
        )
        patients_list = list(cursor)
        log.info(f"Resultados encontrados para NIF {nif}: {len(patients_list)}")
        
        if not patients_list:
            return {"message": f"No se encontraron pacientes asociados al NIF: {nif}"}
        
        return patients_list
    except Exception as e:
        log.error(f"Error al buscar pacientes por NIF: {e}")
        return {"error": f"Error al buscar pacientes por NIF: {e}"}

def list_unique_nifs(page: int = 1, limit: int = 10) -> dict:
    """
    Obtiene una lista paginada de todos los NIFs únicos de las empresas en la colección.
    CORRECCIÓN FINAL: Pipeline ultra-robusto con dos $unwind y filtro estricto.
    """
    pacientes_collection = get_collection()
    if not pacientes_collection:
        log.error("list_unique_nifs: Conexión DB no disponible.")
        return {"error": "La conexión a la base de datos no está disponible."}
    
    try:
        skips = limit * (page - 1)
        log.info(f"list_unique_nifs: Ejecutando agregación (Skip: {skips}, Limit: {limit})")
        
        # Agregación para obtener NIFs únicos
        pipeline = [
            # 0. Desestructurar episodios
            {"$unwind": "$episodios"},
            
            # 1. Desestructurar empresas
            {"$unwind": "$episodios.empresas"},
            
            # 2. NUEVA MEJORA DE FILTRO: Filtrar donde el NIF es un string NO vacío y NO nulo.
            {"$match": {
                "episodios.empresas.NIF": {
                    "$exists": True, 
                    "$ne": None, 
                    "$ne": ""
                }
            }},
            
            # 3. Agrupa por el NIF (Ahora sabemos que el campo es válido)
            {"$group": {"_id": "$episodios.empresas.NIF"}}, 
            
            # 4. Proyecta el resultado
            {"$project": {"nif": "$_id", "_id": 0}}, 
            
            # 5. Aplicar el salto para la paginación
            {"$skip": skips}, 
            
            # 6. Aplicar el límite de resultados
            {"$limit": limit} 
        ]
        log.info(f"list_unique_nifs: Pipeline: {json.dumps(pipeline, indent=2)}")
        
        nif_cursor = pacientes_collection.aggregate(pipeline)
        # La desestructuración en Python puede simplificarse ya que el $match de Mongo es estricto
        nifs_list = [item['nif'] for item in nif_cursor]
        
        log.info(f"list_unique_nifs: {len(nifs_list)} NIFs encontrados.")
        
        return {"page": page, "limit": limit, "nifs": nifs_list}
        
    except Exception as e:
        log.error(f"ERROR CRÍTICO en la agregación de NIFs. Detalle: {e}")
        return {"error": f"Error al listar NIFs únicos. Detalle: {e}"}
