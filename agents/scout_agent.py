"""
Scout Agent — Booking & Service Scout
=======================================
Modulo Dev 2: API & Tooling per AiTravelPlanner.

Fornisce:
- Tool custom Open-Meteo per geocoding e previsioni meteo (senza API key)
- Cerca voli, hotel e informazioni di viaggio via DuckDuckGo
- Agent Agno configurato con LLM Llama 3.1 70B via Groq
- Degradazione graziosa: messaggi di fallback chiari se API non raggiungibili
- Output formattato in tabelle Markdown compatibili con Streamlit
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
# Logging
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Costanti
# ---------------------------------------------------------------------------
OPENCAGE_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"

# ---------------------------------------------------------------------------
# Helper: normalizzazione nomi città (italiano → inglese)
# ---------------------------------------------------------------------------
ITALIAN_CITY_MAP: dict[str, str] = {
    # Italy
    "roma": "Rome",
    "milano": "Milan",
    "napoli": "Naples",
    "torino": "Turin",
    "firenze": "Florence",
    "venezia": "Venice",
    "bologna": "Bologna",
    "genova": "Genoa",
    "palermo": "Palermo",
    "bari": "Bari",
    "catania": "Catania",
    "verona": "Verona",
    "padova": "Padua",
    "trieste": "Trieste",
    "perugia": "Perugia",
    "ancona": "Ancona",
    "lecce": "Lecce",
    "como": "Como",
    "rimini": "Rimini",
    "pisa": "Pisa",
    "siena": "Siena",
    "lucca": "Lucca",
    "assisi": "Assisi",
    "matera": "Matera",
    "reggio calabria": "Reggio Calabria",
    "reggio nell'emilia": "Reggio Emilia",
    "bolzano": "Bolzano",
    "trento": "Trento",
    "cagliari": "Cagliari",
    # France
    "parigi": "Paris",
    "nizza": "Nice",
    "marsiglia": "Marseille",
    "lione": "Lyon",
    "tolosa": "Toulouse",
    # Spain
    "barcellona": "Barcelona",
    "madrid": "Madrid",
    "siviglia": "Seville",
    "valencia": "Valencia",
    # Germany
    "berlino": "Berlin",
    "monaco di baviera": "Munich",
    "monaco": "Munich",
    "francoforte": "Frankfurt",
    "amburgo": "Hamburg",
    "colonia": "Cologne",
    # UK
    "londra": "London",
    "manchester": "Manchester",
    "birmingham": "Birmingham",
    "edimburgo": "Edinburgh",
    # Netherlands
    "amsterdam": "Amsterdam",
    "l'aia": "The Hague",
    "rotterdam": "Rotterdam",
    # Belgium
    "bruxelles": "Brussels",
    "anversa": "Antwerp",
    # Switzerland
    "zurigo": "Zurich",
    "ginevra": "Geneva",
    "losanna": "Lausanne",
    "basilea": "Basel",
    # Austria
    "vienna": "Vienna",
    "salisburgo": "Salzburg",
    # Portugal
    "lisbona": "Lisbon",
    "porto": "Porto",
    # Greece
    "atene": "Athens",
    "salonicco": "Thessaloniki",
    # Eastern Europe
    "praga": "Prague",
    "varsavia": "Warsaw",
    "cracovia": "Krakow",
    "budapest": "Budapest",
    "bucarest": "Bucharest",
    "sofia": "Sofia",
    "belgrado": "Belgrade",
    "zagabria": "Zagreb",
    "mosca": "Moscow",
    "san pietroburgo": "Saint Petersburg",
    "kiev": "Kyiv",
    # Scandinavia
    "stoccolma": "Stockholm",
    "copenaghen": "Copenhagen",
    "oslo": "Oslo",
    "helsinki": "Helsinki",
    # Middle East / Asia
    "istanbul": "Istanbul",
    "dubai": "Dubai",
    "tokyo": "Tokyo",
    "pechino": "Beijing",
    "shanghai": "Shanghai",
    "hong kong": "Hong Kong",
}


def _normalize_city_name(city: str) -> str:
    """
    Normalizza il nome di una città da italiano a inglese per il geocoding API.
    Se la città non è nel dizionario, restituisce il nome originale.
    """
    normalized = ITALIAN_CITY_MAP.get(city.strip().lower())
    if normalized:
        logger.info(f"🔄 Nome città normalizzato: '{city}' → '{normalized}'")
        return normalized
    return city.strip()


# ---------------------------------------------------------------------------
# Helper: validazione date per Open-Meteo (max ~16 giorni nel futuro)
# ---------------------------------------------------------------------------
MAX_FORECAST_DAYS: int = 16


def _validate_forecast_dates(start_date: str, end_date: str) -> str | None:
    """
    Verifica che le date siano valide per l'API Open-Meteo (entro ~16 giorni
    nel futuro da oggi). Restituisce un messaggio di errore o None se ok.
    """
    today = date.today()
    max_date = today + timedelta(days=MAX_FORECAST_DAYS)

    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        return (
            "Formato data non valido. Usa YYYY-MM-DD "
            "(es. '2026-05-01')."
        )

    if start > end:
        return "La data di inizio non può essere dopo la data di fine."

    if start < today:
        return (
            f"La data '{start_date}' è nel passato. "
            f"Open-Meteo fornisce solo previsioni future. "
            f"Oggi è {today.isoformat()}."
        )

    if start > max_date:
        return (
            f"La data '{start_date}' è troppo lontana nel futuro. "
            f"Open-Meteo fornisce previsioni fino a {MAX_FORECAST_DAYS} "
            f"giorni da oggi (fino al {max_date.isoformat()}). "
            f"Prova con date più vicine."
        )

    return None


# ---------------------------------------------------------------------------
# Tool 1: Geocoding (città → coordinate)
# ---------------------------------------------------------------------------


@tool(name="get_coordinates", show_result=True)
def get_coordinates(city: str) -> str:
    """
    Ottiene le coordinate geografiche (latitudine, longitudine) per una città
    usando l'API gratuita Open-Meteo Geocoding (nessuna API key richiesta).

    Args:
        city: Nome della città (es. "Rome", "Paris", "Tokyo").

    Returns:
        Stringa JSON con latitudine, longitudine, paese e timezone,
        oppure un messaggio di errore se la città non viene trovata.
    """
    logger.info(f"🌍 Geocoding: {city}")
    try:
        resp = requests.get(
            OPENCAGE_API,
            params={"name": city, "count": 1, "language": "en", "format": "json"},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        if not data.get("results"):
            return json.dumps(
                {"error": True, "message": f"Città '{city}' non trovata."}
            )

        result = data["results"][0]
        coordinates = {
            "city": result.get("name", city),
            "latitude": result["latitude"],
            "longitude": result["longitude"],
            "country": result.get("country", ""),
            "country_code": result.get("country_code", ""),
            "timezone": result.get("timezone", "UTC"),
            "elevation": result.get("elevation", 0),
        }
        logger.info(f"✅ Coordinate trovate: {coordinates}")
        return json.dumps(coordinates)

    except requests.exceptions.Timeout:
        logger.error("⏰ Timeout geocoding API")
        return json.dumps(
            {"error": True, "message": "Il servizio di geocoding non risponde (timeout)."}
        )
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore geocoding: {e}")
        return json.dumps(
            {"error": True, "message": f"Errore di connessione al servizio di geocoding: {e}"}
        )


# ---------------------------------------------------------------------------
# Tool 2: Previsioni meteo (coordinate → meteo)
# ---------------------------------------------------------------------------


@tool(name="get_weather", show_result=True)
def get_weather(
    latitude: float,
    longitude: float,
    start_date: str,
    end_date: str,
    timezone: str = "auto",
) -> str:
    """
    Ottiene le previsioni meteo per un intervallo di date usando l'API
    gratuita Open-Meteo (nessuna API key richiesta).

    Args:
        latitude: Latitudine della destinazione.
        longitude: Longitudine della destinazione.
        start_date: Data di inizio nel formato YYYY-MM-DD.
        end_date: Data di fine nel formato YYYY-MM-DD.
        timezone: Fuso orario (es. "Europe/Rome"). Usa "auto" per
                  rilevamento automatico.

    Returns:
        Stringa JSON con le previsioni giornaliere (temp max/min,
        precipitazioni, codice meteo), oppure messaggio di errore.
    """
    logger.info(
        f"🌤️  Meteo per coordinate ({latitude}, {longitude}) "
        f"dal {start_date} al {end_date}"
    )

    # Valida date
    date_error = _validate_forecast_dates(start_date, end_date)
    if date_error:
        return json.dumps({"error": True, "message": date_error})

    try:
        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": "temperature_2m_max,temperature_2m_min,"
                     "precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": timezone if timezone != "auto" else "Europe/London",
        }

        resp = requests.get(FORECAST_API, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if "daily" not in data:
            return json.dumps(
                {"error": True, "message": "Nessun dato meteo disponibile per queste coordinate."}
            )

        daily = data["daily"]
        forecast = {
            "latitude": data.get("latitude", latitude),
            "longitude": data.get("longitude", longitude),
            "timezone": daily.get("timezone", timezone),
            "generation_time_ms": data.get("generationtime_ms", 0),
            "days": [],
        }

        dates = daily.get("time", [])
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])
        precip = daily.get("precipitation_sum", [])
        codes = daily.get("weathercode", [])

        for i in range(len(dates)):
            forecast["days"].append(
                {
                    "date": dates[i],
                    "temp_max_c": temps_max[i] if i < len(temps_max) else None,
                    "temp_min_c": temps_min[i] if i < len(temps_min) else None,
                    "precipitation_mm": precip[i] if i < len(precip) else None,
                    "weather_code": codes[i] if i < len(codes) else None,
                }
            )

        logger.info(f"✅ Meteo ottenuto per {len(forecast['days'])} giorni")
        return json.dumps(forecast)

    except requests.exceptions.Timeout:
        logger.error("⏰ Timeout API meteo")
        return json.dumps(
            {"error": True, "message": "Il servizio meteo non risponde (timeout)."}
        )
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore meteo: {e}")
        return json.dumps(
            {"error": True, "message": f"Errore di connessione al servizio meteo: {e}"}
        )


# ---------------------------------------------------------------------------
# Struttura dati unica per la città (combina coordinate + meteo in un solo
# tool call per evitare chiamate ridondanti)
# ---------------------------------------------------------------------------


@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Tool combinato: ottiene coordinate e previsioni meteo per una città
    in un'unica chiamata.

    Args:
        city: Nome della città (es. "Rome", "Paris").
        start_date: Data di inizio (YYYY-MM-DD).
        end_date: Data di fine (YYYY-MM-DD).

    Returns:
        Stringa JSON con coordinate e previsioni meteo complete.
    """
    logger.info(f"🏙️  Richiesta meteo combinata per: {city}")

    # Normalizza nome città (italiano → inglese)
    normalized_city = _normalize_city_name(city)

    # Valida date
    date_error = _validate_forecast_dates(start_date, end_date)
    if date_error:
        return json.dumps({"error": True, "message": date_error})

    # 1. Ottieni coordinate via API diretta
    try:
        resp = requests.get(
            OPENCAGE_API,
            params={"name": normalized_city, "count": 1, "language": "en", "format": "json"},
            timeout=10,
        )
        resp.raise_for_status()
        geo_data = resp.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore geocoding in get_city_weather: {e}")
        return json.dumps(
            {"error": True, "message": f"Geocoding fallito per '{city}': {e}"}
        )

    if not geo_data.get("results"):
        return json.dumps(
            {"error": True, "message": f"Città '{city}' non trovata."}
        )

    result = geo_data["results"][0]
    lat = result["latitude"]
    lon = result["longitude"]
    tz = result.get("timezone", "auto")

    # 2. Ottieni meteo via API diretta
    try:
        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,"
                     "precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date": end_date,
            "timezone": tz if tz != "auto" else "Europe/London",
        }
        resp = requests.get(FORECAST_API, params=params, timeout=10)
        resp.raise_for_status()
        wx_data = resp.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Errore meteo in get_city_weather: {e}")
        return json.dumps(
            {"error": True, "message": f"Previsioni meteo non disponibili per '{city}': {e}"}
        )

    if "daily" not in wx_data:
        return json.dumps(
            {"error": True, "message": f"Nessun dato meteo per '{city}' nel periodo richiesto."}
        )

    # 3. Combina i risultati
    daily = wx_data["daily"]
    days = []
    dates = daily.get("time", [])
    temps_max = daily.get("temperature_2m_max", [])
    temps_min = daily.get("temperature_2m_min", [])
    precip = daily.get("precipitation_sum", [])
    codes = daily.get("weathercode", [])

    for i in range(len(dates)):
        days.append({
            "date": dates[i],
            "temp_max_c": temps_max[i] if i < len(temps_max) else None,
            "temp_min_c": temps_min[i] if i < len(temps_min) else None,
            "precipitation_mm": precip[i] if i < len(precip) else None,
            "weather_code": codes[i] if i < len(codes) else None,
        })

    output = {
        "city": result.get("name", city),
        "country": result.get("country", ""),
        "country_code": result.get("country_code", ""),
        "latitude": lat,
        "longitude": lon,
        "timezone": tz,
        "weather_forecast": days,
    }

    logger.info(f"✅ Dati meteo completi per {city} ({len(days)} giorni)")
    return json.dumps(output)


