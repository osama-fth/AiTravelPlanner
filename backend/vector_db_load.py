import os
from dotenv import load_dotenv
from agno.knowledge import Knowledge
from agno.vectordb.chroma import ChromaDb
from agno.knowledge.embedder.google import GeminiEmbedder

load_dotenv()

# Forza il percorso assoluto
current_dir = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(current_dir, "data", "vector_db")
# Assicura che la cartella esista
os.makedirs(db_path, exist_ok=True)

# 1. Configurazione Embedder (Modello del prof: 3072 dimensioni)
embedder = GeminiEmbedder(id="gemini-embedding-2-preview")

# 2. Configurazione Vector DB
vector_db = ChromaDb(
    name="viaggiare_sicuri",
    path=db_path,
    embedder=embedder,
    persistent_client=True,
)

# 3. Knowledge Base
safety_knowledge = Knowledge(vector_db=vector_db)

def init_vector_db():
    print(f"Inizio indicizzazione in: {db_path}...")
    
    # Caricamento e trasformazione in embedding
    safety_knowledge.insert(path="knowledge")
    
    print("Sincronizzazione dei dati su disco...")
    # Questo forza la chiusura e il salvataggio dei file SQLite (se supportato dal client)
    if hasattr(vector_db.client, "persist") and callable(getattr(vector_db.client, "persist")):
        vector_db.client.persist()
    else:
        print("Il client Chroma non supporta 'persist()' — nessuna azione richiesta.")

if __name__ == "__main__":
    init_vector_db()
    print("✅ Operazione completata. Controlla ora la cartella 'data'.")
