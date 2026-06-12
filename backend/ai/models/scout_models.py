"""
Modelli Pydantic per l'output strutturato dello Scout Agent.

Lo Scout gestisce task eterogenei (voli, hotel, meteo, attività).
Il modello ScoutResponse è unificato con sezioni opzionali:
lo Scout popola solo le sezioni pertinenti alla richiesta corrente.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Voli
# ---------------------------------------------------------------------------
class ScaloDetail(BaseModel):
    """Dettagli di un singolo scalo intermedio."""
    aeroporto_codice: str = Field(description="Codice IATA dell'aeroporto di scalo (es. 'MXP')")
    aeroporto_nome: Optional[str] = Field(default=None, description="Nome completo dell'aeroporto di scalo")
    citta: Optional[str] = Field(default=None, description="Citta' dello scalo")
    durata_minuti: int = Field(description="Durata dell'attesa in minuti")
    overnight: bool = Field(default=False, description="True se lo scalo e' notturno")


class FlightOption(BaseModel):
    """Dettagli di una singola tratta di volo (andata o ritorno)."""
    compagnia: str = Field(description="Codice IATA della compagnia aerea (es. 'FR')")
    nome_compagnia: str = Field(description="Nome completo della compagnia aerea (es. 'Ryanair')")
    codice_volo: str = Field(description="Codice volo IATA (es. 'FR1234')")
    partenza: str = Field(description="Orario partenza in formato ISO 8601")
    aeroporto_partenza: str = Field(description="Codice IATA aeroporto di partenza")
    arrivo: str = Field(description="Orario arrivo in formato ISO 8601")
    aeroporto_arrivo: str = Field(description="Codice IATA aeroporto di arrivo")
    data: str = Field(description="Data del volo in formato YYYY-MM-DD")
    scali: int = Field(description="Numero di scali (0 = volo diretto)")
    dettaglio_scali: Optional[list[ScaloDetail]] = Field(default=None, description="Lista dettagli scali, solo se scali > 0")


class FlightItinerary(BaseModel):
    """Opzione di viaggio completa (sola andata o andata/ritorno)."""
    prezzo_totale_eur: float = Field(description="Prezzo totale per 1 passeggero in EUR")
    volo_andata: FlightOption = Field(description="Dettagli del volo di andata")
    volo_ritorno: Optional[FlightOption] = Field(default=None, description="Dettagli del volo di ritorno, se previsto")
    fonte: str = Field(description="Nome della fonte dati")


class FlightResults(BaseModel):
    itinerari: list[FlightItinerary] = Field(description="Opzioni di itinerario disponibili")


# ---------------------------------------------------------------------------
# Hotel
# ---------------------------------------------------------------------------
class HotelOption(BaseModel):
    """Singolo hotel trovato."""
    nome: str = Field(description="Nome dell'hotel")
    stelle: int = Field(description="Categoria stelle (3, 4 o 5)")
    descrizione: str = Field(description="Caratteristiche principali")
    fonte: str = Field(description="Nome della fonte")


class HotelResults(BaseModel):
    """Risultati ricerca hotel raggruppati per categoria."""
    hotel_5_stelle: list[HotelOption] = Field(description="2-3 hotel 5 stelle")
    hotel_4_stelle: list[HotelOption] = Field(description="2-3 hotel 4 stelle")
    hotel_3_stelle: list[HotelOption] = Field(description="2-3 hotel 3 stelle")


# ---------------------------------------------------------------------------
# Attività
# ---------------------------------------------------------------------------
class ActivityItem(BaseModel):
    """Singola attività o attrazione."""
    nome: str = Field(description="Nome dell'attrazione o attività")
    descrizione: str = Field(description="Breve descrizione")


# ---------------------------------------------------------------------------
# Meteo
# ---------------------------------------------------------------------------
class WeatherDay(BaseModel):
    """Previsione meteo per un singolo giorno."""
    data: str = Field(description="Data in formato YYYY-MM-DD")
    temp_max_c: float = Field(description="Temperatura massima in °C")
    temp_min_c: float = Field(description="Temperatura minima in °C")
    precipitazione_mm: float = Field(description="Precipitazioni in mm")
    tipologia: str = Field(description="'Previsione reale' o 'Media climatica storica'")


# ---------------------------------------------------------------------------
# Risposta unificata Scout
# ---------------------------------------------------------------------------
class ScoutResponse(BaseModel):
    """Output strutturato completo dello Scout Agent.
    Popola solo le sezioni richieste dal Coordinator."""
    voli: Optional[FlightResults] = Field(default=None, description="Popola solo se richiesto")
    hotel: Optional[HotelResults] = Field(default=None, description="Popola solo se richiesto")
    attivita: Optional[list[ActivityItem]] = Field(default=None, description="Popola solo se richiesto")
    meteo: Optional[list[WeatherDay]] = Field(default=None, description="Popola solo se richiesto")
