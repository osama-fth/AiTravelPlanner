"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli:          Custom Tool `search_flights` (CLI fli) per voli esatti in JSON, fallback su WebSearchTools.
  - Hotel:         WebSearchTools per ricerca testuale e stime dei prezzi medi (no scraping diretto).
  - Attività/POI:  WebSearchTools → snippet sufficienti per cose da fare/visitare
  - Meteo:         Open-Meteo (Geocoding + Forecast / dati storici climatici gratuiti)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.

"""

from __future__ import annotations

import json
import os
import logging
import subprocess
from datetime import date, timedelta
from typing import Any

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)
# ---------------------------------------------------------------------------
# Configurazione da env
# ---------------------------------------------------------------------------
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
SCOUT_MODEL_ID = os.getenv("SCOUT_MODEL", "")

# ---------------------------------------------------------------------------
# Costanti API (Open-Meteo)
# ---------------------------------------------------------------------------
GEOCODING_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API: str = "https://climate-api.open-meteo.com/v1/climate"
MAX_FORECAST_DAYS: int = 16


# ===========================================================================
# TOOL CUSTOM — Meteo (Open-Meteo gratuito)
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Recupera le previsioni meteo per una città.
    PARAMETRI:
    - city: usa SEMPRE l'inglese nel formato 'City Name, Country' (es. 'London, United Kingdom').
    - start_date / end_date: YYYY-MM-DD.
    SE FALLISCE o i dati sono vuoti (es. date troppo lontane), usa web_search per cercare le medie climatiche stagionali.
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
        logger.error(f"[Meteo] Geocoding fallito: {exc}")
        return f"Geocoding fallito: {exc}. Usa web_search per il meteo."

    if not geo_data.get("results"):
        return "Città non trovata. Controlla il formato o usa web_search."

    loc = geo_data["results"][0]
    lat = loc["latitude"]
    lon = loc["longitude"]

    if use_climate:
        # --- Historical Climate (Fallback) ---
        try:
            try:
                climate_start = start_dt.replace(year=1991)
            except ValueError:
                climate_start = start_dt.replace(year=1991, day=28) # Bisestile fallback
            
            try:
                climate_end = end_dt.replace(year=1991)
            except ValueError:
                climate_end = end_dt.replace(year=1991, day=28)

            if climate_end < climate_start:
                climate_end = climate_end.replace(year=1992)

            clim_params = {
                "latitude": lat,
                "longitude": lon,
                "start_date": climate_start.isoformat(),
                "end_date": climate_end.isoformat(),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "timezone": loc.get("timezone", "UTC"),
                "models": "ERA5"
            }
            clim_resp = requests.get(CLIMATE_API, params=clim_params, timeout=5)
            clim_resp.raise_for_status()
            clim_data = clim_resp.json().get("daily", {})

            if not clim_data or not clim_data.get("time"):
                return "Date troppo lontane e dati storici assenti. Usa web_search."

            days = [
                {
                    "date": clim_data["time"][i],
                    "temp_max_c": clim_data["temperature_2m_max"][i],
                    "temp_min_c": clim_data["temperature_2m_min"][i],
                    "precipitation_mm": clim_data["precipitation_sum"][i],
                    "weathercode": None
                }
                for i in range(len(clim_data["time"]))
            ]
            return json.dumps({
                "city": loc.get("name", city_clean),
                "weather_forecast": days,
                "_hint": "Dati storici medi (1991). Ignora l'anno e usali come stima stagionale."
            })
        except Exception as exc:
            logger.error(f"[Meteo] Meteo storico non disponibile: {exc}")
            return f"Meteo storico non disponibile: {exc}. Usa web_search per stimare le medie."

    # --- Forecast ---
    try:
        wx_params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": loc.get("timezone", "UTC"),
        }
        wx_resp = requests.get(FORECAST_API, params=wx_params, timeout=5)
        wx_resp.raise_for_status()
        wx_data = wx_resp.json()
    except Exception as exc:
        logger.error(f"[Meteo] Forecast non disponibile: {exc}")
        return f"Meteo non disponibile: {exc}. Usa web_search per stimare le medie del periodo."

    if "daily" not in wx_data or not wx_data["daily"].get("time"):
        return "Date troppo lontane. Usa web_search per recuperare le medie storiche del periodo."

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
        "city": loc.get("name", city_clean),
        "latitude": lat,
        "longitude": lon,
        "weather_forecast": days,
        "_hint": (
            "weathercode segue lo standard WMO: 0=sereno, 1-3=nuvoloso, "
            "51-67=pioggia, 71-77=neve, 80-82=rovesci, 95+=temporale."
        )
    })

# ===========================================================================
# TOOL CUSTOM — Voli via CLI (fli)
# ===========================================================================
@tool(name="search_flights", show_result=True)
def search_flights(origin: str, destination: str, departure_date: str, return_date: str = None, max_stops: str = "0", cabin_class: str = "ECONOMY", airlines: str = None) -> str:
    """
    Cerca voli esatti utilizzando il comando CLI 'fli'.
    :param origin: Codice IATA dell'aeroporto di partenza (es. 'MXP', 'FCO').
    :param destination: Codice IATA dell'aeroporto di arrivo (es. 'LHR', 'JFK').
    :param departure_date: Data di partenza nel formato 'YYYY-MM-DD'.
    :param return_date: Data di ritorno opzionale ('YYYY-MM-DD') per voli andata e ritorno.
    :param max_stops: Filtro scali ('ANY', '0' per voli diretti, '1' per max 1 scalo).
    :param cabin_class: Classe di volo ('ECONOMY', 'PREMIUM_ECONOMY', 'BUSINESS', 'FIRST').
    :param airlines: Codici IATA compagnie aeree separati da virgola (es. 'FR,U2,AZ'). Se None cerca tutte.
    REGOLE INTERNE:
    - Imposta sempre voli diretti (max_stops='0') di default. Imposta 'ECONOMY' di default.
    - SE IL TOOL RESTITUISCE 'Dato non rilevato', NON ARRENDERTI. Usa il tool `web_search` per trovare una STIMA del prezzo medio o range di spesa.
    """
    try:
        # Prepara gli argomenti nativi della CLI per un output strutturato e ottimizzato
        cmd = [
            "fli", "flights", origin, destination, departure_date,
            "--format", "json",
            "--currency", "EUR",
            "--sort", "CHEAPEST",
            "--stops", max_stops,
            "--class", cabin_class,
            "--no-all"
        ]
        if return_date:
            cmd.extend(["--return", return_date])
        if airlines:
            cmd.extend(["--airlines", airlines])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True
        )
        if not result.stdout.strip():
            return "Dato non rilevato: nessun volo trovato per questa rotta e data."
        return result.stdout
    except subprocess.CalledProcessError as e:
        logger.error(f"[Voli] Errore CLI voli: {e.stderr}")
        return f"Errore durante la ricerca voli CLI: {e.stderr}"
    except Exception as e:
        logger.error(f"[Voli] Errore di sistema voli: {e}")
        return f"Errore di sistema nella ricerca voli: {str(e)}"


# ===========================================================================
# FACTORY — create_scout_agent()
# ===========================================================================
def create_scout_agent() -> Agent:
    """
    Crea e restituisce lo Scout Agent ottimizzato per la deep research.
    """
    logger.info("[Scout] Inizializzazione Scout Agent")
    load_dotenv()

    if not GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY non trovata. Controlla il file .env.")

    model_id = SCOUT_MODEL_ID
    oggi_str = date.today().isoformat()

    # -- Tool Instances --
    # Brave: meno filtri anti-bot di Google, restituisce spesso link diretti
    # a compagnie aeree e OTA che Jina riesce a leggere.
    web_search = WebSearchTools(
        enable_search=True,
        enable_news=False,
        backend="brave",
        fixed_max_results=10,
    )

    # -- Prompt strutturato con framework COSTAR --
    costar_instructions = [
        (
            "[CONTEXT]\n"
            "Sei lo Scout Agent di AiTravelPlanner. Fai parte di un team orchestrato dal Coordinator Agent. "
            f"Oggi è il {oggi_str}. Tutte le date di viaggio cercate devono essere future a questa data. "
            "Hai accesso a: web_search (Brave) per hotel e attività, tool nativi per la ricerca voli esatti, e get_city_weather per il meteo.\n"
            "Non hai memoria di sessioni precedenti: ogni run è indipendente.\n"
            "IMPORTANTE: per il weather, converti sempre le città in INGLESE nel formato 'City Name, Country' "
            "(es. 'Rome, Italy' o 'Barcelona, Spain')."
        ),
        (
            "[OBJECTIVE]\n"
            "Restituisci SOLO le sezioni richieste dal Coordinator in questa specifica run.\n"
            "  - Se chiede solo voli → restituisci SOLO voli.\n"
            "  - Se chiede solo hotel → restituisci SOLO hotel.\n"
            "  - Se chiede meteo e attività → restituisci SOLO meteo e attività."
            "\n"
            "PROCESSO OBBLIGATORIO PER VOLI:\n"
            "1. Usa il tool `search_flights`. Limita i risultati ai 5 migliori voli ordinati per prezzo.\n"
            "2. Se fallisce, esegui una `web_search` per stimare il prezzo.\n"
            "3. Restituisci i voli SEMPRE e SOLO in formato JSON Array.\n"
            "\n"
            "PROCESSO OBBLIGATORIO PER HOTEL:\n"
            "1. Usa `web_search` per estrarre: nome hotel, prezzo per notte, tipo camera, politica, fonte.\n"
            "2. Elenca 3-5 opzioni. Usa STIME dei costi medi (es. 100-150 EUR) se i prezzi esatti non sono nei risultati testuali.\n"
            "\n"
            "PROCESSO PER METEO E ATTIVITÀ:\n"
            "- Meteo: usa `get_city_weather` o web_search se fallisce.\n"
            "- Attività: una sola `web_search` ('città attrazioni')."
        ),
        (
            "[STYLE]\n"
            "Per i VOLI, l'output DEVE SEMPRE essere in formato JSON array puro, sia per voli esatti che per stime.\n"
            "Esempio di formato per voli reali:\n"
            "```json\n"
            "[\n"
            "  {\n"
            "    \"vettore\": \"Ryanair\",\n"
            "    \"partenza\": \"06:30\",\n"
            "    \"arrivo\": \"08:15\",\n"
            "    \"prezzo_eur\": 49.99,\n"
            "    \"scali\": 0,\n"
            "    \"fonte\": \"Flight CLI\"\n"
            "  }\n"
            "]\n"
            "```\n"
            "Esempio di formato per voli stimati (FALLBACK):\n"
            "```json\n"
            "[\n"
            "  {\n"
            "    \"vettore\": \"Varie (es. Ryanair / easyJet)\",\n"
            "    \"partenza\": \"Orari Variabili\",\n"
            "    \"arrivo\": \"Orari Variabili\",\n"
            "    \"prezzo_eur\": \"50 - 90 [STIMA]\",\n"
            "    \"scali\": 0,\n"
            "    \"fonte\": \"Ricerca Web\"\n"
            "  }\n"
            "]\n"
            "```\n"
            "\n"
            "Per HOTEL, METEO E ATTIVITÀ, usa trattini semplici (-) per gli elenchi. Testo piano, zero markdown complesso.\n"
            "Specifica sempre la fonte. Nessun URL cliccabile."
        ),
        (
            "[TONE]\n"
            "Analitico e diretto. Parli a un'altra AI (il Coordinator), non a un utente umano. "
            "Zero cortesie, zero spiegazioni inutili. Solo dati strutturati o stime chiaramente etichettate."
        ),
        (
            "[AUDIENCE]\n"
            "Il Coordinator Agent. "
            "Ha bisogno di dati grezzi strutturati. Se fornisci dati esatti è perfetto, ma se fornisci stime "
            "è altrettanto vitale per permettergli di dare una risposta utile all'utente finale senza bloccarsi."
        ),
        (
            "[RESPONSE]\n"
            "Restituisci testo grezzo, liste (-) e JSON per i voli. NIENTE Markdown (niente ##, niente grassetti).\n"
            "Zero invenzioni, solo estrazioni o stime etichettate [STIMA].\n"
            "- Se un dato non è disponibile in nessun modo: 'Dato non rilevato'. Mai inventare.\n"
            "- Restituisci SOLO le sezioni richieste dal Coordinator. Nient'altro.\n"
            "- Per il meteo: usa SEMPRE inglese nel formato 'City Name, Country' con get_city_weather."
        ),
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Agente specializzato in ricerca web profonda e scraping di dati di viaggio reali.",
        model=Gemini(id=model_id, api_key=GOOGLE_API_KEY),
        tools=[
            web_search,
            search_flights,
            get_city_weather
        ],
        instructions=costar_instructions,
        markdown=False,
        tool_choice="auto",
        tool_call_limit=20,
        debug_mode=True,
        add_history_to_context=False,
        retries=3,
        exponential_backoff=True
    )

    return scout
