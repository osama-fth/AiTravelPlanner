"""
Scout Agent — Booking & Service Scout
=======================================
Modulo Dev 2: API & Tooling per AiTravelPlanner.

Architettura tool:
  - search_flights     → DuckDuckGo (query strutturata, parametri espliciti)
  - search_hotels      → DuckDuckGo (query strutturata, parametri espliciti)
  - get_city_weather   → Open-Meteo Geocoding + Forecast API
"""

from __future__ import annotations

import json
import logging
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

# ---------------------------------------------------------------------------
# Tool: Ricerca Voli
# ---------------------------------------------------------------------------
@tool(name="search_flights", show_result=True)
def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str = "",
    passengers: int = 1,
) -> str:
    """
    Cerca voli reali su DuckDuckGo per una rotta e date specifiche.

    Args:
        origin:         Città o aeroporto di partenza (es. "Milan").
        destination:    Città o aeroporto di destinazione (es. "Bahamas").
        departure_date: Data di partenza in formato leggibile (es. "June 2026" o "2026-06-15").
        return_date:    Data di ritorno (opzionale). Lascia vuota per solo andata.
        passengers:     Numero di passeggeri (default 1).

    Returns:
        JSON con i risultati testuali trovati da DuckDuckGo.
    """
    trip_type = "round trip" if return_date else "one way"
    pax = f"{passengers} passenger{'s' if passengers > 1 else ''}"

    if return_date:
        query = (
            f"flights {origin} to {destination} "
            f"{departure_date} return {return_date} "
            f"{pax} {trip_type} price"
        )
    else:
        query = (
            f"flights {origin} to {destination} "
            f"{departure_date} {pax} price"
        )

    logger.debug("search_flights DDG query: %s", query)

    try:
        ddg = DuckDuckGoTools(enable_search=True, enable_news=False, fixed_max_results=10, timeout=15)
        # DuckDuckGoTools espone il metodo duckduckgo_search direttamente
        raw = ddg.duckduckgo_search(query=query)
        results = raw if isinstance(raw, list) else [{"snippet": str(raw)}]
    except Exception as e:
        return json.dumps({"error": True, "message": f"Ricerca voli fallita: {e}"})

    return json.dumps({
        "search_type": "flights",
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "return_date": return_date or None,
        "passengers": passengers,
        "results": results,
    })


# ---------------------------------------------------------------------------
# Tool: Ricerca Hotel
# ---------------------------------------------------------------------------
@tool(name="search_hotels", show_result=True)
def search_hotels(
    destination: str,
    check_in: str,
    check_out: str,
    guests: int = 2,
    stars: int = 0,
    keywords: str = "",
) -> str:
    """
    Cerca hotel reali su DuckDuckGo per una destinazione e date specifiche.

    Args:
        destination: Città o area dove soggiornare (es. "Nassau Bahamas").
        check_in:    Data di check-in in formato leggibile (es. "June 15 2026").
        check_out:   Data di check-out in formato leggibile (es. "June 22 2026").
        guests:      Numero di ospiti (default 2).
        stars:       Numero minimo di stelle (0 = qualsiasi, max 5).
        keywords:    Parole chiave aggiuntive (es. "beachfront", "family", "luxury").

    Returns:
        JSON con i risultati testuali trovati da DuckDuckGo.
    """
    star_filter = f"{stars} star" if stars > 0 else ""
    kw = keywords.strip()

    query_parts = filter(None, [
        star_filter,
        "hotel",
        destination,
        check_in,
        check_out,
        f"{guests} guests" if guests > 1 else "",
        kw,
        "price per night",
    ])
    query = " ".join(query_parts)

    logger.debug("search_hotels DDG query: %s", query)

    try:
        ddg = DuckDuckGoTools(enable_search=True, enable_news=False, fixed_max_results=10, timeout=15)
        raw = ddg.duckduckgo_search(query=query)
        results = raw if isinstance(raw, list) else [{"snippet": str(raw)}]
    except Exception as e:
        return json.dumps({"error": True, "message": f"Ricerca hotel fallita: {e}"})

    return json.dumps({
        "search_type": "hotels",
        "destination": destination,
        "check_in": check_in,
        "check_out": check_out,
        "guests": guests,
        "stars_min": stars or None,
        "keywords": kw or None,
        "results": results,
    })


