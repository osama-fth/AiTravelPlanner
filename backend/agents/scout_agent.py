"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli & Hotel:
      Stadio 1: WebSearchTools  → trova URL rilevanti (backend: brave)
      Stadio 2: JinaReaderTools → scrape delle pagine per estrarre dati reali
    - Attività/POI:  WebSearchTools → trova URL rilevanti
                                    JinaReaderTools → leggi pagine per dettagli utili
  - Meteo:         Open-Meteo (Geocoding + Forecast gratuito, tool custom)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.

NOTE SUI SITI DI VOLI:
  - Siti scraping-friendly da privilegiare: Momondo, Aviasales/JetRadar,
    siti diretti delle compagnie aeree (Ryanair, EasyJet, Vueling, ITA Airways,
    Wizz Air, Transavia, Volotea, Norwegian, Iberia, TAP, Air France, Lufthansa).
  - EVITARE: Skyscanner, Google Flights, Kayak, Expedia
    (anti-bot aggressivi, dati caricati via JS asincrono, Jina non riesce a leggerli).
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
from agno.tools.reasoning import ReasoningTools
from agno.tools.jina import JinaReaderTools
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Costanti API (Open-Meteo)
# ---------------------------------------------------------------------------
GEOCODING_API: str = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API: str = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API: str = "https://archive-api.open-meteo.com/v1/archive"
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

    jina_reader = JinaReaderTools(
        enable_read_url=True,
        enable_search_query=False,
        max_content_length=50000,
        timeout=30,
    )

    # -- Prompt strutturato con framework COSTAR --
    costar_instructions = [
        (
            "[CONTEXT]\n"
            "Sei lo Scout Agent di AiTravelPlanner. Fai parte di un team orchestrato dal Coordinator Agent. "
            f"Oggi è il {oggi_str}. Tutte le date di viaggio cercate devono essere future a questa data. "
            "Hai accesso a: web_search (Brave) per trovare URL, JinaReader per leggere pagine intere, e get_city_weather per il meteo.\n"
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
            "1. Cerca con web_search usando ESCLUSIVAMENTE operatori di ricerca avanzati (site:). "
            "   È SEVERAMENTE VIETATO usare parole commerciali come 'flights', 'voli', 'cheap', 'tickets'. "
            "   Esempi di query corrette (massimo 5 parole):\n"
            "   'site:ryanair.com Rome Munich May'\n"
            "   'site:easyjet.com Rome Munich schedule'\n"
            "   'site:momondo.com Rome Munich timetable'\n"
            "2. SITI DA PRIVILEGIARE con Jina (leggibili, pochi anti-bot):\n"
            "   - Siti diretti delle compagnie aeree (ryanair.com, easyjet.com, wizzair.com, ecc.)\n"
            "   - Momondo (momondo.com / momondo.it)\n"
            "   - Aviasales / JetRadar\n"
            "3. SITI DA EVITARE ASSOLUTAMENTE (anti-bot aggressivi che generano timeout):\n"
            "   - Skyscanner, Google Flights, Kayak, Expedia.\n"
            "4. Usa Jina su 3-4 link mirati estratti dai risultati web.\n"
            "   Leggi il contenuto completo della pagina ed estrai: vettore, orario, prezzo, scalo.\n"
            "5. FALLBACK STIME (MOLTO IMPORTANTE): I siti di voli bloccano spesso lo scraping. "
            "Se dopo alcuni tentativi Jina non riesce a estrarre i prezzi esatti o va in timeout, NON fermarti e non fallire. "
            "Usa web_search per cercare informazioni generiche aggirando i bot (es. 'Rome Munich route duration price forum' o 'Rome Munich typical flight cost'). "
            "Estrai dai risultati o dagli snippet una STIMA del prezzo medio, un RANGE di costo o un orario tipico. "
            "Se usi questo fallback, devi OBBLIGATORIAMENTE aggiungere la dicitura '[STIMA]' ai dati.\n"
            "6. Non fare controlli incrociati tra siti diversi per verificare lo stesso prezzo.\n"
            "7. Se e solo se anche le ricerche per le stime generiche falliscono del tutto, scrivi:\n"
            "   'Dato non rilevato: impossibile recuperare dati o stime per questa rotta.'\n"
            "\n"
            "PROCESSO OBBLIGATORIO PER HOTEL:\n"
            "1. Cerca con web_search usando operatori mirati. VIETATO cercare frasi come 'hotels Barcelona' o 'best hotels'.\n"
            "   Esempi di query corrette:\n"
            "   'site:booking.com Barcelona accommodation'\n"
            "   'site:hostelworld.com Barcelona dorm'\n"
            "2. Siti leggibili con Jina: booking.com (scheda singola hotel), hotels.com,\n"
            "   hostelworld.com (per ostelli), airbnb (solo listing statici).\n"
            "   Evita pagine di lista risultati dinamiche: usa Jina SOLO sulla scheda di un hotel specifico.\n"
            "3. Estrai: nome hotel, prezzo per notte, tipo camera, politica cancellazione, fonte.\n"
            "4. Elenca 4-5 opzioni, una per una. Anche qui, se i dati esatti sono bloccati, procedi con il fallback sulle STIME dei costi medi per quella zona.\n"
            "\n"
            "PROCESSO PER METEO E ATTIVITA:\n"
            "- Meteo: chiama direttamente get_city_weather con la citta in inglese.\n"
            "- Attivita: usa web_search con query semplici (3-5 parole), senza frasi lunghe. Preferisci 3 parole.\n"
            "  Esempi validi: 'Rovaniemi attractions', 'Rovaniemi things to do', 'Rovaniemi sightseeing'.\n"
            "  Evita query con 'best', 'in summer', 'guide', 'top 10'.\n"
            "  Usa JinaReader read_url su 2-3 pagine ed estrai 4-6 attivita con breve descrizione.\n"
            "  Se Jina fallisce o le pagine non sono leggibili, usa gli snippet della web_search come fallback.\n"
            "\n"
            "REGOLE GENERALI:\n"
            "- ZERO INVENZIONI: usa dati esatti o stime recuperate dal web. Mai inventare dal nulla.\n"
            "- Elenca le opzioni una per una.\n"
            "- Specifica sempre la fonte (nome sito o 'Ricerca Web', non URL).\n"
            "- Nessun link URL nell'output finale. URL permessi solo come parametro per read_url."
        ),
        (
            "[USO DEI TOOLS: WEB SEARCH E JINA READER]\n"
            "1. WEB SEARCH: Formula query come parole chiave secche in inglese (3-5 parole), non frasi umane. Massimo 5 parole. Se superi 5, accorcia.\n"
            "2. JINA READER (read_url): Quando usi Jina per leggere una pagina, DEVI estrarre il link esatto dai risultati web e passare ESATTAMENTE l'URL pulito (es. 'https://www.example.com/page'). Non includere mai testo extra, markdown o spazi nel parametro URL, altrimenti la lettura fallirà miseramente."
        ),
        (
            "[STYLE]\n"
            "Struttura la risposta in blocchi semplici corrispondenti a ciò che ti è stato chiesto.\n"
            "Esempi di formato:\n"
            "\n"
            "Se trovi dati esatti:\n"
            "--- VOLI ---\n"
            "- Vettore: Ryanair | Partenza: 06:30 | Arrivo: 08:15 | Prezzo: 49,99 EUR | Fonte: Ryanair\n"
            "\n"
            "Se intervengono i blocchi e usi le stime (FALLBACK):\n"
            "--- VOLI ---\n"
            "- Rotta: Roma - Monaco | Durata tipica: ~1h 30m | Prezzo: ~50 - 90 EUR [STIMA] | Fonte: Ricerca Web\n"
            "\n"
            "Usa trattini semplici (-) per gli elenchi. Testo piano, zero markdown.\n"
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
            "- TESTO SEMPLICE. Zero formattazione markdown (niente grassetti, corsivi, tabelle).\n"
            "- Nessun URL nell'output finale.\n"
            "- Cifre esatte con valuta (es. 49,99 EUR) OPPURE range di stima (es. 50-80 EUR [STIMA]).\n"
            "- Se un dato non è disponibile in nessun modo: 'Dato non rilevato'. Mai inventare.\n"
            "- Restituisci SOLO le sezioni richieste dal Coordinator. Nient'altro.\n"
            "- Per il meteo: usa SEMPRE inglese nel formato 'City Name, Country' con get_city_weather."
        ),
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role="Agente specializzato in ricerca web profonda e scraping di dati di viaggio reali.",
        model=Gemini(
            id=model_id, 
            api_key=google_api_key, 
            cache_response=True,
            cache_ttl=3600,
            cache_dir=os.getenv("CACHE_SCOUT_PATH", "data/cache/scout")),
        tools=[
            web_search,
            jina_reader,
            get_city_weather
        ],
        instructions=costar_instructions,
        markdown=False,
        tool_choice="auto",
        tool_call_limit=20,
        debug_mode=True,
        retries=1,
        delay_between_retries=1,
        cache_session=True,
        add_history_to_context=True
    )

    return scout
