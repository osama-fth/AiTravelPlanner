from __future__ import annotations

from typing import Dict, Optional, Pattern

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


def pii_guardrail(
    mask_pii: bool = False,
    enable_ssn_check: bool = True,
    enable_credit_card_check: bool = True,
    enable_email_check: bool = False,
    enable_phone_check: bool = True,
    custom_patterns: Optional[Dict[str, Pattern[str]]] = None,
) -> PIIDetectionGuardrail:
    patterns = DEFAULT_CUSTOM_PATTERNS.copy()
    if custom_patterns:
        patterns.update(custom_patterns)
    return PIIDetectionGuardrail(
        mask_pii=mask_pii,
        enable_ssn_check=enable_ssn_check,
        enable_credit_card_check=enable_credit_card_check,
        enable_email_check=enable_email_check,
        enable_phone_check=enable_phone_check,
        custom_patterns=patterns,
    )