# ---------------------------------------------------------------------------
# Tool 3: Ricerca voli (wrap intelligente DuckDuckGo con prompt specifico)
# ---------------------------------------------------------------------------


def _format_search_results(
    query: str, results: list[dict[str, str]]
) -> str:
    """
    Formatta i risultati di una ricerca web in una stringa strutturata.
    """
    if not results:
        return f"Nessun risultato trovato per '{query}'."

    lines: list[str] = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "N/A")
        url = r.get("url", r.get("link", "N/A"))
        snippet = r.get("snippet", r.get("description", ""))
        lines.append(f"{i}. **{title}**")
        lines.append(f"   Fonte: {url}")
        if snippet:
            lines.append(f"   {snippet}")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Factory: creazione dello Scout Agent
# ---------------------------------------------------------------------------


def create_scout_agent(
    groq_api_key: Optional[str] = None,
    model_id: str = "meta-llama/llama-4-scout-17b-16e-instruct",
    debug_mode: bool = False,
) -> Agent:
    """
    Crea e restituisce un'istanza dello Scout Agent Agno.

    Lo Scout Agent è specializzato nella ricerca di informazioni reali:
    - Voli e hotel tramite DuckDuckGo (web search)
    - Previsioni meteo tramite Open-Meteo (tool custom gratuito)
    - Ricerche web generali come fallback

    Args:
        groq_api_key: API key Groq (opzionale, default da env).
        model_id: ID del modello Groq (default: llama-3.1-70b-versatile).
        debug_mode: Abilita log di debug sull'agent.

    Returns:
        Agent Agno pronto per l'uso nel team multi-agente.
    """
    # Inizializza modello Groq
    model = Groq(
        id=model_id,
        api_key=groq_api_key,
    )

    # Inizializza DuckDuckGo Tools
    ddg_tools = DuckDuckGoTools(
        enable_search=True,
        enable_news=True,
        fixed_max_results=5,
        timeout=15,
    )

    # Crea l'Agent
    scout = Agent(
        name="Booking & Service Scout",
        model=model,
        tools=[ddg_tools, get_coordinates, get_weather, get_city_weather],
        role=(
            "Sei lo Scout Agent, specializzato nella ricerca di informazioni "
            "reali di viaggio: voli, hotel, meteo e altri servizi. "
            "Rispondi SEMPRE con dati concreti trovati online."
        ),
        description=(
            "Ricerca informazioni reali su voli, hotel, meteo e attrazioni "
            "usando DuckDuckGo per il web search e Open-Meteo per le "
            "previsioni meteo. Fornisci sempre dati aggiornati e fonti."
        ),
        instructions=[
            "--- REGOLA FONDAMENTALE: Chiama MULTIPLI tool in un unico turno ---",
            "0. Quando l'utente fa una richiesta che richiede PIU' tool (es. voli E meteo),",
            "   DEVI chiamare TUTTI i tool necessari in UN UNICO turno di risposta,",
            "   usando tool call parallele. Non aspettare il risultato di un tool",
            "   per chiamare il successivo.",
            "   Esempio: se servono voli e meteo, chiama web_search E get_city_weather",
            "   nella stessa risposta, in parallelo.",
            "",
            "1. RICERCA VOLI: Quando l'utente chiede voli, cerca su DuckDuckGo "
            "con query in INGLESE tipo 'flights from [città_inglese] to [città_inglese] [data] price'. "
            "Presenta i voli in una TABELLA Markdown con colonne: "
            "Compagnia | Partenza | Arrivo | Durata | Prezzo stimato | Fonte.",
            "",
            "2. RICERCA HOTEL: Quando l'utente chiede hotel, cerca con query "
            "tipo 'hotels in [città] [data] price per night'. "
            "Presenta gli hotel in una TABELLA Markdown con colonne: "
            "Hotel | Stelle | Prezzo/notte | Posizione | Valutazione | Fonte.",
            "",
            "3. METEO: Usa SEMPRE il tool 'get_city_weather' per ottenere "
            "coordinate e previsioni meteo in un unico passo. "
            "Passa: city (in INGLESE), start_date, end_date. "
            "Presenta il meteo in TABELLA Markdown con colonne: "
            "Data | Temp Max (°C) | Temp Min (°C) | Precipitazioni (mm) | Condizioni.",
            "",
            "4. SE una ricerca DuckDuckGo non trova risultati, comunica "
            "all'utente che non ci sono dati disponibili per quella richiesta.",
            "",
            "5. IMPORTANTE: Quando chiami i tool meteo (get_city_weather), "
            "usa SEMPRE nomi di città in INGLESE (es. 'Paris' non 'Parigi', "
            "'Rome' non 'Roma', 'Milan' non 'Milano', 'Venice' non 'Venezia'). "
            "Il tool accetta anche italiano ma la normalizzazione è solo per nomi comuni.",
            "",
            "6. DATE: Open-Meteo fornisce previsioni SOLO per i prossimi 16 giorni "
            "a partire da oggi. Non chiedere date nel passato o troppo lontane. "
            "Usa date dinamiche vicine alla data corrente.",
            "",
            "7. SE l'API meteo non è disponibile, informa l'utente "
            "e suggerisci di riprovare più tardi.",
            "",
            "8. FONTI: Per ogni risultato, includi il nome della fonte trovata "
            "e l'URL completo SCRITTO COME TESTO SEMPLICE, non usare la sintassi link Markdown.",
            "   Esempio CORRETTO: Fonte: Skyscanner - https://www.skyscanner.com",
            "   Esempio SBAGLIATO: [Skyscanner](https://www.skyscanner.com)",
            "   NON usare MAI la sintassi [testo](url) perché causa errori API.",
            "",
            "9. IMPORTANTISSIMO: Non usare MAI la sintassi Markdown per i link.",
            "   Scrivi sempre gli URL come testo semplice, ad esempio:",
            "   'Fonte: Google Flights - https://www.google.com/travel/flights'",
            "   MAI '[Google Flights](https://www.google.com/travel/flights)'",
        ],
        tool_choice="auto",
        tool_call_limit=10,
        markdown=True,
        debug_mode=debug_mode,
    )

    logger.info("🦅 Scout Agent creato e pronto all'uso")
    return scout


