"""
Classificazione e umanizzazione dei messaggi tecnici/guardrail.
"""

from __future__ import annotations

from typing import Literal

MessageStatus = Literal["ok", "blocked", "error"]


# ---------------------------------------------------------------------------
# Pattern noti dei guardrail Agno 
# ---------------------------------------------------------------------------
GUARDRAIL_PATTERNS: dict[str, tuple[list[str], str]] = {
    "prompt_injection": (
        ["jailbreak", "prompt injection"],
        (
            "La richiesta è stata bloccata: jailbreak o prompt injection rilevati. "
            "Riformula la domanda."
        ),
    ),
    "pii": (
        ["pii detected", "personal identifiable", "sensitive information"],
        (
            "La richiesta è stata bloccata: contiene dati personali sensibili "
            "(es. codice fiscale, IBAN, numero di telefono). Rimuovili e riprova."
        ),
    ),
}


TECH_ERROR_PATTERNS: dict[str, str] = {
    "429": "Hai inviato troppe richieste. Riprova tra poco.",
    "resource_exhausted": "Hai inviato troppe richieste. Riprova tra poco.",
    "503": "Il servizio è momentaneamente non disponibile. Riprova più tardi.",
    "unavailable": "Il servizio è momentaneamente non disponibile. Riprova più tardi.",
    "500": "Errore interno del provider AI. Riprova tra poco.",
    " internal ": "Errore interno del provider AI. Riprova tra poco.",
}


GENERIC_ERROR = "Si è verificato un errore. Riprova tra poco."


def classify_run_content(content: str) -> tuple[str, MessageStatus]:
    """
    Classifica un content "grezzo" e lo restituisce umanizzato con il relativo status.

    - 'blocked' -> messaggio di un guardrail Agno (jailbreak, PII, moderation)
    - 'error'   -> errore tecnico noto (429/503/500/...)
    - 'ok'      -> non riconosciuto come errore: viene restituito invariato
    """
    if not content:
        return GENERIC_ERROR, "error"

    text_lower = content.lower()

    # 1) Guardrail Agno
    for _, (keywords, human_msg) in GUARDRAIL_PATTERNS.items():
        if any(k in text_lower for k in keywords):
            return human_msg, "blocked"

    # 2) Errori tecnici noti
    for key, human_msg in TECH_ERROR_PATTERNS.items():
        if key in text_lower:
            return human_msg, "error"

    # 3) Fallback generico
    return GENERIC_ERROR, "error"


def looks_like_guardrail(content: str) -> bool:
    """Helper per get_chat_history: True se il content sembra un messaggio guardrail."""
    if not content:
        return False
    text_lower = content.lower()
    for _, (keywords, _) in GUARDRAIL_PATTERNS.items():
        if any(k in text_lower for k in keywords):
            return True
    return False