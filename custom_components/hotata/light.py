"""Light entities for Hotata devices."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import capabilities
from .const import (
    ADVANCED_AIRER_PRODUCT_KEYS,
    DOMAIN,
    LIGHT_BAND_COLOR_PRODUCT_KEYS,
    LIGHT_BAND_PRODUCT_KEYS,
    PLANT_PRODUCT_KEYS,
)
from .coordinator import HotataCoordinator
from .entity import (
    remove_stale_entity,
    HotataEntity,
    async_setup_dynamic_entities,
    entity_identity,
    has_property,
)

_LOGGER = logging.getLogger(__name__)

#: DoublePoleControl ``Type`` values (issue #25).  Types 2 and 3 are the A and
#: B pole lamps; 0 and 1 are the A and B pole motors (cover.py uses those).
DOUBLE_POLE_TYPE_A_MOTOR = 0
DOUBLE_POLE_TYPE_B_MOTOR = 1
DOUBLE_POLE_TYPE_A_LIGHT = 2
DOUBLE_POLE_TYPE_B_LIGHT = 3

#: The poles' light switches: writing ApoleLightSwitch / BpoleLightSwitch as a
#: property is acked by the cloud (code 200) but never actuates the device;
#: the DoublePoleControl service is the one that works.
_POLE_LIGHTS = {
    "ApoleLightSwitch": DOUBLE_POLE_TYPE_A_LIGHT,
    "BpoleLightSwitch": DOUBLE_POLE_TYPE_B_LIGHT,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create and dynamically discover lights."""
    coordinator: HotataCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_setup_dynamic_entities(
        entry,
        coordinator,
        async_add_entities,
        lambda device: _lights_for_device(coordinator, device),
    )


def _lights_for_device(
    coordinator: HotataCoordinator, device
) -> Iterable[LightEntity]:
    if device.product_key in LIGHT_BAND_PRODUCT_KEYS:
        yield HotataLightBand(coordinator, device)
        return
    if device.product_key in PLANT_PRODUCT_KEYS and has_property(
        device, "LightingStatus"
    ):
        yield HotataOnOffLight(
            coordinator, device, "LightingStatus", "植物灯", "plant_light"
        )
        return
    if has_property(device, "LightSwitch"):
        if (
            device.product_key in ADVANCED_AIRER_PRODUCT_KEYS
            and has_property(device, "LightBrightness")
            and capabilities.supported(device, capabilities.CAP_BRIGHTNESS)
        ):
            yield HotataAdvancedAirerLight(coordinator, device)
        else:
            yield HotataOnOffLight(
                coordinator, device, "LightSwitch", "照明", "light"
            )
    if device.product_key in ADVANCED_AIRER_PRODUCT_KEYS:
        # A/B pole lamps need DOUBLE_POLE, the night lamp needs NIGHT_LIGHT.
        # The TSL declares all three on every model of the family; the D-3072S
        # reports none of them and its bit string clears both bits, which is
        # why the vendor app shows neither control.
        for identifier, name, capability in (
            ("ApoleLightSwitch", "A 杆照明", capabilities.CAP_DOUBLE_POLE),
            ("BpoleLightSwitch", "B 杆照明", capabilities.CAP_DOUBLE_POLE),
            ("NightLightSwitch", "夜灯", capabilities.CAP_NIGHT_LIGHT),
        ):
            if not has_property(device, identifier):
                continue
            if not capabilities.supported(device, capability):
                # The device states it lacks this lamp. An entry an earlier
                # version created must not linger as an unavailable control —
                # switch.py has been doing this since 4.0.x; light.py did not,
                # so 夜灯 survived on machines whose bit string clears 22.
                remove_stale_entity(coordinator.hass, device, "light", identifier)
                continue
            yield HotataOnOffLight(coordinator, device, identifier, name)


