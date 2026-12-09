"""
Calibrazione locale delle temperature previste.

I modelli globali/regionali hanno uno scarto sistematico rispetto alla stazione (qui: massime
previste 1,5-2,5 °C più basse del reale). Una volta al giorno si confrontano le previsioni
"del giorno prima" degli ultimi 30 giorni (Open-Meteo Previous Runs) con le misure della
stazione e si ricava, per ogni modello e per ogni ora locale, lo scarto medio modello-stazione.
forecast_service lo sottrae alle temperature orarie prima di combinare i modelli.
"""
import json
import logging
import os
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

from backend.config import settings

logger = logging.getLogger("weather_hub.forecast_calibration")

PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
PAST_DAYS = 30
CACHE_TTL = 24 * 3600
MIN_SAMPLES_PER_HOUR = 12      # sotto questa soglia l'ora non viene corretta
MAX_BIAS_C = 4.0               # correzione massima applicata
STATION_WINDOW_MIN = 10        # la misura "delle HH:00" è la media delle letture entro ±10 minuti


def compute_hourly_bias(times_utc: List[str], model_temps: List[Optional[float]],
                        station_temps: Dict[datetime, float], tz) -> Dict[int, float]:
    """Scarto medio (modello - stazione) per ora locale 0-23, solo per le ore con abbastanza campioni."""
    diffs: Dict[int, List[float]] = defaultdict(list)
    for t_str, model in zip(times_utc, model_temps):
        if model is None:
            continue
        try:
            t = datetime.strptime(t_str, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        station = station_temps.get(t)
        if station is None:
            continue
        diffs[t.astimezone(tz).hour].append(model - station)
    return {
        hour: round(max(-MAX_BIAS_C, min(MAX_BIAS_C, sum(v) / len(v))), 2)
        for hour, v in diffs.items() if len(v) >= MIN_SAMPLES_PER_HOUR
    }


def station_hourly_temps(days: int = PAST_DAYS + 1) -> Dict[datetime, float]:
    """Temperatura della stazione alle ore intere (UTC): media delle letture entro ±10 minuti."""
    from backend.database import get_connection
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT timestamp, temp_c FROM weather_records WHERE timestamp >= ? AND temp_c IS NOT NULL",
            (since,),
        ).fetchall()
    finally:
        conn.close()
    buckets: Dict[datetime, List[float]] = defaultdict(list)
    for ts, temp in rows:
        try:
            t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        hour = (t + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
        if abs((t - hour).total_seconds()) <= STATION_WINDOW_MIN * 60:
            buckets[hour.astimezone(timezone.utc)].append(float(temp))
    return {h: sum(v) / len(v) for h, v in buckets.items()}


class ForecastCalibration:
    def __init__(self):
        self._bias: Dict[str, Dict[int, float]] = {}
        self._models_key = ""
        self._fetched = 0.0
        self._attempt = 0.0
        self._loading = False
        self._loaded_disk = False

    @property
    def _cache_file(self) -> str:
        return os.path.join(settings.DATA_DIR, "forecast_calibration.json")

    def get_bias(self, models: List[str]) -> Dict[str, Dict[int, float]]:
        """Scarti per modello e ora locale (dalla cache); si aggiorna in background quando scadono."""
        if not settings.FORECAST_CALIBRATION_ENABLED:
            return {}
        if not self._loaded_disk:
            self._loaded_disk = True
            try:
                with open(self._cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._bias = {m: {int(h): float(b) for h, b in hours.items()}
                              for m, hours in (data.get("bias") or {}).items()}
                self._models_key = data.get("models") or ""
                self._fetched = float(data.get("fetched") or 0)
            except FileNotFoundError:
                pass
            except Exception as e:
                logger.warning(f"Cache calibrazione non leggibile: {e}")
        now = time.time()
        key = ",".join(models)
        expired = now - self._fetched > CACHE_TTL or key != self._models_key
        if expired and not self._loading and now - self._attempt > 900:
            self._loading = True
            self._attempt = now
            threading.Thread(target=self.refresh, args=(list(models),), daemon=True).start()
        return self._bias

    def refresh(self, models: List[str]) -> None:
        try:
            station = station_hourly_temps()
            if len(station) < 24 * 7:
                logger.info("Calibrazione previsioni rimandata: storico della stazione insufficiente")
                return
            resp = requests.get(PREVIOUS_RUNS_URL, params={
                "latitude": settings.LATITUDE, "longitude": settings.LONGITUDE, "elevation": settings.ELEVATION,
                "hourly": "temperature_2m_previous_day1", "models": ",".join(models),
                "past_days": PAST_DAYS, "forecast_days": 1, "timezone": "GMT",
            }, timeout=30, headers={"User-Agent": "WeatherHub/1.0"})
            resp.raise_for_status()
            hourly = resp.json().get("hourly") or {}
            times = hourly.get("time") or []
            tz = settings.get_tz()
            bias: Dict[str, Dict[int, float]] = {}
            for m in models:
                series = hourly.get(f"temperature_2m_previous_day1_{m}")
                if series is None and len(models) == 1:
                    series = hourly.get("temperature_2m_previous_day1")
                if series:
                    b = compute_hourly_bias(times, series, station, tz)
                    if b:
                        bias[m] = b
            self._bias, self._models_key, self._fetched = bias, ",".join(models), time.time()
            os.makedirs(settings.DATA_DIR, exist_ok=True)
            with open(self._cache_file, "w", encoding="utf-8") as f:
                json.dump({"bias": bias, "models": self._models_key, "fetched": self._fetched}, f)
            summary = ", ".join(f"{m} {sum(b.values()) / len(b):+.1f}°C" for m, b in bias.items())
            logger.info(f"Calibrazione temperature aggiornata (scarto medio modello-stazione: {summary or 'n/d'})")
        except Exception as e:
            logger.error(f"Calibrazione previsioni non aggiornata: {e}")
        finally:
            self._loading = False


forecast_calibration = ForecastCalibration()
