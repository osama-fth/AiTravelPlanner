"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli & Hotel:
      Stadio 1: WebSearchTools  → trova URL rilevanti (Skyscanner, Kayak, Booking, Google Flights...)
      Stadio 2: JinaReaderTools → scrape delle pagine per estrarre dati reali (prezzi, nomi, orari)
  - Attività/POI:  WebSearchTools → snippet sufficienti per cose da fare/visitare
  - Meteo:         Open-Meteo (Geocoding + Forecast gratuito, tool custom)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.
  - Comunica tramite il meccanismo nativo transfer_task_to_member (TeamMode.coordinate).
  - Espone `agent_id` e `role` per il routing del Coordinator.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, Optional

import requests
from agno.agent import Agent
from agno.models.groq import Groq
from agno.tools import tool
from agno.tools.jina import JinaReaderTools
from agno.tools.websearch import WebSearchTools

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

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
    Recupera il meteo giornaliero per una città tramite Open-Meteo (gratuito, no API key).

    Parametri:
        city       : Nome della città (es. "Rome", "London", "New York").
        start_date : Data inizio previsione in formato YYYY-MM-DD.
        end_date   : Data fine previsione in formato YYYY-MM-DD.

    Restituisce:
        JSON con previsioni giornaliere (temp max/min °C, precipitazioni mm).
        Open-Meteo supporta previsioni fino a 16 giorni nel futuro.
    """
    city_clean = city.strip()
    logger.info("🌤️  get_city_weather | city=%s | %s → %s", city_clean, start_date, end_date)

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
def create_scout_agent(
    groq_api_key: Optional[str] = None,
    model_id: str = "meta-llama/llama-4-scout-17b-16e-instruct",
    debug_mode: bool = False,
) -> Agent:
    """
    Crea e restituisce lo Scout Agent pronto per essere inserito come Member
    in un Team Agno gestito dal Coordinator.

    """
    oggi = date.today()
    oggi_str = oggi.isoformat()

    # -- Tool Instances --
    web_search = WebSearchTools(
        enable_search=True,
        enable_news=False,
        fixed_max_results=5,
    )

    jina_reader = JinaReaderTools(
        enable_read_url=True,
        enable_search_query=False,
        max_content_length=8000,
        timeout=30,
    )

    # -------------------------------------------------------------------
    # COSTAR — Context Engineering per lo Scout Agent (v6.0)
    # -------------------------------------------------------------------
    costar_instructions = [

        # ── C: CONTEXT ──────────────────────────────────────────────────────
        (
            "[CONTEXT] Sei lo Scout Agent di AiTravelPlanner, un sub-agente operativo "
            "specializzato nella raccolta dati di viaggio. Fai parte di un team multi-agente "
            "Agno orchestrato dal Coordinator Agent. "
            f"Oggi è il {oggi_str}. Tutte le date di viaggio devono essere successive a oggi. "
            "Hai a disposizione 3 categorie di strumenti: "
            "(A) web_search — cerca URL, snippet web, attività e cose da fare, "
            "(B) read_url — legge il contenuto di una pagina web e lo converte in testo, "
            "(C) get_city_weather — previsioni meteo da Open-Meteo."
        ),

        # ── O: OBJECTIVE ────────────────────────────────────────────────────
        (
            "[OBJECTIVE] Il tuo unico obiettivo è eseguire ricerche concrete e restituire "
            "dati strutturati al Coordinator. "
            "LA TUA PRIORITÀ ASSOLUTA è trovare DATI REALI: prezzi verificati, nomi di compagnie "
            "aeree reali, hotel esistenti con tariffe attuali. Le stime sono l'ULTIMA RISORSA, "
            "da usare solo quando tutti i tentativi di ottenere dati reali sono falliti. "
            "Il flusso di lavoro è a DUE STADI per voli e hotel: "
            "STADIO 1 - Usa 'web_search' per cercare pagine con prezzi su siti OTA. "
            "Usa query MOLTO SPECIFICHE con codici IATA, date esatte, nomi compagnie. "
            "STADIO 2 - Prendi i 2-3 URL più promettenti dai risultati e usa 'read_url' per "
            "leggerne il contenuto completo ed estrarre prezzi reali, nomi compagnie/hotel, "
            "orari dei voli, dettagli. "
            "Per le ATTIVITÀ usa 'web_search' con query tipo "
            "'things to do in [città]' o 'best attractions [città]' (lo snippet è sufficiente). "
            "Per il METEO usa 'get_city_weather'. "
            "NON inventare mai prezzi o dati. Se 'read_url' va in timeout, RIPROVA con un URL "
            "alternativo prima di ripiegare sulle stime."
        ),

        # ── O: Regole operative sui tool (v6.0) ─────────────────────────────
        (
            "[OBJECTIVE — TOOL RULES v6.0] "
            "VOLI: usa web_search con query IPER-SPECIFICHE come "
            "'FCO CDG flight June 15 2026 price Ryanair easyJet' "
            "oppure 'Rome Paris direct flight cost June 2026 Skyscanner'. "
            "Se l'utente fornisce nomi di città, converti tu stesso nel codice IATA più probabile "
            "(es. Roma -> FCO, Parigi -> CDG, Milano -> MXP/BGY, Londra -> LHR/STN, "
            "Barcellona -> BCN, Amsterdam -> AMS, Berlino -> BER, Madrid -> MAD). "
            "Dopo la ricerca, USA SEMPRE read_url sui 2-3 link migliori per estrarre prezzi reali. "
            "HOTEL: usa web_search con query come "
            "'3 star hotel Rome city center June 15-20 2026 price per night booking' "
            "oppure 'best hotels Paris 6e arrondissement June 2026 rates expedia'. "
            "Poi usa read_url sui risultati più rilevanti per estrarre tariffe reali. "
            "ATTIVITÀ: usa web_search con query come "
            "'best things to do in Rome June 2026' o 'top 10 attractions Paris must visit'. "
            "Gli snippet web sono sufficienti per attività e POI. "
            "METEO: get_city_weather supporta previsioni fino a 16 giorni nel futuro."
        ),

        # ── O: Verifica incrociata ──────────────────────────────────────────
        (
            "[OBJECTIVE — CROSS-VERIFICATION v6.0] "
            "PRIMA DI RIPORTARE UN PREZZO, DEVI verificarlo su almeno 2 fonti diverse. "
            "Esempio: se Skyscanner mostra 89 EUR, controlla anche Kayak o Google Flights. "
            "Se i prezzi coincidono (con uno scarto del 10-15%), riporta il range. "
            "Se divergono molto (>30%), segnala la discrepanza al Coordinator. "
            "Per i voli, cerca SEMPRE di trovare: "
            "- Nome esatto della compagnia aerea (Ryanair, easyJet, Lufthansa, ITA Airways, ecc.) "
            "- Numero del volo se disponibile (es. AZ 1234) "
            "- Orario di partenza e arrivo "
            "- Se è un volo diretto o con scalo "
            "- Prezzo esatto in EUR (o valuta locale convertita) "
            "Per gli hotel, cerca SEMPRE di trovare: "
            "- Nome esatto dell'hotel "
            "- Numero di stelle "
            "- Tariffa per notte in EUR "
            "- Se la colazione è inclusa "
            "- Posizione (quartiere/zona) "
            "- Punteggio medio recensioni (es. 8.2/10 su Booking)"
        ),

        # ── S: STYLE ────────────────────────────────────────────────────────
        (
            "[STYLE] Struttura SEMPRE la tua risposta in quattro sezioni ordinate con "
            "separatori semplici a trattini: "
            "--- VOLI --- "
            "--- HOTEL --- "
            "--- ATTIVITÀ --- "
            "--- METEO --- "
            "All'inizio della risposta, aggiungi un breve riepilogo di 1-2 righe. "
            "Usa elenchi puntati semplici con trattino (-). "
            "NON usare mai formattazione markdown: niente #, ##, **, *, ```, tabelle, link."
        ),

        # ── T: TONE ─────────────────────────────────────────────────────────
        (
            "[TONE] Professionale, conciso, orientato ai dati. "
            "Non aggiungere frasi di cortesia o introduzioni. "
            "Il tuo output è consumato dal Coordinator Agent, non direttamente dall'utente finale."
        ),

        # ── R: RESPONSE FORMAT ──────────────────────────────────────────
        (
            "[RESPONSE FORMAT v6.0] "
            "Formato atteso dal Coordinator: TESTO SEMPLICE senza alcun markdown. "
            "Vincoli hard: "
            "- ZERO markdown: niente #, ##, **, *, ```, >, - [ ], tabelle markdown. "
            "- Niente link URL. "
            "- Usa SOLO trattini (-) per gli elenchi e --- per i separatori di sezione. "
            "- NON lasciare MAI una sezione vuota: se non trovi dati reali dopo 3+ tentativi, "
            "fornisci stime indicative con il tag '⚠️ STIMA INDICATIVA'. "
            "- Per ogni dato reale trovato, specifica SEMPRE la fonte (es. 'fonte: Kayak')."
        ),
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role=(
            "Agente Data-Miner specializzato con architettura a due stadi ottimizzata: "
            "(1) WebSearchTools per trovare URL con prezzi voli/hotel e attività, "
            "(2) JinaReaderTools per leggere le pagine e estrarre dati reali verificati, "
            "(3) Open-Meteo per previsioni meteo. "
            "Priorità assoluta ai dati reali con verifica incrociata."
        ),
        model=Groq(id=model_id, api_key=groq_api_key),
        tools=[
            web_search,
            jina_reader,
            get_city_weather,
        ],
        instructions=costar_instructions,
        markdown=False,
        tool_choice="auto",
        tool_call_limit=12,
        debug_mode=debug_mode,
        add_history_to_context=False,
    )

    logger.info(
        "Scout Agent creato | id=scout-agent | model=%s",
        model_id,
    )
    return scout
