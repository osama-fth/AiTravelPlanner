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
from datetime import date
from typing import Any

import requests
from agno.agent import Agent
from agno.models.groq import Groq
from agno.tools import tool
from agno.tools.jina import JinaReaderTools
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Costanti API (Open-Meteo)
# ---------------------------------------------------------------------------
GEOCODING_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"


# ===========================================================================
# TOOL CUSTOM — Meteo (Open-Meteo gratuito)
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Recupera il meteo giornaliero per una città tramite Open-Meteo (gratuito).
    """
    city_clean = city.strip()

    # --- Geocoding ---
    try:
        geo_resp = requests.get(
            GEOCODING_API,
            params={"name": city_clean, "count": 1, "language": "en", "format": "json"},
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

    loc = geo_data["results"][0]
    lat = loc["latitude"]
    lon = loc["longitude"]
    tz = loc.get("timezone", "Europe/Rome")
    city_display = loc.get("name", city_clean)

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
    
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise ValueError("GROQ_API_KEY non trovata. Controlla il file .env.")
        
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
        max_content_length=20000,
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
            "Non inventare mai i dati. Le stime sono ammesse solo se 3 tentativi di read_url falliscono."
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
            "[RESPONSE FORMAT]\n"
            "- TESTO SEMPLICE. ZERO formattazione markdown (niente grassetti, corsivi, o tabelle).\n"
            "- Nessun link cliccabile nell'output.\n"
            "- Riporta le cifre esatte trovate e la relativa valuta.\n"
            "- Se un dato non si trova dopo ricerche approfondite, scrivi esplicitamente: 'Dato non rilevato'."
        )
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Agente Data-Miner specializzato in deep web scraping e verifica incrociata dei dati.",
        model=Groq(id=model_id, api_key=groq_api_key),
        tools=[web_search, jina_reader, get_city_weather],
        instructions=costar_instructions,
        markdown=False,
        tool_choice="auto",
        tool_call_limit=15,
        debug_mode=True, 
        add_history_to_context=False,
    )

    return scout
