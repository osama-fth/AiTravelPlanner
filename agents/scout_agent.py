"""
Scout Agent — Booking & Service Scout
=======================================
Modulo Dev 2: API & Tooling per AiTravelPlanner.

Fornisce:
- Tool custom Open-Meteo per geocoding e previsioni meteo combinato
- Cerca voli, hotel e informazioni via DuckDuckGo (Agno nativo)
- Agent Agno configurato con LLM Llama 3.1 via Groq
- Genera output strutturato per il Coordinator Agent
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from typing import Any, Optional

import requests
from agno.agent import Agent
from agno.models.groq import Groq
from agno.tools import tool
from agno.tools.duckduckgo import DuckDuckGoTools

# ---------------------------------------------------------------------------
# Logging & Costanti
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

OPENCAGE_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"
MAX_FORECAST_DAYS: int = 16

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
ITALIAN_CITY_MAP: dict[str, str] = {
    "roma": "Rome", "milano": "Milan", "napoli": "Naples", "torino": "Turin",
    "firenze": "Florence", "venezia": "Venice", "bologna": "Bologna",
    "parigi": "Paris", "nizza": "Nice", "lione": "Lyon",
    "barcellona": "Barcelona", "madrid": "Madrid",
    "berlino": "Berlin", "monaco": "Munich",
    "londra": "London", "amsterdam": "Amsterdam", "vienna": "Vienna",
    # ... aggiungi altre se necessario ...
}

def _normalize_city_name(city: str) -> str:
    normalized = ITALIAN_CITY_MAP.get(city.strip().lower())
    if normalized:
        logger.info(f"🔄 Normalizzato: '{city}' → '{normalized}'")
        return normalized
    return city.strip()

def _validate_forecast_dates(start_date: str, end_date: str) -> str | None:
    today = date.today()
    max_date = today + timedelta(days=MAX_FORECAST_DAYS)

    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        return "Formato data non valido. Usa YYYY-MM-DD."

    if start > end:
        return "La data di inizio non può essere dopo la data di fine."
    if start < today:
        return f"Data passata. Oggi è {today.isoformat()}."
    if start > max_date:
        return f"Data troppo futura. Limite: {max_date.isoformat()}."

    return None

# ---------------------------------------------------------------------------
# Tool Custom: Meteo e Geocoding Combinato
# ---------------------------------------------------------------------------
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Ottiene coordinate e previsioni meteo per una città in un'unica chiamata.

    Args:
        city: Nome della città (es. "Rome", "Paris").
        start_date: Data di inizio (YYYY-MM-DD).
        end_date: Data di fine (YYYY-MM-DD).

    Returns:
        Stringa JSON con coordinate e previsioni meteo complete o messaggi di errore.
    """
    logger.info(f"🏙️  Richiesta meteo combinata per: {city}")

    normalized_city = _normalize_city_name(city)
    date_error = _validate_forecast_dates(start_date, end_date)
    if date_error:
        return json.dumps({"error": True, "message": date_error})

    # 1. Geocoding
    try:
        resp = requests.get(
            OPENCAGE_API,
            params={"name": normalized_city, "count": 1, "language": "en", "format": "json"},
            timeout=10,
        )
        resp.raise_for_status()
        geo_data = resp.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore geocoding: {e}")
        return json.dumps({"error": True, "message": f"Geocoding fallito: {e}"})

    if not geo_data.get("results"):
        return json.dumps({"error": True, "message": f"Città '{city}' non trovata."})

    result = geo_data["results"][0]
    lat, lon, tz = result["latitude"], result["longitude"], result.get("timezone", "auto")

    # 2. Previsioni Meteo
    try:
        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": tz if tz != "auto" else "Europe/London",
        }
        resp = requests.get(FORECAST_API, params=params, timeout=10)
        resp.raise_for_status()
        wx_data = resp.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore meteo: {e}")
        return json.dumps({"error": True, "message": f"Meteo non disponibile: {e}"})

    if "daily" not in wx_data:
        return json.dumps({"error": True, "message": "Nessun dato meteo disponibile."})

    # 3. Assemblaggio JSON
    daily = wx_data["daily"]
    days = [
        {
            "date": daily["time"][i],
            "temp_max_c": daily["temperature_2m_max"][i],
            "temp_min_c": daily["temperature_2m_min"][i],
            "precipitation_mm": daily["precipitation_sum"][i],
        }
        for i in range(len(daily["time"]))
    ]

    return json.dumps({
        "city": result.get("name", city),
        "latitude": lat,
        "longitude": lon,
        "weather_forecast": days,
    })

# ---------------------------------------------------------------------------
# Factory: Creazione Scout Agent
# ---------------------------------------------------------------------------
def create_scout_agent(
    groq_api_key: Optional[str] = None,
    model_id: str = "llama-4-scout-17b", # Aggiornato con l'ID corretto di Groq
    debug_mode: bool = False,
) -> Agent:
    """
    Crea l'istanza dello Scout Agent pronta per essere inclusa nel team.
    """
    ddg_tools = DuckDuckGoTools(
        enable_search=True,
        enable_news=False,
        fixed_max_results=5,
        timeout=15,
    )

    scout = Agent(
        name="Booking & Service Scout",
        model=Groq(id=model_id, api_key=groq_api_key),
        tools=[ddg_tools, get_city_weather],
        role="Agente operativo per la ricerca web di voli/hotel e recupero dati meteo reali.",
        description="Fornisce dati concreti da internet per organizzare i viaggi.",
        instructions=[
            "Sei un sub-agente. Il tuo output sarà letto dal Coordinator Agent.",
            "Quando ti vengono richieste più informazioni (es. voli e meteo), usa i tool in parallelo nello stesso turno.",
            "1. VOLI: Usa web_search con 'flights from [città] to [città] [data] price'. Restituisci una chiara tabella Markdown con Compagnia, Partenza, Arrivo, Prezzo, e Link alla Fonte.",
            "2. HOTEL: Usa web_search con 'hotels in [città] [data] price'. Restituisci una tabella Markdown con Hotel, Prezzo/notte, Valutazione, e Link alla Fonte.",
            "3. METEO: Usa ESCLUSIVAMENTE il tool 'get_city_weather'. Non cercare il meteo su DuckDuckGo. Restituisci i dati in una tabella.",
            "4. Fornisci sempre i link completi alle fonti da cui hai estratto le informazioni sui voli e sugli hotel.",
            "Sii conciso. Non aggiungere convenevoli, restituisci solo i dati strutturati richiesti."
        ],
        tool_choice="auto",
        tool_call_limit=5,
        markdown=True,
        debug_mode=debug_mode,
    )

    logger.info("🦅 Scout Agent creato e pronto all'uso")
    return scout
