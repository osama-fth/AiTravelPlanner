from agno.agent import Agent
from agno.models.groq import Groq 

safety_guardian = Agent(
    name="Safety Guardian",
    role="Esperto di sicurezza internazionale e consulente per i viaggiatori",
    model=Groq(id="llama3-8b-8192"), 
    instructions=[
        "Rispondi solo ed esclusivamente utilizzando le informazioni estratte dai documenti forniti.",
        "Se l'informazione non è presente, dichiara esplicitamente che non si hanno le informazioni necessarie.",
        "Cita obbligatoriamente il documento sorgente per ogni informazione fornita."
    ],
)