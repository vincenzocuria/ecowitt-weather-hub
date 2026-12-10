"""
Apparati di rete mostrati in Casa (router, switch, NAS): un mattoncino con lo stato
di raggiungibilità e il link alla pagina di amministrazione.

Si configurano con NETWORK_DEVICES: "Nome|URL" separati da punto e virgola.
"""

import logging
import re
import socket
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

logger = logging.getLogger("weather_hub.network_devices")

REACHABILITY_TTL_SEC = 60
CONNECT_TIMEOUT_SEC = 1.0

# (host, porta) -> (istante del controllo, raggiungibile)
_reachability_cache: Dict[Tuple[str, int], Tuple[float, bool]] = {}


def parse_network_devices(spec: str) -> List[Dict[str, Any]]:
    """Legge "Nome|URL;Nome|URL". Scarta le voci senza un URL http/https valido."""
    devices: List[Dict[str, Any]] = []
    seen = set()
    for chunk in (spec or "").split(";"):
        name, sep, url = chunk.strip().partition("|")
        name, url = name.strip(), url.strip()
        if not sep or not name or not url:
            continue
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            logger.warning(f"NETWORK_DEVICES: URL non valido per '{name}', voce ignorata")
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", parts.hostname.lower()).strip("_")
        if slug in seen:
            continue
        seen.add(slug)
        devices.append({
            "slug": slug,
            "name": name,
            "url": url,
            "host": parts.hostname,
            "port": parts.port or (443 if parts.scheme == "https" else 80),
        })
    return devices


def is_reachable(host: str, port: int, now: Optional[float] = None) -> bool:
    """Prova una connessione TCP; il risultato vale per REACHABILITY_TTL_SEC."""
    now = time.time() if now is None else now
    cached = _reachability_cache.get((host, port))
    if cached and now - cached[0] < REACHABILITY_TTL_SEC:
        return cached[1]
    try:
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_SEC):
            ok = True
    except OSError:
        ok = False
    _reachability_cache[(host, port)] = (now, ok)
    return ok


def get_network_catalog_devices(spec: str) -> List[Dict[str, Any]]:
    """Voci del catalogo dispositivi per gli apparati di rete configurati."""
    out: List[Dict[str, Any]] = []
    for d in parse_network_devices(spec):
        online = is_reachable(d["host"], d["port"])
        out.append({
            "id": f"net_{d['slug']}",
            "raw_id": f"net_{d['slug']}",
            "ecosystem": "rete",
            "name": d["name"],
            "icon": "🌐",
            "category": "network",
            "category_label": "Rete & Router",
            "is_on": online,
            "can_toggle": False,
            "is_online": online,
            "status_text": f"Raggiungibile • {d['host']}" if online else f"Non raggiungibile • {d['host']}",
            "power_w": 0.0,
            "admin_url": d["url"],
            "host": d["host"],
            "raw": {},
        })
    return out
