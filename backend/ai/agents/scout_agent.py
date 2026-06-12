"""
Scout Agent — Booking & Service Scout
============================================
Architettura:
  - Voli:         fli Python API (SearchFlights), output JSON strutturato (FlightResults)
  - Hotel:        WebSearchTools (Brave)
  - Attivita/POI: WebSearchTools (Brave)
  - Meteo:        Open-Meteo
"""

from __future__ import annotations

import json
import os
import logging
from datetime import date

import requests
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.websearch import WebSearchTools
from dotenv import load_dotenv

# fli Python API — nessun subprocess
from fli.models import (
    Airport,
    FlightSearchFilters,
    FlightSegment,
    Layover,
    PassengerInfo,
    SeatType,
    MaxStops,
    SortBy,
    TripType,
)
from fli.models.airline import AIRLINE_NAMES
from fli.search import SearchFlights

from ai.prompts.scout import (
    build_scout_instructions,
    build_search_flights_instructions,
)

# NOTA: aggiusta il path se scout_models.py si trova altrove nel tuo progetto
# (es. ai.models.scout_models, app.models.scout_models, ecc.)
from ai.models.scout_models import FlightOption, FlightItinerary, FlightResults, ScaloDetail

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
SCOUT_MODEL_ID = os.getenv("SCOUT_MODEL", "")

GEOCODING_API     = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API      = "https://api.open-meteo.com/v1/forecast"
CLIMATE_API       = "https://climate-api.open-meteo.com/v1/climate"
MAX_FORECAST_DAYS = 16

search_flights_instructions = build_search_flights_instructions()

# ---------------------------------------------------------------------------
# Costanti mapping
# ---------------------------------------------------------------------------
_STOPS_MAP: dict[str, MaxStops] = {
    "0":            MaxStops.NON_STOP,
    "NON_STOP":     MaxStops.NON_STOP,
    "1":            MaxStops.ONE_STOP_OR_FEWER,
    "ONE_STOP":     MaxStops.ONE_STOP_OR_FEWER,
    "ANY":          MaxStops.ANY,
    "2":            MaxStops.TWO_OR_FEWER_STOPS,
    "TWO_PLUS_STOPS": MaxStops.TWO_OR_FEWER_STOPS,
}

_CABIN_MAP: dict[str, SeatType] = {
    "ECONOMY":          SeatType.ECONOMY,
    "PREMIUM_ECONOMY":  SeatType.PREMIUM_ECONOMY,
    "BUSINESS":         SeatType.BUSINESS,
    "FIRST":            SeatType.FIRST,
}

_MAX_OPTIONS = 5


