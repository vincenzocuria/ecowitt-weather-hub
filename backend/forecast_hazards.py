"""
Fenomeni particolari nelle previsioni: gelo e freddo intenso, caldo estremo, vento forte,
pioggia abbondante, temporali, neve, nebbia, UV e sbalzi termici da un giorno all'altro.

Per ogni giorno restituisce un elenco di fenomeni con livello 1 (attenzione), 2 (forte)
o 3 (estremo). Lavora sulle ore già elaborate da forecast_service (mediana dei modelli,
temperature calibrate sulla stazione), quindi non fa richieste di rete.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from backend.config import settings

LEVEL_LABELS = {1: "Attenzione", 2: "Forte", 3: "Estremo"}
LEVEL_CLASSES = {1: "attenzione", 2: "forte", 3: "estremo"}

THUNDER_CODES = {95, 96, 99}
HAIL_CODES = {96, 99}
SNOW_CODES = {71, 73, 75, 77, 85, 86}
FOG_CODES = {45, 48}

# Da soli, a livello "attenzione", compaiono nelle previsioni ma non fanno partire una notifica
BADGE_ONLY_AT_ATTENTION = {"uv", "fog", "swing"}


def _level(value: float, steps: List[float], reverse: bool = False) -> int:
    """Livello 0-3 in base a tre soglie crescenti (o decrescenti con reverse)."""
    lvl = 0
    for i, thr in enumerate(steps, start=1):
        if (value <= thr) if reverse else (value >= thr):
            lvl = i
    return lvl


def _span(hours: List[Dict[str, Any]]) -> str:
    """Fascia oraria coperta dalle ore indicate, es. 'tra le 14 e le 18'."""
    if not hours:
        return ""
    first, last = hours[0]["hour_label"][:2], hours[-1]["hour_label"][:2]
    return f"verso le {int(first)}" if first == last else f"tra le {int(first)} e le {int(last)}"


def _hazard(kind: str, level: int, icon: str, title: str, detail: str) -> Dict[str, Any]:
    return {
        "type": kind,
        "level": level,
        "level_label": LEVEL_LABELS[level],
        "level_class": LEVEL_CLASSES[level],
        "icon": icon,
        "title": title,
        "detail": detail,
        "notify": level >= 2 or kind not in BADGE_ONLY_AT_ATTENTION,
    }


def detect_day_hazards(day: Dict[str, Any], hours: List[Dict[str, Any]],
                       prev_day: Optional[Dict[str, Any]] = None,
                       partial: bool = False) -> List[Dict[str, Any]]:
    """
    Fenomeni particolari di un giorno.
    hours: le ore del giorno ancora da venire (per oggi, quelle passate vanno escluse).
    prev_day: il giorno precedente, per riconoscere crolli e impennate di temperatura.
    partial: il giorno è già in corso. Contano solo le ore rimaste, così la sera non si
             segnala più il caldo del pomeriggio o la pioggia del mattino.
    """
    s = settings
    out: List[Dict[str, Any]] = []
    t_min, t_max = day.get("temp_min"), day.get("temp_max")
    normal = day.get("normal") or {}
    # La massima è ancora da venire? (giorno intero, oppure prima delle 14)
    max_ahead = not partial or any(h["hour_label"][:2] == "14" for h in hours)
    if not max_ahead:
        t_max = None
    if partial:
        t_min = None

    # --- Freddo e gelo -------------------------------------------------------
    temps = [h for h in hours if h.get("temp_c") is not None]
    coldest = min(temps, key=lambda h: h["temp_c"]) if temps else None
    low = coldest["temp_c"] if coldest else t_min
    if low is not None:
        lvl = _level(low, [s.FORECAST_COLD_ATTENTION_C, s.FORECAST_COLD_STRONG_C, s.FORECAST_COLD_EXTREME_C], reverse=True)
        if lvl:
            when = f" {_span([coldest])}" if coldest else ""
            title = {1: "Freddo intenso", 2: "Gelo", 3: "Gelo estremo"}[lvl]
            out.append(_hazard("cold", lvl, "🥶" if lvl == 1 else "❄️", title,
                               f"Minima prevista {low:g} °C{when}"))
    if not any(h["type"] == "cold" for h in out) and t_max is not None and normal.get("tmax") is not None:
        gap = normal["tmax"] - t_max
        if gap >= s.FORECAST_TEMP_ANOMALY_C:
            out.append(_hazard("cold", 1, "🥶", "Molto più freddo della norma",
                               f"Massima {t_max:g} °C, {gap:.0f} °C sotto la media del periodo"))

    # --- Caldo ---------------------------------------------------------------
    hottest = max(temps, key=lambda h: h["temp_c"]) if temps else None
    high = max(v for v in (t_max, hottest["temp_c"] if hottest else None) if v is not None) if (t_max is not None or hottest) else None
    if high is not None:
        lvl = _level(high, [s.FORECAST_HEAT_ATTENTION_C, s.FORECAST_HEAT_STRONG_C, s.FORECAST_HEAT_EXTREME_C])
        if lvl:
            feels = max((h["apparent_temp_c"] for h in hours if h.get("apparent_temp_c") is not None), default=None)
            extra = f", percepita fino a {feels:g} °C" if feels is not None and feels >= high + 2 else ""
            title = {1: "Caldo intenso", 2: "Caldo molto forte", 3: "Caldo estremo"}[lvl]
            out.append(_hazard("heat", lvl, "🥵" if lvl == 1 else "🔥", title, f"Massima prevista {high:g} °C{extra}"))
        elif t_max is not None and normal.get("tmax") is not None and t_max - normal["tmax"] >= s.FORECAST_TEMP_ANOMALY_C:
            out.append(_hazard("heat", 1, "🌡️", "Molto più caldo della norma",
                               f"Massima {t_max:g} °C, {t_max - normal['tmax']:.0f} °C sopra la media del periodo"))
    if t_min is not None and t_min >= s.SUPER_TROPICAL_NIGHT_TEMP_THRESHOLD_C:
        out.append(_hazard("heat_night", 1, "🌙", "Notte molto calda", f"La minima non scende sotto {t_min:g} °C"))

    # --- Vento ---------------------------------------------------------------
    gusty = [h for h in hours if (h.get("wind_gust_kmh") or 0) >= s.FORECAST_GUST_ATTENTION_KMH]
    if gusty:
        peak = max(gusty, key=lambda h: h["wind_gust_kmh"])
        lvl = _level(peak["wind_gust_kmh"], [s.FORECAST_GUST_ATTENTION_KMH, s.FORECAST_GUST_STRONG_KMH, s.FORECAST_GUST_EXTREME_KMH])
        title = {1: "Vento forte", 2: "Burrasca", 3: "Tempesta di vento"}[lvl]
        out.append(_hazard("wind", lvl, "💨" if lvl < 3 else "🌪️", title,
                           f"Raffiche di {peak.get('wind_dir_name') or 'vento'} fino a {round(peak['wind_gust_kmh'])} km/h {_span(gusty)}"))

    # --- Pioggia abbondante --------------------------------------------------
    wet_all = [h for h in hours if (h.get("rain_mm") or 0) > 0]
    day_mm = round(sum(h["rain_mm"] for h in wet_all), 1) if partial else (day.get("rain_sum_mm") or 0.0)
    wet = [h for h in hours if (h.get("rain_mm") or 0) >= 0.2]
    peak_mm = max((h["rain_mm"] for h in wet), default=0.0)
    lvl = max(_level(day_mm, [s.FORECAST_RAIN_DAY_ATTENTION_MM, s.FORECAST_RAIN_DAY_STRONG_MM, s.FORECAST_RAIN_DAY_EXTREME_MM]),
              _level(peak_mm, [s.FORECAST_RAIN_HOUR_ATTENTION_MM, s.FORECAST_RAIN_HOUR_STRONG_MM, s.FORECAST_RAIN_HOUR_EXTREME_MM]))
    if lvl:
        title = {1: "Pioggia abbondante", 2: "Pioggia molto forte", 3: "Nubifragio"}[lvl]
        rate = f", fino a {peak_mm:g} mm in un'ora" if peak_mm >= s.FORECAST_RAIN_HOUR_ATTENTION_MM else ""
        span = f" {_span(wet)}" if wet else ""
        out.append(_hazard("rain", lvl, "🌧️" if lvl == 1 else "🌊", title, f"Attesi circa {day_mm:g} mm{span}{rate}"))

    # --- Temporali, neve, nebbia --------------------------------------------
    storms = [h for h in hours if h.get("weather_code") in THUNDER_CODES]
    if storms:
        hail = any(h["weather_code"] in HAIL_CODES for h in storms)
        out.append(_hazard("thunder", 2 if hail else 1, "⛈️",
                           "Temporali con grandine" if hail else "Temporali", f"Possibili {_span(storms)}"))
    snow = [h for h in hours if h.get("weather_code") in SNOW_CODES]
    if snow:
        out.append(_hazard("snow", 2, "🌨️", "Neve", f"Possibile {_span(snow)}"))
    fog = [h for h in hours if h.get("weather_code") in FOG_CODES]
    if len(fog) >= 3:
        out.append(_hazard("fog", 1, "🌫️", "Nebbia", f"Visibilità ridotta {_span(fog)}"))

    # --- UV ------------------------------------------------------------------
    uv = (day.get("uv_max") or 0.0) if max_ahead else 0.0
    lvl = _level(uv, [s.UV_EXTREME_THRESHOLD, 11, 13])
    if lvl:
        out.append(_hazard("uv", min(lvl, 2), "☀️", "UV estremo" if lvl >= 2 else "UV molto alto",
                           f"Indice UV fino a {uv:g}: protezione nelle ore centrali"))

    # --- Sbalzo termico rispetto al giorno prima -----------------------------
    if prev_day and t_max is not None and prev_day.get("temp_max") is not None:
        delta = t_max - prev_day["temp_max"]
        if abs(delta) >= s.FORECAST_TEMP_SWING_C:
            if delta < 0:
                out.append(_hazard("swing", 1, "📉", "Crollo delle temperature",
                                   f"Massima di {abs(delta):.0f} °C più bassa del giorno prima"))
            else:
                out.append(_hazard("swing", 1, "📈", "Impennata delle temperature",
                                   f"Massima di {delta:.0f} °C più alta del giorno prima"))

    out.sort(key=lambda h: -h["level"])
    return out


def attach_hazards(days: List[Dict[str, Any]], all_hours: List[Dict[str, Any]], now_dt: datetime) -> None:
    """Aggiunge a ogni giorno la chiave "hazards"; per oggi considera solo le ore ancora da venire."""
    window_start = now_dt.replace(minute=0, second=0, microsecond=0)
    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for h in all_hours:
        iso = h.get("iso_time") or ""
        try:
            if datetime.strptime(iso, "%Y-%m-%dT%H:%M") < window_start:
                continue
        except ValueError:
            continue
        by_date.setdefault(iso[:10], []).append(h)

    today_str = now_dt.strftime("%Y-%m-%d")
    prev: Optional[Dict[str, Any]] = None
    for day in days:
        # Subito dopo mezzanotte la previsione in cache parte ancora da ieri: i giorni passati non si segnalano
        if str(day.get("date") or "") < today_str:
            day["hazards"] = []
            prev = day
            continue
        try:
            day["hazards"] = detect_day_hazards(day, by_date.get(day.get("date"), []), prev,
                                                partial=day.get("date") == today_str)
        except Exception:
            day["hazards"] = []
        prev = day


def upcoming_hazards(days: List[Dict[str, Any]], now_dt: datetime, max_days: int = 2) -> List[Dict[str, Any]]:
    """Fenomeni di oggi e domani, ognuno con il giorno a cui si riferisce, dal più grave."""
    today_str = now_dt.strftime("%Y-%m-%d")
    out = []
    for day in [d for d in (days or []) if str(d.get("date") or "") >= today_str][:max_days]:
        for h in day.get("hazards") or []:
            out.append(dict(h, date=day.get("date"), day_name=day.get("day_name")))
    out.sort(key=lambda h: -h["level"])
    return out
