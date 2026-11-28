"""Switch Auto e Pannello (luci) per ogni VMC Helty Flow Cloud."""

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
                new.append(HeltyPanelSwitch(coordinator, fan_id))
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


class _HeltyCommandSwitch(SwitchEntity, RestoreEntity):
    """Comando on/off della VMC che il cloud non permette di rileggere: lo stato è l'ultimo inviato."""

    _attr_assumed_state = True
    _attr_should_poll = False
    _suffix = ""
    _label = ""
    _cmd_on: Command
    _cmd_off: Command
    _default_on = False
    _marker = ""

    def __init__(self, coordinator, fan_entity_id: str) -> None:
        self._coordinator = coordinator
        device = coordinator.device
        self._attr_unique_id = f"{device.serial_number}_{self._suffix}"
        self._attr_name = f"{device.name} {self._label}"
        self.entity_id = f"switch.{fan_entity_id.split('.', 1)[1]}_{self._suffix}"
        self._attr_is_on = self._default_on
        self._attr_extra_state_attributes = {self._marker: True, "fan_entity_id": fan_entity_id}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            self._attr_is_on = last.state == "on"

    async def _send(self, on: bool) -> None:
        device = self._coordinator.device
        try:
            await self._coordinator.client.send_command(device.board_serial, self._cmd_on if on else self._cmd_off)
        except HeltyCloudError as err:
            raise HomeAssistantError(f"Comando {self._label} non inviato: {err}") from err
        self._attr_is_on = on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(False)


class HeltyAutoSwitch(_HeltyCommandSwitch):
    """Modalità Auto della VMC: la velocità la sceglie l'unità dai suoi sensori."""

    _attr_icon = "mdi:fan-auto"
    _suffix, _label, _marker = "auto", "Auto", "vmc_auto"
    _cmd_on, _cmd_off = Command.AUTO_ON, Command.AUTO_OFF


class HeltyPanelSwitch(_HeltyCommandSwitch):
    """Pannello frontale della VMC: display e LED della velocità (spento = buio di notte)."""

    _attr_icon = "mdi:led-on"
    _suffix, _label, _marker = "pannello", "Pannello", "vmc_panel"
    _cmd_on, _cmd_off = Command.PANEL_ON, Command.PANEL_OFF
    _default_on = True