class HotataOnOffLight(HotataEntity, LightEntity):
    """Control one boolean light property."""

    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(
        self,
        coordinator: HotataCoordinator,
        device,
        identifier: str,
        name: str,
        translation_key: str | None = None,
    ) -> None:
        super().__init__(coordinator, device)
        self.identifier = identifier
        self._attr_name = name
        if translation_key:
            self._attr_translation_key = translation_key
        self._attr_unique_id = entity_identity(device, identifier)

    @property
    def is_on(self) -> bool:
        return self.property_value(self.identifier) == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set_light(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_light(0)

    async def _async_set_light(self, value: int) -> None:
        pole_type = _POLE_LIGHTS.get(self.identifier)
        if pole_type is not None:
            # A/B pole lamps only respond to the DoublePoleControl service;
            # the property write is acked but has no physical effect.
            await self.async_invoke_service(
                "DoublePoleControl",
                {"Type": pole_type, "Mode": value, "RunningTime": 0},
            )
            return
        await self.async_set_property(self.identifier, value)


class HotataAdvancedAirerLight(HotataOnOffLight):
    """Dimmable light on a feature-rich clothes airer."""

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    def __init__(self, coordinator: HotataCoordinator, device) -> None:
        super().__init__(coordinator, device, "LightSwitch", "照明", "light")

    @property
    def brightness(self) -> int | None:
        value = self.property_value("LightBrightness")
        try:
            return round(max(0, min(100, int(value))) * 255 / 100)
        except (TypeError, ValueError):
            return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_BRIGHTNESS in kwargs:
            await self.async_invoke_service(
                "LightBrightnessControl",
                {"Brightness": round(kwargs[ATTR_BRIGHTNESS] * 100 / 255)},
            )
            return
        await super().async_turn_on(**kwargs)


class HotataLightBand(HotataEntity, LightEntity):
    """White or color light band."""

    _attr_name = "灯带"
    _attr_min_color_temp_kelvin = 2700
    _attr_max_color_temp_kelvin = 6500

    def __init__(self, coordinator: HotataCoordinator, device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = entity_identity(device, "light_band")
        if device.product_key in LIGHT_BAND_COLOR_PRODUCT_KEYS:
            self._attr_supported_color_modes = {
                ColorMode.HS,
                ColorMode.COLOR_TEMP,
            }
        else:
            self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}

    @property
    def color_mode(self) -> ColorMode:
        if self.current_device.product_key in LIGHT_BAND_COLOR_PRODUCT_KEYS:
            return ColorMode.HS
        return ColorMode.COLOR_TEMP

    @property
    def is_on(self) -> bool:
        return self.property_value("LightSwitch") == 1

    @property
    def brightness(self) -> int | None:
        value = self.property_value("Brightness")
        try:
            return round(max(0, min(100, int(value))) * 255 / 100)
        except (TypeError, ValueError):
            return None

    @property
    def color_temp_kelvin(self) -> int | None:
        value = self.property_value("ColorTemperature")
        try:
            return max(2700, min(6500, int(value)))
        except (TypeError, ValueError):
            return None

    @property
    def hs_color(self) -> tuple[float, float] | None:
        value = self.property_value("HSVColor")
        if not isinstance(value, dict):
            return None
        try:
            return float(value["Hue"]), float(value["Saturation"])
        except (KeyError, TypeError, ValueError):
            return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        items = {"LightSwitch": 1}
        if ATTR_BRIGHTNESS in kwargs:
            items["Brightness"] = round(kwargs[ATTR_BRIGHTNESS] * 100 / 255)
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            items["ColorTemperature"] = kwargs[ATTR_COLOR_TEMP_KELVIN]
        if ATTR_HS_COLOR in kwargs:
            hue, saturation = kwargs[ATTR_HS_COLOR]
            items["HSVColor"] = {
                "Hue": hue,
                "Saturation": saturation,
                "Value": round(kwargs.get(ATTR_BRIGHTNESS, 255) * 100 / 255),
            }
        await self.async_set_properties(items)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_set_property("LightSwitch", 0)
