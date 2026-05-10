"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli & Hotel:
      Stadio 1: WebSearchTools  → trova URL rilevanti
      Stadio 2: JinaReaderTools → scrape delle pagine per estrarre dati reali
  - Attività/POI:  WebSearchTools → snippet sufficienti per cose da fare/visitare
  - Meteo:         Open-Meteo (Geocoding + Forecast gratuito, tool custom)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.
"""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from typing import Any

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.jina import JinaReaderTools
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Costanti API (Open-Meteo)
# ---------------------------------------------------------------------------
GEOCODING_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API: str = "https://climate-api.open-meteo.com/v1/climate"
MAX_FORECAST_DAYS: int = 16
CLIMATE_REFERENCE_PERIOD: str = "1991-2020"


# ===========================================================================
# TOOL CUSTOM — Meteo (Open-Meteo gratuito)
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Recupera il meteo giornaliero per una città tramite Open-Meteo (gratuito).
    """
    city_clean = city.strip()

    try:
        start_dt = date.fromisoformat(start_date)
        end_dt = date.fromisoformat(end_date)
    except ValueError:
        return json.dumps({
            "error": True,
            "message": "Formato data non valido. Usa YYYY-MM-DD.",
        })

    if end_dt < start_dt:
        return json.dumps({
            "error": True,
            "message": "Intervallo date non valido: end_date precedente a start_date.",
        })

    max_date = date.today() + timedelta(days=MAX_FORECAST_DAYS)
    use_climate = start_dt > max_date or end_dt > max_date

    # --- Geocoding ---
    try:
        geo_resp = requests.get(
            GEOCODING_API,
            params={"name": city_clean, "count": 5, "language": "en", "format": "json"},
            timeout=10,
        )
        geo_resp.raise_for_status()
        geo_data = geo_resp.json()
    except Exception as exc:
        return json.dumps({"error": True, "message": f"Geocoding fallito per '{city_clean}': {exc}"})

    if not geo_data.get("results"):
        return json.dumps({
            "error": True,
            "message": (
                f"Città '{city_clean}' non trovata nel geocoding. "
                "Prova con il nome in inglese (es. 'Rome' invece di 'Roma')."
            )
        })

    if len(geo_data["results"]) > 1 and "," not in city_clean:
        hints = []
        for item in geo_data["results"][:3]:
            name = item.get("name")
            country = item.get("country")
            if name and country:
                hints.append(f"{name}, {country}")
        hint_str = "; ".join(hints)
        msg = "Richiesta ambigua. Specifica la citta con il paese (es. 'Sal, Cape Verde')."
        if hint_str:
            msg = f"{msg} Possibili risultati: {hint_str}."
        return json.dumps({"error": True, "message": msg})

    loc = geo_data["results"][0]
    lat = loc["latitude"]
    lon = loc["longitude"]
    tz = loc.get("timezone", "Europe/Rome")
    city_display = loc.get("name", city_clean)

    if use_climate:
        climate_start = start_dt.replace(year=1991)
        climate_end = end_dt.replace(year=1991)
        if climate_end < climate_start:
            climate_end = climate_end.replace(year=1992)

        try:
            climate_params: dict[str, Any] = {
                "latitude": lat,
                "longitude": lon,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "start_date": climate_start.isoformat(),
                "end_date": climate_end.isoformat(),
                "timezone": tz,
                "models": "ERA5",
            }
            climate_resp = requests.get(CLIMATE_API, params=climate_params, timeout=10)
            climate_resp.raise_for_status()
            climate_data = climate_resp.json()
        except Exception as exc:
            return json.dumps({
                "error": True,
                "message": f"Medie climatiche non disponibili per '{city_clean}': {exc}",
            })

        if "daily" not in climate_data:
            return json.dumps({
                "error": True,
                "message": "Nessun dato climatico restituito dall'API Open-Meteo.",
            })

        daily = climate_data["daily"]
        temp_max = daily.get("temperature_2m_max") or daily.get("temperature_2m_max_mean")
        temp_min = daily.get("temperature_2m_min") or daily.get("temperature_2m_min_mean")
        precip = daily.get("precipitation_sum") or daily.get("precipitation_sum_mean")

        days = []
        for i in range(len(daily["time"])):
            days.append({
                "date": daily["time"][i],
                "temp_max_c": temp_max[i] if temp_max else None,
                "temp_min_c": temp_min[i] if temp_min else None,
                "precipitation_mm": precip[i] if precip else None,
            })

        return json.dumps({
            "city": city_display,
            "latitude": lat,
            "longitude": lon,
            "timezone": tz,
            "climate_average": True,
            "reference_period": CLIMATE_REFERENCE_PERIOD,
            "requested_range": {"start_date": start_date, "end_date": end_date},
            "climate_range": {
                "start_date": climate_start.isoformat(),
                "end_date": climate_end.isoformat(),
            },
            "weather_forecast": days,
            "_note": "Dati medi climatici: non sono previsioni puntuali.",
        })

    # --- Forecast ---
    try:
        wx_params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": tz,
        }
        wx_resp = requests.get(FORECAST_API, params=wx_params, timeout=10)
        wx_resp.raise_for_status()
        wx_data = wx_resp.json()
    except Exception as exc:
        return json.dumps({"error": True, "message": f"Meteo non disponibile per '{city_clean}': {exc}"})

    if "daily" not in wx_data:
        return json.dumps({"error": True, "message": "Nessun dato meteo restituito dall'API Open-Meteo."})

    daily = wx_data["daily"]
    days = [
        {
            "date": daily["time"][i],
            "temp_max_c": daily["temperature_2m_max"][i],
            "temp_min_c": daily["temperature_2m_min"][i],
            "precipitation_mm": daily["precipitation_sum"][i],
            "weathercode": daily.get("weathercode", [None] * len(daily["time"]))[i],
        }
        for i in range(len(daily["time"]))
    ]

    return json.dumps({
        "city": city_display,
        "latitude": lat,
        "longitude": lon,
        "timezone": tz,
        "weather_forecast": days,
        "_hint": (
            "weathercode segue lo standard WMO: 0=sereno, 1-3=nuvoloso, "
            "51-67=pioggia, 71-77=neve, 80-82=rovesci, 95+=temporale."
        )
    })


