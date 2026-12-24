# Changelog

## 0.3.2

- Repackage the validated HACS submission with noreply commit metadata.

## 0.3.1

- Bundle the brand icon inside the integration for HA and HACS discovery.
- Add automated HACS, Hassfest, and integration-test validation.
- Normalize manifest metadata for HACS default-catalog submission.

## 0.3.0

- Add an original retro phone ringtone and a playback indicator.
- Stop playback from Stop buzzer, replace it with Beep, or stop on mute.
- Preserve lights while streaming tones; do not resume music after a disconnect.
- Add tests for completion, stop, mute, shutdown, and playback errors.

## 0.2.0

- Add Beep and Stop buzzer buttons.
- Add master buzzer enable/volume and beep pitch/duration controls.
- Save buzzer choices in HA and restore them without writing device flash.

## 0.1.0

- Add three independent dimmable lights with shared Solid/Blink/Breathe effects.
- Add battery percentage, battery voltage, and charging sensors.
- Add BLE discovery and manual setup through HA's Bluetooth manager.
- Add session renewal, reconnect recovery, and clean shutdown.
