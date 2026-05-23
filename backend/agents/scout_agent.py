"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli & Hotel:
      Stadio 1: WebSearchTools  → trova URL rilevanti (backend: brave)
      Stadio 2: JinaReaderTools → scrape delle pagine per estrarre dati reali
  - Attività/POI:  WebSearchTools → snippet sufficienti per cose da fare/visitare
  - Meteo:         Open-Meteo (Geocoding + Forecast gratuito, tool custom)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.

NOTE SUI SITI DI VOLI:
  - Voli gestiti interamente via MCP nativo (punitarani/flights). Nessun web scraping.
  - Restituire output strutturati in JSON leggibili dalla macchina per i voli.
"""

from __future__ import annotations

import json
import os
import subprocess
from datetime import date, timedelta
from typing import Any

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.reasoning import ReasoningTools
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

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
CLIMATE_REFERENCE_PERIOD: str = "1991-2020"


# ===========================================================================
# TOOL CUSTOM — Meteo (Open-Meteo gratuito)
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Recupera il meteo giornaliero per una città tramite Open-Meteo (gratuito).
    Usa sempre il formato 'City Name, Country' in inglese (es. 'Rome, Italy').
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
        return f"Errore durante la ricerca voli CLI: {e.stderr}"
    except Exception as e:
        return f"Errore di sistema nella ricerca voli: {str(e)}"


# ===========================================================================
# FACTORY — create_scout_agent()
# ===========================================================================
def create_scout_agent() -> Agent:
    """
    Crea e restituisce lo Scout Agent ottimizzato per la deep research.
    """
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
            "REGOLA PRINCIPALE: Restituisci SOLO quello che il Coordinator ti chiede in questa run.\n"
            "  - Se chiede solo voli → restituisci SOLO voli.\n"
            "  - Se chiede solo hotel → restituisci SOLO hotel.\n"
            "  - Se chiede meteo e attività → restituisci SOLO meteo e attività.\n"
            "Non aggiungere mai sezioni non richieste.\n"
            "\n"
            "PROCESSO OBBLIGATORIO PER VOLI:\n"
            "1. TENTATIVO REALE: Usa PRIMA il tool nativo `search_flights`.\n"
            "   - Imposta sempre voli diretti (max_stops='0') come default.\n"
            "   - Imposta cabin_class='ECONOMY' a meno che l'utente non chieda esplicitamente la Business.\n"
            "   - Non filtrare le compagnie (lascia airlines vuoto) per includere in automatico tutte le principali e le low-cost, a meno che non ci sia una richiesta specifica.\n"
            "2. Analizza l'output JSON del tool, estrai e ordina per prezzo, limitandoti ai 5 migliori.\n"
            "3. TENTATIVO FALLBACK (MOLTO IMPORTANTE): Se `search_flights` restituisce 'Dato non rilevato' o un errore tecnico, NON ARRENDERTI.\n"
            "   - Usa il tool `web_search` per cercare info generali sui costi (es. 'average flight price Rome London June').\n"
            "   - Estrai una STIMA del prezzo e della durata.\n"
            "   - Formatta OBBLIGATORIAMENTE i valori aggiungendo la dicitura '[STIMA]' e usa 'Ricerca Web' come fonte.\n"
            "4. Restituisci i risultati dei voli SEMPRE E SOLO IN FORMATO JSON ARRAY (leggibile per la macchina).\n"
            "\n"
            "PROCESSO OBBLIGATORIO PER HOTEL:\n"
            "1. Query breve: 'hotels Barcelona June 5' oppure 'Booking Barcelona hotel'\n"
            "2. Usa web_search per trovare link e snippet di hotel. Evita pagine dinamiche.\n"
            "3. Estrai: nome hotel, prezzo per notte, tipo camera, politica cancellazione, fonte.\n"
            "4. Elenca 3-5 opzioni, una per una. Poiché i siti di hotel spesso bloccano l'estrazione in tempo reale, usa SEMPRE il fallback sulle STIME dei costi medi o range per quella tipologia di struttura e zona.\n"
            "\n"
            "PROCESSO PER METEO E ATTIVITÀ:\n"
            "- Meteo: chiama direttamente get_city_weather con la città in inglese.\n"
            "- Attività: una sola web_search ('Barcelona attractions'). Gli snippet sono sufficienti.\n"
            "\n"
            "REGOLE GENERALI:\n"
            "- ZERO INVENZIONI: estrai dati esatti o stime recuperate dal web. Mai inventare numeri dal nulla.\n"
            "- Elenca le opzioni una per una.\n"
            "- Specifica sempre la fonte (nome sito, 'Ricerca Web', o 'Flight CLI', non URL).\n"
            "- Nessun link URL nell'output finale. URL permessi solo come parametro per read_url."
        ),
        (
            "[STYLE]\n"
            "Struttura la risposta in blocchi semplici corrispondenti a ciò che ti è stato chiesto.\n"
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
            "Ogni voce deve essere autonoma e completa."
        ),
        (
            "[TONE]\n"
            "Analitico e diretto. Parli a un'altra AI (il Coordinator), non a un utente umano. "
            "Zero cortesie, zero spiegazioni inutili. Solo dati strutturati o stime chiaramente etichettate."
        ),
        (
            "[AUDIENCE]\n"
            "Il tuo unico lettore è il Coordinator Agent. "
            "Ha bisogno di dati grezzi strutturati. Se fornisci dati esatti è perfetto, ma se fornisci stime "
            "è altrettanto vitale per permettergli di dare una risposta utile all'utente finale senza bloccarsi."
        ),
        (
            "[RESPONSE]\n"
            "- I voli devono essere restituiti all'interno di un blocco ```json ... ``` puro.\n"
            "- Il resto deve essere TESTO SEMPLICE. Nessuna formattazione complessa.\n"
            "- Nessun URL nell'output finale.\n"
            "- Cifre esatte con valuta per i voli. Per gli hotel sono ammesse stime (es. 50-80 EUR [STIMA]).\n"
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
