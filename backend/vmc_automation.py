"""Automazione intelligente delle VMC (Helty Flow via Home Assistant).

Le ventole restano accese H24; ogni minuto si decide la modalità giusta per ciascuna, in ordine
di priorità:
1. umidità alta (sopra la soglia, con isteresi) -> velocità alta (più bassa di notte, per il rumore),
   ma solo se serve davvero: l'aria fuori deve essere più secca (punto di rugiada della stazione
   Ecowitt) e la spinta deve far scendere l'umidità; se dopo un po' non scende, si lascia perdere
   per qualche ora invece di girare a vuoto
2. free cooling: dentro caldo e fuori più fresco -> aria fresca senza recupero di calore
3. fascia notte -> modalità Notte (silenziosa)
4. spinta prima e dopo la notte -> velocità più alta: si cambia l'aria della camera prima di
   dormire e si smaltisce l'umidità/CO2 accumulata nella notte, così la notte resta silenziosa
5. giorno -> velocità scelta (di solito 2)

Un comando parte solo quando la modalità giusta cambia, per non tempestare il cloud Helty; se la
VMC lo rifiuta si riprova sempre più di rado (fino a ogni 2 ore) e dopo qualche rifiuto arriva
una notifica.
Se qualcuno cambia la ventola a mano (app, pannello, app Helty), l'automazione se ne accorge e
si mette in pausa per qualche ora su quella ventola, poi riprende da sola.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.analytics import calc_dew_point
from backend.config import settings
from backend.database import get_connection

logger = logging.getLogger("weather_hub.vmc")

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "day_speed": 2,
    "night_start": "22:30",
    "night_end": "07:00",
    "humidity_high": 65.0,
    "humidity_low": 62.0,     # sotto questa torna normale (isteresi)
    "dew_margin": 1.0,        # spinta solo se fuori il punto di rugiada è almeno N gradi più basso
    "humid_check_min": 120,   # dopo quanto si controlla se la spinta sta servendo...
    "humid_min_drop": 2.0,    # ...cioè se l'umidità è scesa di almeno N punti
    "humid_giveup_hours": 3,  # se non serve, velocità normale per N ore
    "humid_speed_day": 4,
    "humid_speed_night": 2,   # di notte niente rumore, anche con umidità alta
    "boost_speed": 3,         # spinta prima e dopo la notte
    "pre_night_min": 60,
    "post_night_min": 60,
    "free_cooling": True,
    "fc_min_indoor": 24.0,    # free cooling solo se dentro fa caldo...
    "fc_delta": 2.0,          # ...e fuori ci sono almeno N gradi in meno
    "pause_hours": 3,
    "fc_reminded": False,     # free cooling spento: avviso "è il momento di riprovarlo" già mandato
}
FC_HYSTERESIS = 1.0           # free cooling già attivo: resta finché non si scende di 1 grado sotto le soglie
FC_REMIND_AFTER_MIN = 30      # l'avviso parte se il free cooling servirebbe da almeno N minuti...
FC_REMIND_HOURS = (9, 22)     # ...e solo in orari in cui si può provare subito
FC_REFUSED_HOURS = 6          # se la VMC rifiuta il free cooling si segue il programma normale per N ore
CONFIRM_GRACE_SEC = 600       # dopo un nostro comando, il cloud può metterci minuti a riportare lo stato
TICK_SEC = 60
# Dopo un comando rifiutato si aspetta sempre di più prima di riprovare: ogni tentativo sveglia
# il pannello (Helty chiede di farlo di rado) e una VMC che non risponde non guarisce a forza di comandi
RETRY_DELAYS_MIN = (5, 15, 30, 60, 120)
ALERT_AFTER_FAILURES = 3      # dopo tanti rifiuti di fila (~20 minuti) arriva una notifica, una sola volta


# --------------------------------------------------------------------------- DB
def init_table() -> None:
    conn = get_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS vmc_automation (entity_id TEXT PRIMARY KEY, config_json TEXT NOT NULL)")
    conn.commit()
    conn.close()


def get_config(entity_id: str) -> Dict[str, Any]:
    init_table()
    conn = get_connection()
    row = conn.execute("SELECT config_json FROM vmc_automation WHERE entity_id = ?", (entity_id,)).fetchone()
    conn.close()
    cfg = dict(DEFAULTS)
    if row:
        try:
            cfg.update(json.loads(row["config_json"]))
        except (ValueError, TypeError):
            pass
    return cfg


def _hhmm(value: Any, fallback: str) -> str:
    try:
        return datetime.strptime(str(value).strip()[:5], "%H:%M").strftime("%H:%M")
    except ValueError:
        return fallback


def _num(value: Any, lo: float, hi: float, fallback: float) -> float:
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return fallback


def save_config(entity_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    cfg = get_config(entity_id)
    if "enabled" in data:
        cfg["enabled"] = bool(data["enabled"])
    if "free_cooling" in data:
        cfg["free_cooling"] = bool(data["free_cooling"])
        if cfg["free_cooling"]:
            cfg["fc_reminded"] = False  # riacceso: se un giorno si rispegne, l'avviso può tornare
    if "fc_reminded" in data:
        cfg["fc_reminded"] = bool(data["fc_reminded"])
    for key in ("night_start", "night_end"):
        if key in data:
            cfg[key] = _hhmm(data[key], cfg[key])
    for key in ("pre_night_min", "post_night_min", "humid_check_min"):
        if key in data:
            cfg[key] = int(_num(data[key], 0, 180, cfg[key]))
    for key in ("day_speed", "humid_speed_day", "humid_speed_night", "boost_speed"):
        if key in data:
            cfg[key] = int(_num(data[key], 1, 4, cfg[key]))
    if "humidity_high" in data:
        cfg["humidity_high"] = _num(data["humidity_high"], 40, 90, cfg["humidity_high"])
    cfg["humidity_low"] = min(cfg["humidity_high"] - 3, _num(data.get("humidity_low", cfg["humidity_low"]), 30, 90, cfg["humidity_low"]))
    if "fc_min_indoor" in data:
        cfg["fc_min_indoor"] = _num(data["fc_min_indoor"], 18, 32, cfg["fc_min_indoor"])
    if "pause_hours" in data:
        cfg["pause_hours"] = _num(data["pause_hours"], 0.5, 12, cfg["pause_hours"])
    init_table()
    conn = get_connection()
    conn.execute("INSERT OR REPLACE INTO vmc_automation (entity_id, config_json) VALUES (?, ?)",
                 (entity_id, json.dumps(cfg)))
    conn.commit()
    conn.close()
    return cfg


# --------------------------------------------------------------------------- logica
def in_night(now: datetime, start: str, end: str) -> bool:
    t = now.strftime("%H:%M")
    return (start <= t < end) if start < end else (t >= start or t < end)


def _min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(now: datetime, start_min: int, length: int) -> bool:
    """True se `now` cade nei `length` minuti che partono da start_min (anche a cavallo della mezzanotte)."""
    if length <= 0:
        return False
    return (now.hour * 60 + now.minute - start_min) % 1440 < length


def current_mode(dev: Dict[str, Any]) -> Optional[str]:
    """Modalità attuale come stringa confrontabile: "off", "speed:2", "preset:night". None se non si sa."""
    if dev.get("is_online") is False or dev.get("is_on") is None:
        return None
    if not dev.get("is_on"):
        return "off"
    if dev.get("preset_mode"):
        return f"preset:{dev['preset_mode']}"
    if dev.get("fan_speed_level"):
        return f"speed:{dev['fan_speed_level']}"
    return None


def desired_mode(dev: Dict[str, Any], cfg: Dict[str, Any], now: datetime, humid_active: bool,
                 outdoor_dew: Optional[float] = None, humid_blocked: bool = False) -> Tuple[str, str, bool]:
    """(modalità, motivo leggibile, spinta umidità attiva). Funzione pura: tutta la logica sta qui.

    outdoor_dew: punto di rugiada esterno (stazione meteo), None se non disponibile.
    humid_blocked: la spinta per l'umidità è stata provata e non serviva, per ora niente spinta.
    """
    hum = dev.get("humidity")
    note = ""
    if hum is None:
        # Sensore non disponibile: senza una lettura la spinta non si può giustificare né misurare
        humid_active = False
    else:
        humid_active = hum >= cfg["humidity_high"] or (humid_active and hum > cfg["humidity_low"])
    if humid_active:
        in_dew = calc_dew_point(dev.get("temp_indoor"), hum)
        if humid_blocked:
            note, humid_active = f" (umidità {hum:.0f}%: la spinta non la faceva scendere)", False
        elif outdoor_dew is not None and in_dew is not None and outdoor_dew > in_dew - cfg["dew_margin"]:
            note, humid_active = f" (umidità {hum:.0f}%, ma fuori l'aria è altrettanto umida)", False
    mode, reason = _base_mode(dev, cfg, now, humid_active)
    return mode, reason + note, humid_active


def free_cooling_useful(dev: Dict[str, Any], cfg: Dict[str, Any], slack: float = 0.0) -> bool:
    """Dentro fa caldo e fuori è abbastanza più fresco (slack: tolleranza quando è già attivo)."""
    t_in, t_out = dev.get("temp_indoor"), dev.get("temp_outdoor")
    return ("free_cooling" in (dev.get("preset_modes") or []) and t_in is not None and t_out is not None
            and t_in >= cfg["fc_min_indoor"] - slack and t_out <= t_in - cfg["fc_delta"] + slack)


def _base_mode(dev: Dict[str, Any], cfg: Dict[str, Any], now: datetime, humid_active: bool) -> Tuple[str, str]:
    night = in_night(now, cfg["night_start"], cfg["night_end"])
    hum = dev.get("humidity")
    t_in, t_out = dev.get("temp_indoor"), dev.get("temp_outdoor")
    if humid_active:
        speed = cfg["humid_speed_night"] if night else cfg["humid_speed_day"]
        return f"speed:{speed}", f"Umidità alta ({hum:.0f}%): velocità {speed}"

    presets = dev.get("preset_modes") or []
    # Isteresi: con la temperatura che balla sulla soglia non si cambia modalità ogni minuto
    slack = FC_HYSTERESIS if dev.get("preset_mode") == "free_cooling" else 0.0
    if cfg["free_cooling"] and free_cooling_useful(dev, cfg, slack):
        return "preset:free_cooling", f"Free cooling: dentro {t_in:.1f}°C, fuori {t_out:.1f}°C"

    if night:
        if "night" in presets:
            return "preset:night", f"Notte fino alle {cfg['night_end']}"
        return "speed:1", f"Notte fino alle {cfg['night_end']}"

    boost = cfg["boost_speed"]
    pre, post = cfg["pre_night_min"], cfg["post_night_min"]
    if in_window(now, _min(cfg["night_start"]) - pre, pre) and boost > cfg["day_speed"]:
        return f"speed:{boost}", f"Ricambio prima della notte: velocità {boost} fino alle {cfg['night_start']}"
    if in_window(now, _min(cfg["night_end"]), post) and boost > cfg["day_speed"]:
        end = (_min(cfg["night_end"]) + post) % 1440
        return f"speed:{boost}", f"Ricambio dopo la notte: velocità {boost} fino alle {end // 60:02d}:{end % 60:02d}"
    until = cfg["night_start"]
    if pre > 0 and boost > cfg["day_speed"]:
        m = (_min(cfg["night_start"]) - pre) % 1440
        until = f"{m // 60:02d}:{m % 60:02d}"
    return f"speed:{cfg['day_speed']}", f"Giorno: velocità {cfg['day_speed']} fino alle {until}"


def mode_label(mode: Optional[str]) -> str:
    if not mode:
        return "sconosciuta"
    if mode == "off":
        return "spenta"
    kind, _, val = mode.partition(":")
    if kind == "speed":
        return f"velocità {val}"
    return {"night": "Notte", "boost": "Boost", "free_cooling": "Free cooling"}.get(val, val)


# --------------------------------------------------------------------------- esecuzione
class VmcAutomation:
    def __init__(self, hass=None):
        self._hass = hass
        self._running = False
        # stato in memoria per ventola: ultimo comando, pausa manuale, isteresi umidità, motivo
        self.state: Dict[str, Dict[str, Any]] = {}

    @property
    def hass(self):
        if self._hass is None:
            from backend.homeassistant_service import homeassistant_service
            self._hass = homeassistant_service
        return self._hass

    def fans(self) -> List[Dict[str, Any]]:
        return [d for d in self.hass.get_catalog_devices() if str(d.get("raw_id", "")).startswith("fan.") and d.get("is_vmc")]

    def _st(self, eid: str) -> Dict[str, Any]:
        return self.state.setdefault(eid, {"last_cmd": None, "last_cmd_at": None, "paused_until": None,
                                           "humid": False, "humid_since": None, "humid_start": None,
                                           "humid_giveup": None, "reason": None, "desired": None, "error": None,
                                           "fail_count": 0, "retry_at": None, "fail_seen": None, "alerted": False,
                                           "prev": None, "was_off": False, "fc_refused_until": None, "fc_useful_since": None})

    def _clear_failures(self, eid: str, st: Dict[str, Any], cur: Optional[str]) -> None:
        """La VMC risponde di nuovo: si torna ai comandi normali e, se era partito l'avviso, lo si dice."""
        if st["fail_count"] and st["alerted"]:
            logger.info("VMC %s risponde di nuovo (%s)", eid, mode_label(cur))
            self._notify(eid, "vmc_command_recovered", "🌀 VMC di nuovo comandabile",
                         f"La VMC {self._name(eid)} risponde di nuovo ai comandi ({mode_label(cur)}).", "normal")
        st.update(fail_count=0, retry_at=None, fail_seen=None, alerted=False, error=None)

    def _name(self, eid: str) -> str:
        for d in self.fans():
            if d.get("raw_id") == eid:
                return str(d.get("name") or eid).strip()
        return eid

    @staticmethod
    def _notify(eid: str, alert_type: str, title: str, message: str, priority: str) -> None:
        try:
            from backend.notifier import notifier
            notifier.send_alert(alert_type=alert_type, title=title, message=message,
                                priority=priority, extra_data={"device_id": eid})
        except Exception as e:
            logger.error("VMC %s: notifica non inviata: %s", eid, e)

    @staticmethod
    def outdoor_dew(now: datetime) -> Optional[float]:
        """Punto di rugiada esterno dalla stazione Ecowitt (None se manca o è vecchio di oltre un'ora)."""
        try:
            from backend.database import get_latest_reading
            r = get_latest_reading() or {}
            ts = r.get("timestamp")
            if ts:
                t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                if t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)  # la stazione salva in UTC
                if abs((now - t).total_seconds()) > 3600:
                    return None
            dew = r.get("dew_point_c")
            return float(dew) if dew is not None else calc_dew_point(r.get("temp_c"), r.get("humidity"))
        except Exception as e:
            logger.debug("VMC: punto di rugiada esterno non disponibile: %s", e)
            return None

    def _humidity_mode(self, dev: Dict[str, Any], cfg: Dict[str, Any], st: Dict[str, Any], now: datetime,
                       outdoor_dew: Optional[float]) -> Tuple[str, str]:
        """Decide la modalità e controlla se la spinta per l'umidità sta servendo."""
        blocked = bool(st["humid_giveup"] and st["humid_giveup"] > now)
        mode, reason, humid = desired_mode(dev, cfg, now, st["humid"], outdoor_dew, blocked)
        hum = dev.get("humidity")
        cur = current_mode(dev)
        if humid and cur is not None and cur != mode:
            # La spinta non è (ancora) partita, o è cambiata velocità: il conto riparte da quando gira davvero
            st["humid_since"] = st["humid_start"] = None
        elif humid and cur is not None and hum is not None:
            if st["humid_since"] is None:
                st["humid_since"], st["humid_start"] = now, hum
            elif (now - st["humid_since"]).total_seconds() >= cfg["humid_check_min"] * 60:
                if hum > st["humid_start"] - cfg["humid_min_drop"]:
                    st["humid_giveup"] = now + timedelta(hours=cfg["humid_giveup_hours"])
                    logger.info("VMC %s: umidità ferma al %.0f%% nonostante la spinta, velocità normale fino alle %s",
                                dev["raw_id"], hum, st["humid_giveup"].strftime("%H:%M"))
                    mode, reason, humid = desired_mode(dev, cfg, now, st["humid"], outdoor_dew, True)
                else:  # sta scendendo: si continua e si ricontrolla più avanti
                    st["humid_since"], st["humid_start"] = now, hum
        if not humid:
            st["humid_since"] = st["humid_start"] = None
        st["humid"] = humid
        return mode, reason

    def resume(self, eid: str) -> None:
        st = self._st(eid)
        st["paused_until"] = None
        st["last_cmd"] = None  # al prossimo giro rimanda la modalità giusta

    def status(self, eid: str, now: Optional[datetime] = None) -> Dict[str, Any]:
        now = now or datetime.now(settings.get_tz())
        st = self._st(eid)
        paused = st["paused_until"] and st["paused_until"] > now
        return {
            "config": get_config(eid),
            "reason": st["reason"],
            "desired": st["desired"],
            "desired_label": mode_label(st["desired"]),
            "paused_until": st["paused_until"].strftime("%H:%M") if paused else None,
            "error": st["error"],
            "retry_at": st["retry_at"].strftime("%H:%M") if st["retry_at"] and st["retry_at"] > now else None,
        }

    async def _apply(self, eid: str, mode: str) -> Dict[str, Any]:
        kind, _, val = mode.partition(":")
        if kind == "speed":
            return await self.hass.call_service("fan", "set_percentage", eid, {"percentage": int(val) * 25})
        return await self.hass.call_service("fan", "set_preset_mode", eid, {"preset_mode": val})

    async def evaluate(self, dev: Dict[str, Any], now: datetime) -> Optional[str]:
        """Decide e, se serve, invia il comando per una ventola. Ritorna la modalità inviata (o None)."""
        eid = dev["raw_id"]
        cfg = get_config(eid)
        st = self._st(eid)
        if not cfg["enabled"]:
            st.update(reason=None, desired=None)
            return None

        if st["fc_refused_until"] and st["fc_refused_until"] > now:
            cfg = dict(cfg, free_cooling=False)
        mode, reason = self._humidity_mode(dev, cfg, st, now, self.outdoor_dew(now))
        st.update(desired=mode, reason=reason)
        cur = current_mode(dev)
        if cur is None:
            return None  # ventola offline o stato non ancora letto
        if cur == "off":
            # Le VMC restano accese H24 e spegnerle è solo una scelta di chi usa l'app: l'automazione
            # non la riaccende mai da sola, riprende quando qualcuno la riaccende
            if st["fail_count"]:
                self._clear_failures(eid, st, cur)
            st.update(last_cmd=None, paused_until=None, was_off=True, reason="Spenta a mano: riprende quando la riaccendi")
            return None

        # Comandi rifiutati in corso: risponde di nuovo solo se ha cambiato stato (da sola o a mano).
        # Se è ferma dov'era e adesso il programma vuole proprio quella modalità, è ancora bloccata.
        manual_while_failing = False
        if st["fail_count"] and cur != st["fail_seen"]:
            manual_while_failing = cur != mode
            self._clear_failures(eid, st, cur)

        # Riaccesa a mano: il tasto Accendi la fa partire a velocità 1 e si riprende il programma;
        # se invece è stata riaccesa scegliendo una modalità (es. Boost), quella scelta va rispettata
        chosen_at_power_on = st["was_off"] and cur not in ("speed:1", mode)
        st["was_off"] = False

        if st["last_cmd"] and cur == st["last_cmd"]:
            st["prev"] = None  # comando arrivato: se poi torna com'era prima, l'ha rimessa qualcuno a mano

        # Cambio a mano: lo stato non è né quello che abbiamo mandato noi né quello che manderemmo
        recent = st["last_cmd_at"] and (now - st["last_cmd_at"]).total_seconds() < CONFIRM_GRACE_SEC
        if st["last_cmd"] and not recent and cur == st.get("prev") and cur != mode:
            st["last_cmd"] = None  # ancora com'era prima del comando: non è arrivato, si rimanda
        if manual_while_failing or chosen_at_power_on or (st["last_cmd"] and cur not in (st["last_cmd"], mode) and not recent):
            st["paused_until"] = now + timedelta(hours=cfg["pause_hours"])
            st["last_cmd"] = None
            logger.info("VMC %s cambiata a mano (%s): automazione in pausa fino alle %s",
                        eid, cur, st["paused_until"].strftime("%H:%M"))
        if st["paused_until"]:
            if st["paused_until"] > now:
                return None
            st["paused_until"] = None

        if cur == mode or (recent and st["last_cmd"] == mode):
            st["last_cmd"] = mode
            return None

        if st["retry_at"] and st["retry_at"] > now:
            return None  # l'ultimo comando è stato rifiutato: si aspetta prima di riprovare

        if dev.get("auto") and dev.get("auto_entity_id"):
            # L'Auto Helty deciderebbe da sola la velocità: la togliamo, comanda l'automazione
            await self.hass.call_service("switch", "turn_off", dev["auto_entity_id"], refresh=False)
        res = await self._apply(eid, mode)
        if res.get("success"):
            self._clear_failures(eid, st, mode)
            st.update(last_cmd=mode, last_cmd_at=now, prev=cur, error=None)
            logger.info("VMC %s: %s -> %s (%s)", eid, mode_label(cur), mode_label(mode), reason)
            return mode
        if mode == "preset:free_cooling":
            # Provato dal vivo: la VMC può rifiutarlo e poi ignorare i comandi per qualche minuto
            st["fc_refused_until"] = now + timedelta(hours=FC_REFUSED_HOURS)
        st["fail_count"] += 1
        delay = RETRY_DELAYS_MIN[min(st["fail_count"], len(RETRY_DELAYS_MIN)) - 1]
        st.update(error=res.get("error") or "comando non riuscito", fail_seen=cur,
                  retry_at=now + timedelta(minutes=delay))
        logger.warning("VMC %s: comando %s non riuscito (%d° di fila), riprovo alle %s: %s",
                       eid, mode, st["fail_count"], st["retry_at"].strftime("%H:%M"), st["error"])
        if st["fail_count"] >= ALERT_AFTER_FAILURES and not st["alerted"]:
            st["alerted"] = True
            self._notify(eid, "vmc_command_failed", "🌀 La VMC non risponde ai comandi",
                         f"La VMC {self._name(eid)} rifiuta i comandi da {st['fail_count']} tentativi "
                         f"(resta in {mode_label(cur)}, doveva andare in {mode_label(mode)}). "
                         f"Riprovo sempre più di rado, fino a ogni 2 ore. Se continua, spegnila e "
                         f"riaccendila dall'interruttore.", "normal")
        return None

    def _remind_free_cooling(self, dev: Dict[str, Any], now: datetime) -> None:
        """Free cooling spento ma servirebbe: lo si ricorda una volta sola per tutta la casa, senza accendere nulla."""
        eid = dev["raw_id"]
        cfg, st = get_config(eid), self._st(eid)
        if not cfg["enabled"] or cfg["free_cooling"] or cfg["fc_reminded"] or not free_cooling_useful(dev, cfg):
            st["fc_useful_since"] = None
            return
        st["fc_useful_since"] = st["fc_useful_since"] or now
        if (now - st["fc_useful_since"]).total_seconds() < FC_REMIND_AFTER_MIN * 60:
            return
        if not FC_REMIND_HOURS[0] <= now.hour < FC_REMIND_HOURS[1]:
            return
        for d in self.fans():  # prima si segna, così un errore non fa ripetere l'avviso ogni minuto
            if not get_config(d["raw_id"])["free_cooling"]:
                save_config(d["raw_id"], {"fc_reminded": True})
        self._notify(eid, "vmc_free_cooling_reminder", "🍃 È il momento di riprovare il free cooling",
                     f"In {self._name(eid)} ci sono {dev['temp_indoor']:.0f}°C e fuori {dev['temp_outdoor']:.0f}°C. "
                     "Il free cooling automatico delle VMC è spento perché d'inverno lo rifiutavano: prova il "
                     "pulsante Free cooling e, se funziona, riaccendilo nelle impostazioni della VMC.", "normal")

    async def tick(self, now: Optional[datetime] = None) -> List[str]:
        now = now or datetime.now(settings.get_tz())
        sent = []
        for dev in self.fans():
            try:
                if await self.evaluate(dev, now):
                    sent.append(dev["raw_id"])
                self._remind_free_cooling(dev, now)
            except Exception as e:  # una ventola che sbaglia non ferma le altre
                logger.error("VMC %s: errore automazione: %s", dev.get("raw_id"), e)
        return sent

    async def worker_loop(self):
        self._running = True
        try:
            init_table()
        except Exception as e:
            logger.error("VMC: impossibile preparare la tabella: %s", e)
        await asyncio.sleep(30)  # lascia a Home Assistant il tempo di leggere gli stati
        while self._running:
            try:
                await self.tick()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("VMC: errore nel giro di automazione: %s", e)
            await asyncio.sleep(TICK_SEC)

    def stop(self):
        self._running = False


vmc_automation = VmcAutomation()
