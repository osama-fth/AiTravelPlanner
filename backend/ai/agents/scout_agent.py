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


# ===========================================================================
# TOOL — Meteo
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """Restituisce previsioni meteo reali o medie climatiche storiche per una citta'.
    Parametro city in inglese, formato 'City Name, Country' (es. 'Rome, Italy').
    start_date e end_date in formato YYYY-MM-DD.
    Se il tool fallisce, riprova se l'errore persiste (massimo 2 tentativi) NON usare web_search come fallback, informa che non sei riuscito a trovare le previsioni meteo."""
    try:
        start_dt = date.fromisoformat(start_date)
        end_dt   = date.fromisoformat(end_date)
    except ValueError:
        return json.dumps({"error": True, "message": "Formato data non valido. Usa YYYY-MM-DD."})

    if end_dt < start_dt:
        return json.dumps({"error": True, "message": "end_date precedente a start_date."})

    # Geocoding: citta' → coordinate
    try:
        geo = requests.get(
            GEOCODING_API,
            params={"name": city.strip(), "count": 5, "language": "en", "format": "json"},
            timeout=10,
        ).json()
    except Exception as exc:
        return json.dumps({"error": True, "message": f"Geocoding fallito: {exc}"})

    if not geo.get("results"):
        return json.dumps({"error": True, "message": "Citta' non trovata."})

    loc = geo["results"][0]
    lat, lon = loc["latitude"], loc["longitude"]
    tz = loc.get("timezone", "UTC")
    city_name = loc.get("name", city)
    use_climate = (start_dt - date.today()).days > MAX_FORECAST_DAYS

    # ── Climate (modelli climatici) ───────────────────────────────────────
    if use_climate:
        try:
            resp = requests.get(CLIMATE_API, params={
                "latitude": lat, "longitude": lon,
                "start_date": start_date, "end_date": end_date,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "timezone": tz, "models": "EC_Earth3P_HR",
            }, timeout=10).json().get("daily", {})

            if not resp.get("time"):
                return json.dumps({"error": True, "message": "Dati climatici non disponibili."})

            giorni = [
                {
                    "data": resp["time"][i],
                    "temp_max_c": resp["temperature_2m_max"][i],
                    "temp_min_c": resp["temperature_2m_min"][i],
                    "precipitazione_mm": resp["precipitation_sum"][i],
                    "descrizione": "Media climatica",
                }
                for i in range(len(resp["time"]))
            ]
            return json.dumps({"citta": city_name, "tipo": "medie_climatiche", "giorni": giorni})

        except Exception as exc:
            return json.dumps({"error": True, "message": f"Dati climatici non disponibili: {exc}"})

    # ── Forecast (previsioni reali) ───────────────────────────────────────
    try:
        wx = requests.get(FORECAST_API, params={
            "latitude": lat, "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "start_date": start_date, "end_date": end_date, "timezone": tz,
        }, timeout=10).json()
    except Exception as exc:
        return json.dumps({"error": True, "message": f"Previsioni non disponibili: {exc}"})

    daily = wx.get("daily", {})
    if not daily.get("time"):
        return json.dumps({"error": True, "message": "Nessuna previsione per le date richieste."})

    giorni = [
        {
            "data": daily["time"][i],
            "temp_max_c": daily["temperature_2m_max"][i],
            "temp_min_c": daily["temperature_2m_min"][i],
            "precipitazione_mm": daily["precipitation_sum"][i],
        }
        for i in range(len(daily["time"]))
    ]
    return json.dumps({"citta": city_name, "tipo": "previsioni", "giorni": giorni})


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
    """Cerca voli reali tramite CLI 'fli'. Regole fisse: --no-all, --format json, --currency EUR, --sort CHEAPEST.
    Parametri: stops ('0'=diretto, '1'=max 1 scalo, 'ANY'=qualsiasi, default 'ANY'),
    class ('ECONOMY'|'PREMIUM_ECONOMY'|'BUSINESS'|'FIRST', default 'ECONOMY'),
    airlines (codici IATA, es. 'FR,U2'), return (solo per A/R).
    Output: JSON array con schema per ogni opzione:
    {vettore_andata, volo_andata, partenza_andata (ISO 8601), aeroporto_partenza_andata (IATA),
    arrivo_andata, aeroporto_arrivo_andata, vettore_ritorno, volo_ritorno, partenza_ritorno,
    aeroporto_partenza_ritorno, arrivo_ritorno, aeroporto_arrivo_ritorno,
    prezzo_unitario_eur (float), scali_andata (int), scali_ritorno (int), fonte (str)}.
    Restituisci 4-5 opzioni distinte."""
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