# ===========================================================================
# FACTORY — create_scout_agent()
# ===========================================================================
def create_scout_agent() -> Agent:
    """
    Crea e restituisce lo Scout Agent ottimizzato per la deep research.
    """
    load_dotenv()
    
    google_api_key = os.getenv("GOOGLE_API_KEY")
    if not google_api_key:
        raise ValueError("GOOGLE_API_KEY non trovata. Controlla il file .env.")
        
    model_id = os.getenv("SCOUT_MODEL", "")
    oggi_str = date.today()

    # -- Tool Instances per Deep Research --
    web_search = WebSearchTools(
        enable_search=True,
        enable_news=False,
        fixed_max_results=15,
    )

    jina_reader = JinaReaderTools(
        enable_read_url=True,
        enable_search_query=False,
        max_content_length=50000,
        timeout=60,
    )

    # -- Prompt strutturato con framework COSTAR --
    costar_instructions = [
        (
            "[CONTEXT]\n"
            "Sei lo Scout Agent di AiTravelPlanner. Fai parte di un team orchestrato dal Coordinator Agent. "
            f"Oggi è il {oggi_str}. Tutte le date di viaggio cercate devono essere future a questa data. "
            "Hai accesso a strumenti di ricerca web profonda e scraping (Jina) per leggere intere pagine, "
            "oltre a un tool meteo."
        ),
        (
            "[OBJECTIVE]\n"
            "Il tuo obiettivo è eseguire 'deep research' e trovare DATI REALI (prezzi, orari, nomi specifici). "
            "Devi seguire un processo rigoroso:\n"
            "1. Cerca ampiamente: Usa web_search con query mirate per trovare OTA e siti ufficiali.\n"
            "2. Estrai in profondità: Usa read_url sui 2 o 3 link più promettenti. Scorri il contenuto per trovare le vere tariffe.\n"
            "3. Incrocia i dati: Non fermarti alla prima tariffa. Conferma il prezzo su una seconda fonte.\n"
            "Non inventare mai i dati. Le stime sono ammesse solo se 3 tentativi di read_url falliscono. "
            "Non usare range o sintesi (es. 'da X a Y') al posto di opzioni specifiche: se non trovi prezzi esatti, scrivi 'Dato non rilevato'. "
            "Se una categoria fallisce, NON interrompere il lavoro: completa le altre sezioni e riporta 'Dato non rilevato' nella sezione mancante."
        ),
        (
            "[STYLE]\n"
            "Struttura la tua risposta in blocchi di testo semplici e categorizzati con separatori a trattini:\n"
            "--- VOLI ---\n"
            "--- HOTEL ---\n"
            "--- ATTIVITÀ ---\n"
            "--- METEO ---\n"
            "Usa elenchi puntati semplici (-). Specifica sempre la 'Fonte: [Nome Sito]' per ogni dato e prezzo."
        ),
        (
            "[TONE]\n"
            "Analitico, preciso, totalmente focalizzato sui dati. Nessuna empatia, nessuna chiacchiera. "
            "Sei un data-miner che parla a un'altra AI (il Coordinator), quindi sii diretto."
        ),
        (
            "[AUDIENCE]\n"
            "Il tuo unico lettore è il Coordinator Agent (Gemini). Lui ha bisogno di fatti crudi e verificati "
            "da impacchettare per l'utente finale. Più sei preciso, migliore sarà il suo lavoro."
        ),
        (
            "[RESPONSE]\n"
            "- TESTO SEMPLICE. ZERO formattazione markdown (niente grassetti, corsivi, o tabelle).\n"
            "- Nessun link o URL nell'output (niente http/https o domini).\n"
            "- Riporta le cifre esatte trovate e la relativa valuta.\n"
            "- Se un dato non si trova dopo ricerche approfondite, scrivi esplicitamente: 'Dato non rilevato'.\n"
            "- Includi sempre tutte le sezioni (VOLI, HOTEL, ATTIVITÀ, METEO), anche quando una sezione non ha dati.\n"
            "- Non aggiungere consigli su come cercare i dati o su dove prenotare."
        )
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Agente Data-Miner specializzato in deep web scraping e verifica incrociata dei dati.",
        model=Gemini(id=model_id, api_key=google_api_key),
        tools=[web_search, jina_reader, get_city_weather],
        instructions=costar_instructions,
        markdown=False,
        tool_choice="auto",
        tool_call_limit=15,
        debug_mode=True, 
        add_history_to_context=False,
    )

    return scout
