'''
    Guardrail detection PII.
'''

from __future__ import annotations

from typing import Dict, Pattern

import re

from agno.guardrails import PIIDetectionGuardrail

DEFAULT_CUSTOM_PATTERNS: Dict[str, Pattern[str]] = {
    "Codice Fiscale": re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.IGNORECASE),
    "Partita IVA": re.compile(r"\b\d{11}\b"),
    "IBAN Intl": re.compile(
        r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){3,7}[A-Z0-9]{0,4}\b",
        re.IGNORECASE,
    ),
}


def pii_guardrail() -> PIIDetectionGuardrail:
    return PIIDetectionGuardrail(
        mask_pii=False,
        enable_ssn_check=True,
        enable_credit_card_check=True,
        enable_email_check=False,
        enable_phone_check=True,
        custom_patterns=DEFAULT_CUSTOM_PATTERNS,
    )
