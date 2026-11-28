"""
VMC / ventilazione meccanica (entità `fan.*` di Home Assistant, es. Helty Flow Plus).

Le integrazioni Helty di Home Assistant ("Helty Flow" locale e "Helty Flow Cloud") creano per
ogni unità un'entità fan con 4 velocità (25/50/75/100%) e i preset boost, notte e free cooling,
più sensori dello stesso dispositivo: temperatura interna/esterna, umidità interna e allarme filtro.
Qui li riuniamo in una sola scheda, abbinandoli per prefisso dell'entity_id.
"""

from typing import Any, Dict, Optional

PRESET_LABELS = {
    "boost": "Boost",
    "night": "Notte",
    "free_cooling": "Free cooling",
    "free cooling": "Free cooling",
    "sleep": "Notte",
    "auto": "Auto",
}

_SUFFIXES = ("_ventilation", "_ventilazione", "_fan", "_ventola")
_OUTDOOR = ("outdoor", "outside", "external", "esterna", "esterno")
_FILTER = ("filter", "filtro")
_VMC_HINTS = ("helty", "vmc", "flow", "ventilaz", "ventilation", "recuperator")


def _device_prefix(entity_id: str) -> str:
    obj = entity_id.split(".", 1)[-1]
    for suffix in _SUFFIXES:
        if obj.endswith(suffix) and len(obj) > len(suffix):
            return obj[: -len(suffix)]
    return obj


def _num(state_obj: Dict[str, Any]) -> Optional[float]:
    try:
        return round(float(state_obj.get("state")), 1)
    except (TypeError, ValueError):
        return None


def preset_label(preset: Optional[str]) -> Optional[str]:
    if not preset:
        return None
    return PRESET_LABELS.get(str(preset).lower(), str(preset).replace("_", " ").capitalize())


def is_auto_switch(state_obj: Dict[str, Any]) -> bool:
    """Switch Auto/Pannello delle VMC: compaiono dentro la scheda della ventola, non come prese a sé."""
    attrs = state_obj.get("attributes", {})
    return bool(attrs.get("vmc_auto") or attrs.get("vmc_panel"))


def is_vmc(entity_id: str, state_obj: Dict[str, Any]) -> bool:
    """Una fan con preset (boost/notte...) o col nome da VMC: la trattiamo come ventilazione meccanica."""
    attrs = state_obj.get("attributes", {})
    text = f"{entity_id} {attrs.get('friendly_name', '')}".lower()
    return bool(attrs.get("preset_modes")) or any(h in text for h in _VMC_HINTS)


def related_sensors(entity_id: str, entities: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Sensori dello stesso apparecchio (stesso prefisso): temperature, umidità, filtro."""
    prefix = _device_prefix(entity_id) + "_"
    out: Dict[str, Any] = {}
    for eid, st in entities.items():
        domain, _, obj = eid.partition(".")
        if domain not in ("sensor", "binary_sensor") or not obj.startswith(prefix):
            continue
        attrs = st.get("attributes", {})
        dev_class = str(attrs.get("device_class") or "").lower()
        unit = str(attrs.get("unit_of_measurement") or "")
        text = f"{obj} {attrs.get('friendly_name', '')}".lower()

        if domain == "binary_sensor":
            if any(k in text for k in _FILTER):
                state = str(st.get("state") or "").lower()
                out["filter_alarm"] = True if state == "on" else (False if state == "off" else None)
            continue

        if dev_class == "temperature" or unit in ("°C", "°F"):
            key = "temp_outdoor" if any(k in text for k in _OUTDOOR) else "temp_indoor"
            out.setdefault(key, _num(st))
        elif dev_class == "humidity" or (unit == "%" and ("humid" in text or "umidit" in text)):
            out.setdefault("humidity", _num(st))
        elif unit == "m³" and any(k in text for k in _FILTER):
            out["filter_air_m3"] = _num(st)
    return out


def vmc_fields(entity_id: str, state_obj: Dict[str, Any], entities: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Campi extra per la scheda VMC: velocità 1-4, preset, sensori abbinati e testo di stato."""
    attrs = state_obj.get("attributes", {})
    state_str = str(state_obj.get("state") or "").lower()
    is_on = state_str == "on"

    step = attrs.get("percentage_step") or 25
    try:
        speed_count = max(1, round(100 / float(step)))
    except (TypeError, ValueError, ZeroDivisionError):
        speed_count = 4
    pct = attrs.get("percentage")
    speed = None
    if is_on and isinstance(pct, (int, float)) and pct > 0:
        speed = max(1, min(speed_count, round(pct * speed_count / 100)))

    preset = attrs.get("preset_mode") if is_on else None
    fields: Dict[str, Any] = {
        "fan_percentage": pct if is_on else 0,
        "fan_speed_level": speed,
        "fan_speed_count": speed_count,
        "preset_mode": preset,
        "preset_label": preset_label(preset),
        "preset_modes": list(attrs.get("preset_modes") or []),
    }
    fields.update(related_sensors(entity_id, entities))

    # Switch "Auto" creato dal componente helty_auto in Home Assistant (stato = ultimo comando inviato)
    auto_id = f"switch.{entity_id.split('.', 1)[1]}_auto"
    auto_state = entities.get(auto_id)
    fields["auto_entity_id"] = auto_id if auto_state else None
    fields["auto"] = bool(auto_state and str(auto_state.get("state")).lower() == "on")
    # Switch "Pannello" (display e LED): stato = ultimo comando inviato, di base acceso
    panel_id = f"switch.{entity_id.split('.', 1)[1]}_pannello"
    panel_state = entities.get(panel_id)
    fields["panel_entity_id"] = panel_id if panel_state else None
    fields["panel_on"] = not (panel_state and str(panel_state.get("state")).lower() == "off")

    parts = []
    if state_str in ("unavailable", "unknown"):
        parts.append("Non disponibile")
    elif not is_on:
        parts.append("Spenta")
    elif fields["auto"]:
        parts.append(f"Auto • Velocità {speed}" if speed else "Auto")
    elif preset:
        parts.append(fields["preset_label"])
    elif speed:
        parts.append(f"Velocità {speed}")
    else:
        parts.append("Accesa")
    if fields.get("temp_indoor") is not None:
        parts.append(f"{fields['temp_indoor']}°C")
    if fields.get("humidity") is not None:
        parts.append(f"{fields['humidity']:.0f}%")
    if fields.get("filter_alarm"):
        parts.append("⚠️ Filtro")
    fields["status_text"] = " • ".join(parts)
    return fields