# ===========================================================================
# TOOL — Meteo
# ===========================================================================
@tool(name="get_city_weather", show_result=True)
def get_city_weather(city: str, start_date: str, end_date: str) -> str:
    """Restituisce previsioni meteo reali o medie climatiche storiche per una citta'.
    Parametro city in inglese, formato 'City Name, Country' (es. 'Rome, Italy').
    start_date e end_date in formato YYYY-MM-DD.
    Se il tool fallisce o non ci sono risultati, informa che non sei riuscito a trovare le previsioni meteo (NON usare web_search come fallback)."""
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
# TOOL — Voli (fli Python API, nessun subprocess)
# ===========================================================================
@tool(name="search_flights", show_result=True, instructions=search_flights_instructions)
def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str = None,
    max_stops: str = "NON_STOP",
    cabin_class: str = "ECONOMY",
) -> str:
    """Cerca voli reali tramite la libreria fli (Google Flights API diretta).
    Regole fisse: sort CHEAPEST, 1 passeggero adulto.
    Parametri stops: '0'=NON_STOP, '1'=ONE_STOP, 'ANY'=qualsiasi (default 'NON_STOP').
    cabin_class: 'ECONOMY'|'PREMIUM_ECONOMY'|'BUSINESS'|'FIRST' (default 'ECONOMY').
    Output: JSON FlightResults con schema {itinerari: [FlightItinerary...]}.
    Ogni FlightItinerary contiene: prezzo_totale_eur, volo_andata, volo_ritorno (opzionale), fonte.
    NOTA round-trip: Il prezzo è il totale andata e ritorno per persona."""

    def _error(msg: str) -> str:
        return json.dumps({"error": True, "message": msg})

    # --- Lookup aeroporti ---
    try:
        origin_ap = Airport[origin.strip().upper()]
        dest_ap   = Airport[destination.strip().upper()]
    except KeyError as exc:
        return _error(f"Codice aeroporto non riconosciuto: {exc}. Usa codici IATA (es. FCO, LHR, JFK).")

    # --- Trip type e segmenti ---
    is_roundtrip = bool(return_date)
    trip_type    = TripType.ROUND_TRIP if is_roundtrip else TripType.ONE_WAY

    segments = [
        FlightSegment(
            departure_airport=[[origin_ap, 0]],
            arrival_airport=[[dest_ap, 0]],
            travel_date=departure_date,
        )
    ]
    if is_roundtrip:
        segments.append(
            FlightSegment(
                departure_airport=[[dest_ap, 0]],
                arrival_airport=[[origin_ap, 0]],
                travel_date=return_date,
            )
        )

    # --- Builder filtri ---
    stops_enum = _STOPS_MAP.get(max_stops.strip().upper(), MaxStops.ANY)
    cabin_enum = _CABIN_MAP.get(cabin_class.strip().upper(), SeatType.ECONOMY)

    def _build_filters(stops_override: MaxStops | None = None) -> FlightSearchFilters:
        return FlightSearchFilters(
            trip_type=trip_type,
            passenger_info=PassengerInfo(adults=1),
            flight_segments=segments,
            stops=stops_override if stops_override is not None else stops_enum,
            seat_type=cabin_enum,
            sort_by=SortBy.CHEAPEST,
        )

    # --- Ricerca con fallback automatico ---
    raw_results = None

    try:
        filters    = _build_filters()
        raw_results = SearchFlights().search(filters)
        logger.info(f"[Voli] Primo tentativo: {len(raw_results) if raw_results else 0} risultati")
    except Exception as exc:
        logger.error(f"[Voli] Primo tentativo fallito: {exc}")

    # Fallback: rilassa stops → ANY (solo se non era gia' ANY)
    if not raw_results and stops_enum != MaxStops.ANY:
        logger.info("[Voli] Fallback: secondo tentativo con stops=ANY")
        try:
            raw_results = SearchFlights().search(_build_filters(stops_override=MaxStops.ANY))
            logger.info(f"[Voli] Secondo tentativo: {len(raw_results) if raw_results else 0} risultati")
        except Exception as exc:
            logger.error(f"[Voli] Secondo tentativo fallito: {exc}")

    # Nessun risultato dopo entrambi i tentativi
    if not raw_results:
        return FlightResults(itinerari=[]).model_dump_json()

    # --- Helper: dettaglio scali (strutturato) ---
    def _build_layover_details(result) -> list[ScaloDetail] | None:
        """Converte i Layover di fli in lista di ScaloDetail.
        Usa result.layovers (ricco) se disponibile, fallback ai legs."""
        if result.layovers:
            return [
                ScaloDetail(
                    aeroporto_codice=lv.airport.name.removeprefix("_") if hasattr(lv.airport, "name") else str(lv.airport),
                    aeroporto_nome=lv.airport_name,
                    citta=lv.city,
                    durata_minuti=int(lv.duration),
                    overnight=lv.overnight,
                )
                for lv in result.layovers
            ]
        # Fallback: calcola dagli intervalli tra legs
        legs = result.legs
        if len(legs) <= 1:
            return None
        details = []
        for i in range(len(legs) - 1):
            ap = legs[i].arrival_airport
            ap_code = ap.name.removeprefix("_") if hasattr(ap, "name") else str(ap)
            wait = legs[i + 1].departure_datetime - legs[i].arrival_datetime
            details.append(
                ScaloDetail(
                    aeroporto_codice=ap_code,
                    aeroporto_nome=getattr(legs[i], "arrival_airport_name", None),
                    citta=None,
                    durata_minuti=int(wait.total_seconds() // 60),
                    overnight=False,
                )
            )
        return details or None

    # --- Helper: nome compagnia completo ---
    def _airline_full_name(airline) -> str:
        """Restituisce il nome completo della compagnia dal suo Enum."""
        if airline is None:
            return "N/D"
        code = airline.name.removeprefix("_")
        # Airline.value contiene il nome completo
        return airline.value or AIRLINE_NAMES.get(code, code)

    # --- Helper: FlightResult → FlightOption ---
    def _to_option(result) -> FlightOption:
        legs  = result.legs
        first = legs[0]
        last  = legs[-1]

        # Compagnia: preferisce primary_airline, fallback a primo leg
        airline = result.primary_airline or (first.airline if first.airline else None)
        codice_iata = airline.name.removeprefix("_") if airline else "N/D"
        nome_completo = _airline_full_name(airline)

        dep_ap = first.departure_airport
        arr_ap = last.arrival_airport

        return FlightOption(
            compagnia=codice_iata,
            nome_compagnia=nome_completo,
            codice_volo=first.flight_number or "N/D",
            partenza=first.departure_datetime.isoformat(),
            aeroporto_partenza=dep_ap.name.removeprefix("_") if hasattr(dep_ap, "name") else str(dep_ap),
            arrivo=last.arrival_datetime.isoformat(),
            aeroporto_arrivo=arr_ap.name.removeprefix("_") if hasattr(arr_ap, "name") else str(arr_ap),
            data=first.departure_datetime.strftime("%Y-%m-%d"),
            scali=int(result.stops),
            dettaglio_scali=_build_layover_details(result),
        )

    # --- Mapping risultati ---
    itinerari = []
    if not is_roundtrip:
        # One-way: list[FlightResult]
        for r in raw_results[:_MAX_OPTIONS]:
            itinerari.append(
                FlightItinerary(
                    prezzo_totale_eur=float(r.price) if r.price is not None else 0.0,
                    volo_andata=_to_option(r),
                    volo_ritorno=None,
                    fonte="Google Flights",
                )
            )
    else:
        # Round-trip: list[tuple[FlightResult, FlightResult]]
        for out_result, ret_result in raw_results[:_MAX_OPTIONS]:
            itinerari.append(
                FlightItinerary(
                    prezzo_totale_eur=float(out_result.price) if out_result.price is not None else 0.0,
                    volo_andata=_to_option(out_result),
                    volo_ritorno=_to_option(ret_result),
                    fonte="Google Flights",
                )
            )

    output = FlightResults(itinerari=itinerari)

    return output.model_dump_json()


# ===========================================================================
# Factory
# ===========================================================================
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