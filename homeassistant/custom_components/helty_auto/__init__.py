"""Interruttore "Auto" per le VMC Helty Flow Cloud.

L'integrazione ufficiale helty_cloud non espone la modalità Auto dell'app Helty Home, ma la
libreria pyheltycloud ha i comandi AUTO_ON / AUTO_OFF. Questo componente crea uno switch
`switch.<ventola>_auto` per ogni unità, riusando il login e i coordinator di helty_cloud.
La modalità non si può rileggere dall'unità: lo stato mostrato è l'ultimo comando inviato.
"""

from homeassistant.core import HomeAssistant
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.typing import ConfigType

DOMAIN = "helty_auto"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    hass.async_create_task(async_load_platform(hass, "switch", DOMAIN, {}, config))
    return True
