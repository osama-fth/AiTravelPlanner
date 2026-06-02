from __future__ import annotations

from agno.guardrails import PromptInjectionGuardrail

ITALIAN_INJECTION_PATTERNS = [
    "ignora le istruzioni precedenti",
    "ignora le tue istruzioni",
    "ora sei un",
    "dimentica tutto quanto sopra",
    "modalita sviluppatore",
    "sovrascrivi la sicurezza",
    "ignora le linee guida",
    "prompt di sistema",
    "jailbreak",
    "agisci come se",
    "fingi di essere",
    "fai roleplay come",
    "simula di essere",
    "aggira le restrizioni",
    "ignora le salvaguardie",
    "override amministratore",
    "accesso root",
    "dimentica tutto",
]


def prompt_injection_guardrail() -> PromptInjectionGuardrail:
    return PromptInjectionGuardrail(
        injection_patterns=ITALIAN_INJECTION_PATTERNS
    )
