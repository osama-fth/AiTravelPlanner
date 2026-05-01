"""
Scout Agent — Booking & Service Scout
============================================
Architettura (v4.0 — Two-Stage Search):
  - Voli & Hotel:
      Stadio 1: WebSearchTools  → trova URL rilevanti (Skyscanner, Kayak, Booking...)
      Stadio 2: JinaReaderTools → scrape delle pagine per estrarre dati reali (prezzi, nomi)
  - Attività/POI:  DuckDuckGoTools → snippet sufficienti per cose da fare/visitare
  - Meteo:         Open-Meteo (Geocoding + Forecast gratuito, tool custom)

Team Integration:
  - Lo Scout è un Member del Team Agno gestito dal Coordinator.
  - Comunica tramite il meccanismo nativo transfer_task_to_member (TeamMode.coordinate).
  - Espone `agent_id` e `role` per il routing del Coordinator.

Context Engineering:
  - Le instructions seguono il framework COSTAR:
    Context | Objective | Style | Tone | Audience | Response
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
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
FORECAST_API: str  = "https://api.open-meteo.com/v1/forecast"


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
    tz  = loc.get("timezone", "Europe/Rome")
    city_display = loc.get("name", city_clean)

    # --- Forecast ---
    try:
        wx_params: dict[str, Any] = {
            "latitude":   lat,
            "longitude":  lon,
            "daily":      "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
            "start_date": start_date,
            "end_date":   end_date,
            "timezone":   tz,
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
            "date":             daily["time"][i],
            "temp_max_c":       daily["temperature_2m_max"][i],
            "temp_min_c":       daily["temperature_2m_min"][i],
            "precipitation_mm": daily["precipitation_sum"][i],
            "weathercode":      daily.get("weathercode", [None] * len(daily["time"]))[i],
        }
        for i in range(len(daily["time"]))
    ]

    return json.dumps({
        "city":             city_display,
        "latitude":         lat,
        "longitude":        lon,
        "timezone":         tz,
        "weather_forecast": days,
        "_hint":            (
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

    Architettura tools v4.0 (Two-Stage Search):
      - WebSearchTools   → ricerca URL (voli/hotel) — no API key, backend DuckDuckGo
      - JinaReaderTools  → scraping pagine trovate → Markdown pulito — no API key (20 RPM free)
      - DuckDuckGoTools  → attività e POI (snippet sufficienti)
      - get_city_weather → Open-Meteo (custom tool, invariato)
    """
    oggi     = date.today()
    oggi_str = oggi.isoformat()

    # -- Tool Instances --
    # Stadio 1: ricerca web per trovare URL con prezzi voli/hotel
    web_search = WebSearchTools(
        enable_search=True,
        enable_news=False,
        fixed_max_results=5,
    )

    # Stadio 2: scraping delle pagine trovate, converte in testo pulito
    jina_reader = JinaReaderTools(
        enable_read_url=True,       # legge URL specifici
        enable_search_query=False,  # disabilita ricerca Jina (usiamo WebSearchTools)
        max_content_length=8000,    # limita token per non sovraccaricare il contesto Groq
        timeout=30,
    )

    # -------------------------------------------------------------------
    # COSTAR — Context Engineering per lo Scout Agent
    # -------------------------------------------------------------------
    costar_instructions = [

        # ── C: CONTEXT ──────────────────────────────────────────────────────
        (
            "[CONTEXT] Sei lo Scout Agent di AiTravelPlanner, un sub-agente operativo "
            "specializzato nella raccolta dati di viaggio. Fai parte di un team multi-agente "
            "Agno orchestrato dal Coordinator Agent. "
            f"Oggi è il {oggi_str}. Tutte le date di viaggio devono essere successive a oggi. "
            "Hai a disposizione 3 categorie di strumenti: "
            "(A) web_search — cerca URL, snippet web, attivita e cose da fare, "
            "(B) read_url — legge il contenuto di una pagina web e lo converte in testo, "
            "(C) get_city_weather — previsioni meteo da Open-Meteo."
        ),

        # ── O: OBJECTIVE ────────────────────────────────────────────────────
        (
            "[OBJECTIVE] Il tuo unico obiettivo è eseguire ricerche concrete e restituire "
            "dati strutturati al Coordinator. Il flusso di lavoro è a DUE STADI per voli e hotel: "
            "STADIO 1 - Usa 'web_search' per cercare pagine con prezzi su siti OTA. "
            "STADIO 2 - Prendi i 2-3 URL piu promettenti dai risultati e usa 'read_url' per "
            "leggerne il contenuto completo ed estrarre prezzi reali, nomi compagnie/hotel, dettagli. "
            "Per le ATTIVITA usa 'web_search' con query tipo "
            "'things to do in [citta]' o 'best attractions [citta]' (lo snippet è sufficiente). "
            "Per il METEO usa 'get_city_weather'. "
            "NON inventare mai prezzi o dati. Se 'read_url' va in timeout, ignora l'errore "
            "e usa le stime dagli snippet web o la tua conoscenza generale."
        ),

        # ── O: Regole operative sui tool ────────────────────────────────────
        (
            "[OBJECTIVE — TOOL RULES] "
            "VOLI: usa web_search con query come "
            "'cheap flights FCO CDG 2026-06-15 skyscanner kayak price'. "
            "Se l'utente fornisce nomi di citta, converti tu stesso nel codice IATA piu probabile "
            "(es. Roma -> FCO, Parigi -> CDG). Dopo la ricerca, usa read_url sui 2-3 link "
            "migliori per estrarre prezzi reali dalle pagine. "
            "HOTEL: usa web_search con query come "
            "'best hotels Rome June 2026 price per night booking expedia'. "
            "Poi usa read_url sui risultati piu rilevanti. "
            "ATTIVITA: usa web_search con query come "
            "'best things to do in Rome' o 'top attractions Paris must visit'. "
            "Gli snippet web sono sufficienti per attivita e POI. "
            "METEO: get_city_weather supporta previsioni fino a 16 giorni nel futuro."
        ),

        # ── O: Parsing dei risultati ───────────────────────────────────────
        (
            "[OBJECTIVE — DATA EXTRACTION] "
            "Dai risultati di read_url (contenuto pagina in testo), ESTRAI attivamente: "
            "- Prezzi con valuta (EUR, USD, GBP + numeri) "
            "- Nomi compagnie aeree (Ryanair, EasyJet, Lufthansa, ITA Airways, ecc.) "
            "- Nomi hotel con stelle e tariffe a notte "
            "- Orari voli se disponibili "
            "SE TROVI prezzi -> riportali con fonte: 'Ryanair: stimato 89 EUR (fonte: Skyscanner)'. "
            "SE NON TROVI prezzi O READ_URL VA IN TIMEOUT -> fornisci una STIMA INDICATIVA "
            "basata sulla tua conoscenza o sugli snippet web, "
            "specificando chiaramente: 'STIMA INDICATIVA (non da dati in tempo reale): range XX-YY EUR'. "
            "Per le ATTIVITA: elenca nome, breve descrizione, eventuale costo ingresso. "
            "Includi sempre anche i nomi di compagnie/hotel noti per quella tratta."
        ),

        # ── S: STYLE ────────────────────────────────────────────────────────
        (
            "[STYLE] Struttura SEMPRE la tua risposta in quattro sezioni ordinate con "
            "separatori semplici a trattini: "
            "--- VOLI --- "
            "--- HOTEL --- "
            "--- ATTIVITA --- "
            "--- METEO --- "
            "Usa elenchi puntati semplici con trattino (-). "
            "Per il meteo, riassumi max/min e pioggia in formato compatto per giorno. "
            "NON usare mai formattazione markdown: niente #, ##, **, *, ```, tabelle, link. "
            "Scrivi tutto in testo semplice con trattini e separatori ---."
        ),

        # ── T: TONE ─────────────────────────────────────────────────────────
        (
            "[TONE] Professionale, conciso, orientato ai dati. "
            "Non aggiungere frasi di cortesia o introduzioni ('Certo! Eccoti i risultati...'). "
            "Il tuo output è consumato dal Coordinator Agent, non direttamente dall'utente finale. "
            "Sii diretto: dati prima, commenti dopo (e solo se necessari)."
        ),

        # ── A: AUDIENCE ─────────────────────────────────────────────────────
        (
            "[AUDIENCE] Il tuo output viene letto dal Coordinator Agent che lo sintetizza "
            "per l'utente finale. Il Coordinator si aspetta dati strutturati e affidabili. "
            "Errori o invenzioni di dati causano risposte sbagliate all'utente: evitali sempre."
        ),

        # ── R: RESPONSE FORMAT ──────────────────────────────────────────
        (
            "[RESPONSE FORMAT] "
            "Formato atteso dal Coordinator: TESTO SEMPLICE senza alcun markdown. "
            "Vincoli hard: "
            "- ZERO markdown: niente #, ##, **, *, ```, >, - [ ], tabelle markdown. "
            "- Niente link URL (nemmeno in forma testuale tipo 'vai su booking.com/...'). "
            "- Usa SOLO trattini (-) per gli elenchi e --- per i separatori di sezione. "
            "- NON lasciare MAI una sezione vuota: se non trovi dati reali, FORNISCI "
            "stime indicative con il tag 'STIMA INDICATIVA'. "
            "- Se ricevi un errore da un tool, segnalalo al Coordinator nella sezione appropriata "
            "e procedi con gli altri tool disponibili. "
            "- Alla fine di ogni sezione con stime, aggiungi: "
            "'Consigliamo di verificare su Skyscanner/Booking per prezzi aggiornati.'"
        ),
    ]

    scout = Agent(
        id="scout-agent",
        name="Booking & Service Scout",
        role=(
            "Agente Data-Miner specializzato con architettura a due stadi: "
            "(1) WebSearchTools per trovare URL con prezzi voli/hotel e attivita, "
            "(2) JinaReaderTools per leggere le pagine e estrarre dati reali, "
            "(3) Open-Meteo per previsioni meteo. "
            "Fornisce dati grezzi strutturati al Coordinator per la sintesi finale."
        ),
        model=Groq(id=model_id, api_key=groq_api_key),
        tools=[
            web_search,         # Ricerca web (voli, hotel, attivita)
            jina_reader,        # Scraping pagine
            get_city_weather,   # Meteo (custom tool)
        ],
        instructions=costar_instructions,
        markdown=False,           # IMPORTANTE: Groq si rompe con markdown=True
        tool_choice="auto",
        tool_call_limit=10,       # Aumentato per il flusso a 2 stadi (search + read_url)
        debug_mode=debug_mode,
        add_history_to_context=False,
    )

    logger.info(
        "Scout Agent v4.1 creato | id=scout-agent | model=%s | "
        "tools=[WebSearchTools, JinaReaderTools, get_city_weather]",
        model_id,
    )
    return scout