# ---------------------------------------------------------------------------
# Entrypoint per test rapido
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Test rapido dello Scout Agent
    import os

    from dotenv import load_dotenv

    # Carica .env
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        print("❌ GROQ_API_KEY non trovata. Crea un file .env con GROQ_API_KEY=...")
        exit(1)

    print("=" * 60)
    print("🦅 Scout Agent — Test Modalità Diretta")
    print("=" * 60)

    # Usa date dinamiche (da domani a 3 giorni dopo, nel range Open-Meteo)
    today = date.today()
    start = today + timedelta(days=1)
    end = today + timedelta(days=3)
    start_str = start.isoformat()
    end_str = end.isoformat()
    print(f"📅 Date di test: {start_str} → {end_str} (oggi: {today.isoformat()})")

    # Poiché @tool decora le funzioni in Function agno, testiamo
    # chiamando direttamente la logica sottostante via entrypoint.
    # NOTA: i tool decorati con @tool hanno attributo .entrypoint
    # per accedere al wrapper sincrono.
    print("\n📡 Test 1: Geocoding 'Rome'")
    result = get_coordinates.entrypoint("Rome")  # type: ignore[attr-defined]
    print(json.dumps(json.loads(result), indent=2))

    print(f"\n🌤️  Test 2: Meteo Roma ({start_str} → {end_str})")
    result = get_weather.entrypoint(  # type: ignore[attr-defined]
        41.89193, 12.51133, start_str, end_str, "Europe/Rome"
    )
    print(json.dumps(json.loads(result), indent=2))

    print(f"\n🏙️  Test 3a: Meteo combinato 'Paris' (inglese)")
    result = get_city_weather.entrypoint(  # type: ignore[attr-defined]
        "Paris", start_str, end_str
    )
    print(json.dumps(json.loads(result), indent=2))

    print(f"\n🏙️  Test 3b: Meteo combinato 'Parigi' (italiano → normalizzato)")
    result = get_city_weather.entrypoint(  # type: ignore[attr-defined]
        "Parigi", start_str, end_str
    )
    print(json.dumps(json.loads(result), indent=2))

    print("\n" + "=" * 60)
    print("✅ Test funzioni completati. Provo l'Agent LLM...")
    print("=" * 60)

    # 4. Crea e testa l'Agent (risposta breve con date dinamiche)
    agent = create_scout_agent(groq_api_key=api_key, debug_mode=True)
    response = agent.run(
        f"Cerca voli da Milano a Parigi per il {start_str} e "
        f"il meteo a Parigi per quei giorni ({start_str} a {end_str}).",
    )

    print("\n🤖 Risposta Scout Agent:")
    print(response.content if hasattr(response, "content") else response)
