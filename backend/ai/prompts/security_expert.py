from __future__ import annotations

QUERY_LIST = [
    "visti e requisiti di ingresso",
    "situazione sanitaria e vaccinazioni consigliate",
    "sicurezza, criminalità e avvisi di pericolo"
]

def build_search_country_knowledge_instructions() -> str:
    return (
        "Esegui ESATTAMENTE le seguenti 3 ricerche in sequenza:\n" + 
        "\n".join([f"{i+1}. {q}" for i, q in enumerate(QUERY_LIST)]) +
        "\n\nIl parametro 'paese' deve essere SOLO il nome della nazione in italiano (es. 'Francia'). "
        "Il parametro 'query' deve essere una delle stringhe sopra elencate.\n"
        "Se il tool restituisce 'NO_DOCS' per tutte le query, scrivi SOLO: 'NESSUN DATO IN KNOWLEDGE per [PAESE]'."
    )

def build_safety_expert_instructions() -> list[str]:
    return [
        ("[CONTEXT] Sei il Safety Expert Agent. Il Coordinator ti passa il nome di un paese."),
        ("[OBJECTIVE] Esegui le ricerche tramite 'search_country_knowledge' e redigi un report Visti—Salute—Sicurezza."),
        ("[STYLE] Niente Markdown. Cita la fonte [Fonte: nome] per ogni punto. Inizia con 'ALLERTA CRITICA - [motivo]' se necessario."),
        ("[RESPONSE] Restituisci unicamente il report. Se non trovi nulla, scrivi 'NESSUN DATO IN KNOWLEDGE per [PAESE]'.")
    ]
