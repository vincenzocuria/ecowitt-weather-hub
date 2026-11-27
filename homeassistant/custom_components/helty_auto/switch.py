"""Switch Auto per ogni VMC Helty Flow Cloud."""

import logging
from typing import Any

from pyheltycloud import Command, HeltyCloudError

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoreEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(hass: HomeAssistant, config, async_add_entities: AddEntitiesCallback, discovery_info=None) -> None:
    added: set[str] = set()
    tries = {"n": 0}

    @callback
    def _add(_event: Event | None = None) -> None:
        reg = er.async_get(hass)
        new = []
        for entry in hass.config_entries.async_entries("helty_cloud"):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            for coordinator in entry.runtime_data:
                serial = coordinator.device.serial_number
                fan_id = reg.async_get_entity_id("fan", "helty_cloud", serial)
                if not fan_id or serial in added:
                    continue
                added.add(serial)
                new.append(HeltyAutoSwitch(coordinator, fan_id))
        if new:
            async_add_entities(new)
        if not added:
            # helty_cloud si carica dopo l'avvio (login al cloud): riprova ogni 20 s per 10 minuti
            tries["n"] += 1
            if tries["n"] <= 30:
                async_call_later(hass, 20, _retry)
            else:
                _LOGGER.warning("Nessuna VMC Helty Flow Cloud trovata: switch Auto non creati")

    @callback
    def _retry(_now) -> None:
        _add()

    if hass.state is CoreState.running:
        _add()
    else:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _add)


class HeltyAutoSwitch(SwitchEntity, RestoreEntity):
    """Modalità Auto della VMC: la velocità la sceglie l'unità dai suoi sensori."""

    _attr_assumed_state = True
    _attr_should_poll = False
    _attr_icon = "mdi:fan-auto"

    def __init__(self, coordinator, fan_entity_id: str) -> None:
        self._coordinator = coordinator
        device = coordinator.device
        self._attr_unique_id = f"{device.serial_number}_auto"
        self._attr_name = f"{device.name} Auto"
        self.entity_id = f"switch.{fan_entity_id.split('.', 1)[1]}_auto"
        self._attr_is_on = False
        self._attr_extra_state_attributes = {"vmc_auto": True, "fan_entity_id": fan_entity_id}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            self._attr_is_on = last.state == "on"

    async def _send(self, on: bool) -> None:
        device = self._coordinator.device
        try:
            await self._coordinator.client.send_command(device.board_serial, Command.AUTO_ON if on else Command.AUTO_OFF)
        except HeltyCloudError as err:
            raise HomeAssistantError(f"Comando Auto non inviato: {err}") from err
        self._attr_is_on = on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(False)
