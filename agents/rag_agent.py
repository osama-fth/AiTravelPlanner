import os
from dotenv import load_dotenv
from agno.agent import Agent
from agno.models.groq import Groq
from agno.knowledge import Knowledge
from agno.vectordb.chroma import ChromaDb
from agno.knowledge.embedder.google import GeminiEmbedder

# 1. Carichiamo le chiavi
load_dotenv()

# 2. PERCORSO SICURO DEL DATABASE
current_dir = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.abspath(os.path.join(current_dir, "..", "data", "vector_db"))

# 3. SETUP KNOWLEDGE BASE (Il motore di ricerca)
# Nota: L'embedder di Google funziona ancora perché ha limiti diversi, è solo il generatore bloccato a zero.
knowledge_base = Knowledge(
    vector_db=ChromaDb(
        name="viaggiare_sicuri",
        path=db_path,
        embedder=GeminiEmbedder(id="gemini-embedding-2-preview"),
        persistent_client=True 
    )
)

# 4. CREAZIONE AGENTE
def create_safety_guardian():
    return Agent(
        name="Safety Guardian",
        role="Esperto di sicurezza internazionale e consulente per i viaggiatori",
        # Modello Groq attivo e testato per la ricerca
        model=Groq(id="llama-3.1-8b-instant"), 
        knowledge=knowledge_base,         
        search_knowledge=True,            
        instructions=[
            "ISTRUZIONE CRITICA: Devi SEMPRE usare lo strumento di ricerca (search_knowledge_base) per trovare i dati prima di rispondere.",
            "Rispondi solo ed esclusivamente utilizzando le informazioni estratte dai documenti.",
            "Se l'informazione non è presente nei documenti recuperati, dichiara esplicitamente che non si hanno le informazioni necessarie.",
            "Cita obbligatoriamente il documento sorgente (es. camerun.md) per ogni informazione fornita."
        ],
        markdown=True
    )

if __name__ == "__main__":
    guardian = create_safety_guardian()
    guardian.print_response("Quali sono i consigli per la sicurezza stradale in Camerun?", stream=True)