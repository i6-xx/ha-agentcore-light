"""Three independently dimmable lamps with a shared device effect."""

from homeassistant.components.light import (
    ATTR_BRIGHTNESS, ATTR_EFFECT, ColorMode, LightEntity, LightEntityFeature,
)

from .const import CHANNELS, EFFECTS
from .entity import AgentCoreEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(AgentCoreLight(entry.runtime_data, name, channel)
                       for name, channel in CHANNELS.items())


class AgentCoreLight(AgentCoreEntity, LightEntity):
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_effect_list = EFFECTS

    def __init__(self, coordinator, name, channel):
        super().__init__(coordinator, name)
        self._channel = channel
        self._attr_name = name.capitalize()
        self._last_brightness = 255

    @property
    def is_on(self):
        return self.coordinator.levels[self._channel] > 0

    @property
    def brightness(self):
        return round(self.coordinator.levels[self._channel] * 255 / 300)

    @property
    def effect(self):
        return self.coordinator.effect

    async def async_turn_on(self, **kwargs):
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness is None:
            brightness = self.brightness if self.is_on else self._last_brightness
        await self.coordinator.async_set_channel(
            self._channel, round(brightness * 300 / 255), kwargs.get(ATTR_EFFECT),
        )
        if brightness > 0:
            self._last_brightness = brightness

    async def async_turn_off(self, **kwargs):
        previous = self.brightness
        await self.coordinator.async_set_channel(self._channel, 0)
        if previous:
            self._last_brightness = previous