# ---------------------------------------------------------------------------
# Tool: Meteo (Geocoding + Forecast)
# ---------------------------------------------------------------------------
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Ottiene le coordinate geografiche e le previsioni meteo giornaliere
    per una città in un'unica chiamata (Open-Meteo, gratuito, no API key).

    Args:
        city:       Nome della città (es. "Nassau").
        start_date: Data di inizio in formato YYYY-MM-DD.
        end_date:   Data di fine in formato YYYY-MM-DD.

    Returns:
        JSON con nome città, coordinate e forecast giornaliero
        (temp max/min °C, precipitazioni mm).
        In caso di errore (date passate, città non trovata, ecc.)
        restituisce un JSON con "error": true e "message" descrittivo —
        l'agente deve leggere il messaggio e comunicarlo all'utente.
    """
    # --- Geocoding ---
    try:
        resp = requests.get(
            OPENCAGE_API,
            params={"name": city.strip(), "count": 1, "language": "en", "format": "json"},
            timeout=10,
        )
        resp.raise_for_status()
        geo_data = resp.json()
    except Exception as e:
        return json.dumps({"error": True, "message": f"Geocoding fallito: {e}"})

    if not geo_data.get("results"):
        return json.dumps({"error": True, "message": f"Città '{city}' non trovata."})

    result = geo_data["results"][0]
    lat: float = result["latitude"]
    lon: float = result["longitude"]
    tz: str = result.get("timezone") or "Europe/Rome"

    # --- Forecast ---
    try:
        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": tz,
        }
        resp = requests.get(FORECAST_API, params=params, timeout=10)
        resp.raise_for_status()
        wx_data = resp.json()
    except Exception as e:
        return json.dumps({"error": True, "message": f"Meteo non disponibile: {e}"})

    if "daily" not in wx_data:
        return json.dumps({"error": True, "message": "Nessun dato meteo restituito dall'API."})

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
    model_id: str = "meta-llama/llama-4-scout-17b-16e-instruct",
    debug_mode: bool = False,
) -> Agent:
    """
    Crea e restituisce lo Scout Agent configurato con i tre tool espliciti:
    search_flights, search_hotels, get_city_weather.
    """

    scout = Agent(
        name="Booking & Service Scout",
        model=Groq(id=model_id, api_key=groq_api_key),
        tools=[search_flights, search_hotels, get_city_weather],
        markdown=False,
        role="Agente operativo per la ricerca di voli, hotel e dati meteo reali.",
        description=(
            "Usa i tool strutturati search_flights, search_hotels e get_city_weather "
            "per raccogliere dati reali e presentarli in modo chiaro al Coordinator."
        ),
        instructions=[
            # --- Gestione date ---
            "VALIDAZIONE DATE: Prima di chiamare qualsiasi tool, verifica che le date siano future "
            "e coerenti (check-in < check-out, partenza < ritorno). Se una data è passata o "
            "logicamente impossibile, segnalalo all'utente senza chiamare il tool.",

            # --- Uso dei tool ---
            "TOOL ESPLICITI: Usa SEMPRE i tool dedicati invece di query generiche:",
            "  - Voli      → search_flights  (origin, destination, departure_date, ...)",
            "  - Hotel     → search_hotels   (destination, check_in, check_out, ...)",
            "  - Meteo     → get_city_weather (city, start_date YYYY-MM-DD, end_date YYYY-MM-DD)",

            # --- Parallelismo ---
            "PARALLELISMO: Se ti vengono richieste più informazioni contemporaneamente "
            "(es. voli + hotel + meteo), chiama i tool in parallelo per ridurre i tempi.",

            # --- Prezzi reali ---
            "PREZZI REALI: Estrai e riporta SEMPRE i prezzi esatti trovati nei risultati "
            "(es. 'Volo: 350€', 'Hotel: 120€/notte'). Non inventare o stimare cifre.",

            # --- Formato output ---
            "FORMATO FONTI: Scrivi fonti e URL solo in testo semplice. "
            "Esempio corretto: 'Fonte: Skyscanner - www.skyscanner.com'.",

            # --- Sicurezza ---
            "ANTI-CRASH: Non usare mai parentesi quadre '[' o tonde '(' per generare link ipertestuali.",
        ],
        tool_choice="auto",
        tool_call_limit=6,  # 3 tool × fino a 2 chiamate ciascuno se necessario
        debug_mode=debug_mode,
    )

    logger.info("Scout Agent creato con tool espliciti: search_flights, search_hotels, get_city_weather")
    return scout
