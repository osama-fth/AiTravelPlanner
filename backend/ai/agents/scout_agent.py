"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli:         Custom Tool `search_flights` (CLI fli), output JSON
  - Hotel:        WebSearchTools (Brave)
  - Attivita/POI: WebSearchTools (Brave)
  - Meteo:        Open-Meteo 
"""

from __future__ import annotations

import json
import os
import logging
import subprocess
from datetime import date

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

from ai.prompts.scout import (
    build_get_city_weather_instructions,
    build_scout_instructions,
    build_search_flights_instructions,
)

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

GOOGLE_API_KEY    = os.getenv("GOOGLE_API_KEY")
SCOUT_MODEL_ID    = os.getenv("SCOUT_MODEL", "")

GEOCODING_API     = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API      = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API       = "https://climate-api.open-meteo.com/v1/climate"
MAX_FORECAST_DAYS = 16

search_flights_instructions = build_search_flights_instructions()
get_city_weather_instructions = build_get_city_weather_instructions()


# ===========================================================================
# TOOL — Meteo
# ===========================================================================
@tool(name="get_city_weather", show_result=True, instructions=get_city_weather_instructions)
def get_city_weather(city: str, start_date: str, end_date: str, api_type: str) -> str:
    """
    Restituisce le previsioni meteo (o dati storici) per una citta'. Il tipo di API è deciso dall'LLM.
    """
    try:
        start_dt = date.fromisoformat(start_date)
        end_dt   = date.fromisoformat(end_date)
    except ValueError:
        return json.dumps({"error": True, "message": "Formato data non valido. Usa YYYY-MM-DD."})

    if end_dt < start_dt:
        return json.dumps({"error": True, "message": "end_date precedente a start_date."})

    try:
        geo = requests.get(
            GEOCODING_API,
            params={"name": city.strip(), "count": 5, "language": "en", "format": "json"},
            timeout=10,
        ).json()
    except Exception as exc:
        return f"Geocoding fallito: {exc}"

    if not geo.get("results"):
        return "Citta non trovata. Controlla il formato 'City Name, Country'."

    loc = geo["results"][0]
    lat, lon = loc["latitude"], loc["longitude"]
    tz       = loc.get("timezone", "UTC")

    if api_type.strip().lower() == "climate":
        try:
            def to_1991(d: date) -> date:
                try:
                    return d.replace(year=1991)
                except ValueError:
                    return d.replace(year=1991, day=28)

            cs, ce = to_1991(start_dt), to_1991(end_dt)
            if ce < cs:
                ce = ce.replace(year=1992)

            resp = requests.get(CLIMATE_API, params={
                "latitude": lat, "longitude": lon,
                "start_date": cs.isoformat(), "end_date": ce.isoformat(),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "timezone": tz, "models": "EC_Earth3P_HR",
            }, timeout=10).json().get("daily", {})

            if not resp.get("time"):
                return "Dati climatici storici non disponibili per queste date."

            days = [
                {"date": resp["time"][i],
                 "temp_max_c": resp["temperature_2m_max"][i],
                 "temp_min_c": resp["temperature_2m_min"][i],
                 "precipitation_mm": resp["precipitation_sum"][i]}
                for i in range(len(resp["time"]))
            ]
            return json.dumps({"city": loc.get("name", city), "weather_forecast": days,
                                "_hint": "Dati storici medi (1991)."})
        except Exception as exc:
            return f"Meteo storico non disponibile: {exc}"

    try:
        wx = requests.get(FORECAST_API, params={
            "latitude": lat, "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
            "start_date": start_date, "end_date": end_date, "timezone": tz,
        }, timeout=10).json()
    except Exception as exc:
        return f"Forecast non disponibile: {exc}"

    daily = wx.get("daily", {})
    if not daily.get("time"):
        return "Nessun dato di previsione per le date richieste."

    days = [
        {"date": daily["time"][i],
         "temp_max_c": daily["temperature_2m_max"][i],
         "temp_min_c": daily["temperature_2m_min"][i],
         "precipitation_mm": daily["precipitation_sum"][i],
         "weathercode": daily.get("weathercode", [None] * len(daily["time"]))[i]}
        for i in range(len(daily["time"]))
    ]
    return json.dumps({
        "city": loc.get("name", city), "latitude": lat, "longitude": lon,
        "weather_forecast": days,
        "_hint": "WMO weathercode: 0=sereno, 1-3=nuvoloso, 51-67=pioggia, 71-77=neve, 80-82=rovesci, 95+=temporale.",
    })


# ===========================================================================
# TOOL — Voli 
# ===========================================================================
@tool(name="search_flights", show_result=True, instructions=search_flights_instructions)
def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str = None,
    max_stops: str = "0",
    cabin_class: str = "ECONOMY",
    airlines: str = None,
    output_format: str = "json",
    no_all: bool = True,
) -> str:
    """
    Cerca voli reali tramite CLI 'fli' e restituisce i risultati in formato JSON.
    """
    cmd = [
        "fli", "flights", origin, destination, departure_date,
        "--format", output_format,
        "--currency", "EUR",
        "--sort", "CHEAPEST",
        "--stops", max_stops,
        "--class", cabin_class,
    ]
    if no_all:
        cmd.append("--no-all")
    if return_date:
        cmd.extend(["--return", return_date])
    if airlines:
        cmd.extend(["--airlines", airlines])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return result.stdout or "Nessun volo trovato per questa rotta e data."
    except subprocess.CalledProcessError as e:
        logger.error(f"[Voli] CLI error: {e.stderr}")
        return f"Errore CLI voli: {e.stderr}"
    except Exception as e:
        logger.error(f"[Voli] System error: {e}")
        return f"Errore di sistema voli: {e}"

def create_scout_agent(model_id: str | None = None) -> Agent:
    """Crea e restituisce lo Scout Agent."""
    if not GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY non trovata nel .env.")

    logger.info("[Scout] Inizializzazione Scout Agent")
    return Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Ricerca dati reali di viaggio: voli, hotel, meteo, attivita.",
        model=Gemini(id=model_id or SCOUT_MODEL_ID, api_key=GOOGLE_API_KEY),
        tools=[
            WebSearchTools(
                enable_search=True, 
                enable_news=False,
                backend="brave", 
                fixed_max_results=20,
            ),
            search_flights,
            get_city_weather,
        ],
        instructions=build_scout_instructions(),
        markdown=False,
        tool_choice="auto",
        tool_call_limit=30,
        debug_mode=True,
        add_history_to_context=False,
        retries=3,
        exponential_backoff=True,
    )
