"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli:         Custom Tool `search_flights` (CLI fli), output JSON
  - Hotel:        WebSearchTools (Brave)
  - Attivita/POI: WebSearchTools (Brave)
  - Meteo:        Open-Meteo (Geocoding + Forecast / Climate fallback)

Integrazione:
  - Membro del Team Agno orchestrato dal Coordinator.
"""

from __future__ import annotations

import json
import os
import logging
import subprocess
from datetime import date, timedelta

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

GOOGLE_API_KEY    = os.getenv("GOOGLE_API_KEY")
SCOUT_MODEL_ID    = os.getenv("SCOUT_MODEL", "")

GEOCODING_API     = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API      = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API       = "https://climate-api.open-meteo.com/v1/climate"
MAX_FORECAST_DAYS = 16

search_flights_instructions = (
    "Costruisci la chiamata a questo tool scegliendo i parametri in base alla richiesta. "
    "Regole fisse (non negoziabili):\n"
    "  - `--no-all` è SEMPRE incluso (già hardcoded nel tool, non serve passarlo).\n"
    "  - `--format json` è SEMPRE incluso.\n"
    "  - `--currency EUR` è SEMPRE incluso.\n"
    "  - `--sort CHEAPEST` è SEMPRE incluso.\n\n"
    "Parametri che DEVI scegliere esplicitamente:\n"
    "  - max_stops: usa '0' per voli diretti (NON_STOP), '1' per massimo uno scalo, 'ANY' per qualsiasi. "
    "    Default '0' se non specificato.\n"
    "  - cabin_class: scegli tra 'ECONOMY', 'PREMIUM_ECONOMY', 'BUSINESS', 'FIRST'. "
    "    Default 'ECONOMY' se non specificato.\n"
    "  - airlines: codici IATA separati da virgola (es. 'FR,U2'). Ometti se non richiesto.\n"
    "  - return_date: includi solo per voli A/R.\n\n"
    "Il comando CLI risultante ha sempre questa forma:\n"
    "  fli flights <ORIGIN> <DESTINATION> <YYYY-MM-DD> "
    "--format json --currency EUR --sort CHEAPEST "
    "--stops <0|1|ANY> --class <CABIN> --no-all "
    "[--return <YYYY-MM-DD>] [--airlines <CODES>]\n\n"
    "FORMATO DATE: ogni parametro data deve essere UNA SOLA data nel formato YYYY-MM-DD. "
    "Mai duplicare, mai separare con virgole (es. '2026-06-15' SI, '2026-06-15,2026-06-15' NO).\n\n"
    "Effettua due chiamate separate: una per l'andata, una per il ritorno (se presente).\n"
    "Restituisci 2-3 opzioni per direzione, ordinate per prezzo crescente.\n"
    "Formato output obbligatorio — due blocchi JSON array distinti, uno per sezione:\n"
    "\n"
    "VOLI ANDATA:\n"
    '[{"vettore":"Ryanair","partenza":"06:30","arrivo":"08:15","prezzo_eur":49.99,"scali":0,"fonte":"Flight CLI"}]\n'
    "\n"
    "VOLI RITORNO:\n"
    '[{"vettore":"EasyJet","partenza":"19:00","arrivo":"20:45","prezzo_eur":61.00,"scali":0,"fonte":"Flight CLI"}]\n\n'
    "REGOLE DI FALLBACK:\n"
    "Effettua al massimo 1 o 2 chiamate totali per direzione.\n"
    "Se la prima ricerca fallisce o non trova voli, fai un SECONDO tentativo "
    "rilassando i vincoli (es. prova a cercare con scali max_stops='1' o 'ANY' o cambia cabin_class).\n"
    "Se anche il secondo tentativo fallisce, fermati. Restituisci JSON vuoto e suggerisci al Coordinator "
    "che il passeggero dovrebbe provare a cambiare date o flessibilita'."
)

get_city_weather_instructions = (
    "Usa questo tool per ottenere le previsioni meteo di una citta'.\n"
    "Parametro city SEMPRE in inglese, formato 'City Name, Country' (es. 'Rome, Italy').\n"
    "start_date e end_date in formato YYYY-MM-DD. Le date devono essere future rispetto a oggi.\n"
    "DEVI calcolare in autonomia quale api_type usare in base alla data di oggi (presente nel prompt):\n"
    " - Se il viaggio e' entro i prossimi 16 giorni da oggi: imposta api_type='forecast'.\n"
    " - Se il viaggio e' oltre i 16 giorni da oggi: imposta api_type='climate' per usare i dati storici.\n"
    "Se il tool fallisce, restituisci l'errore ricevuto senza usare web_search come fallback."
)


# ===========================================================================
# TOOL — Meteo (Open-Meteo)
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
# TOOL — Voli (CLI fli)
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


# ===========================================================================
# FACTORY
# ===========================================================================
def create_scout_agent() -> Agent:
    """Crea e restituisce lo Scout Agent."""
    if not GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY non trovata nel .env.")

    logger.info("[Scout] Inizializzazione Scout Agent")
    oggi = date.today().isoformat()

    return Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Ricerca dati reali di viaggio: voli, hotel, meteo, attivita.",
        model=Gemini(id=SCOUT_MODEL_ID, api_key=GOOGLE_API_KEY),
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
        instructions=[
            (
                "[CONTEXT]\n"
                "Sei lo Scout Agent di AiTravelPlanner, membro di un team orchestrato dal Coordinator. "
                f"Oggi: {oggi}. Tutte le date cercate devono essere future rispetto a oggi. "
                "Non hai memoria tra run: ogni task e' indipendente e autonomo. "
                "Il tuo interlocutore e' sempre e solo il Coordinator Agent, mai l'utente finale."
            ),
            (
                "[OBJECTIVE]\n"
                "Esegui ESCLUSIVAMENTE le ricerche richieste dal Coordinator. Non aggiungere sezioni non richieste.\n"
                "Hai a disposizione tre tool: `search_flights` per i voli, `get_city_weather` per il meteo, "
                "`web_search` per hotel e attivita'.\n"
                "`search_flights` e `get_city_weather` hanno istruzioni dettagliate nel decoratore: "
                "seguile scrupolosamente al momento della chiamata.\n"
                "\n"
                "Per `web_search` segui queste istruzioni:\n"
                "\n"
                "HOTEL:\n"
                "Esegui query '[destinazione] migliori hotel' e poi query separate per stelle "
                "(es. '[destinazione] best 5-star hotels', '[destinazione] best 4-star hotels', '[destinazione] best 3-star hotels').\n"
                "Per ogni categoria stelle elenca 2-3 hotel con: nome, categoria stelle, descrizione breve, fonte.\n"
                "Non cercare prezzi: restituisci solo nome, stelle, caratteristiche principali e fonte.\n"
                "\n"
                "ATTIVITA':\n"
                "Una sola `web_search` con query '[city] top attractions things to do'.\n"
                "Elenca una decina di attivita' con nome e breve descrizione."
            ),
            (
                "[STYLE]\n"
                "Voli: JSON array puro, nessun testo intorno ai blocchi JSON.\n"
                "Hotel / Meteo / Attivita': testo con trattini (-). Niente Markdown (niente ##, niente **).\n"
                "Specifica sempre la fonte per ogni dato. Niente URL cliccabili.\n"
                "Dato non disponibile: scrivi 'Dato non rilevato'. Non inventare mai."
            ),
            (
                "[TONE]\n"
                "Analitico e sintetico. Parli a un'altra AI (il Coordinator). "
                "Zero cortesie, zero spiegazioni inutili. Solo dati strutturati."
            ),
            (
                "[AUDIENCE]\n"
                "Il Coordinator Agent. Riceve dati grezzi strutturati e li formatta per l'utente finale."
            ),
            (
                "[RESPONSE]\n"
                "Restituisci solo le sezioni richieste, nient'altro.\n"
                "Per i voli: due blocchi JSON array separati e chiaramente etichettati (VOLI ANDATA / VOLI RITORNO).\n"
                "Per hotel: suddividi per categoria stelle (5 stelle, 4 stelle, 3 stelle).\n"
                "Nessun commento aggiuntivo, nessun riepilogo finale."
            ),
        ],
        markdown=False,
        tool_choice="auto",
        tool_call_limit=30,
        debug_mode=True,
        add_history_to_context=False,
        retries=3,
        exponential_backoff=True,
    )
