# AgentCore Light for Home Assistant

![Illustrated overview of AgentCore Light connected to Home Assistant over Bluetooth LE](docs/images/overview.png)

Control an **AgentCore-Light traffic light over Bluetooth LE**, including through
an active ESPHome Bluetooth proxy. Red, yellow, and green are separate dimmable
Home Assistant lights. The integration also exposes the buzzer and battery status.

Tested with Home Assistant **2026.12.3**, an M5Atom proxy running ESPHome
**2026.12.1**, and AgentCore firmware **v0.5.20-jl-no-lowoff**.

This is an independent custom integration. Device protocol reference:
[AgentCore-Light API1 manual](https://abc.buildfpga.com/light/en/api.html).

## Features

| Entity | What it does |
| --- | --- |
| Red / Yellow / Green | Independent on/off and brightness |
| Light effects | Solid, Blink, Breathe; shared by all lit colors |
| Battery / Battery voltage | Device-reported charge estimate and voltage |
| Charging | Device-reported charging flag |
| Beep / Stop buzzer | Play one beep or stop any current buzzer playback |
| Buzzer enabled / Buzzer volume | Master mute and volume |
| Beep pitch / Beep duration | Parameters for the next individual beep |
| Play ringtone / Ringtone playing | Original retro-phone melody and playback status |

The integration uses Home Assistant's Bluetooth manager and shares its existing
proxy connection. No MQTT bridge, Windows service, proxy encryption key, or
separate computer is required.

## Requirements

- Home Assistant **2026.12.3 or newer**. Earlier releases have not been tested.
- An AgentCore-Light with the **API1 text protocol** and BLE UART service.
  Older factory firmware without API1 is not supported.
- A working Home Assistant Bluetooth integration, with either a local adapter or
  a proxy that supports **active GATT connections**, such as an ESPHome proxy.
  Advertisement-only proxies cannot send commands to the light.
- The light powered on in **Bluetooth mode**. Before connection, red blinking
  indicates Bluetooth mode; yellow blinking indicates USB serial mode.

USB may remain connected for power while Bluetooth is the selected transport.
Close desktop apps, USB controllers, and other programs controlling the light:
only one application can own its API session at a time.

## Install with HACS

This repository can be added as a **custom Integration repository**. It is not
listed in HACS's default catalog. The repository must be public for this method.

1. Open **HACS** in Home Assistant.
2. Open the three-dot menu and choose **Custom repositories**.
3. Add `https://github.com/i6-xx/ha-agentcore-light` and select **Integration**.
4. Find **AgentCore Light**, download it, and restart Home Assistant.
5. Continue with **Add the device** below.

See [HACS custom repository instructions](https://www.hacs.xyz/docs/faq/custom_repositories/).

## Install manually

1. Download the latest `agentcore-light-ha-*.zip` from
   [Releases](https://github.com/i6-xx/ha-agentcore-light/releases).
   Alternatively, download the repository using **Code → Download ZIP**.
2. Copy the `custom_components/agentcore_light` folder into your HA configuration
   folder. The final layout must be:

   ```text
   /config/
     custom_components/
       agentcore_light/
         __init__.py
         manifest.json
         ...
   ```

   With a repository source ZIP, remove the outer `ha-agentcore-light-main` folder
   when copying. Do not create a second nested `custom_components` directory.
3. Restart Home Assistant.

## Add the device

1. Power the light on, select Bluetooth mode, and keep it within proxy/adapter range.
2. Open **Settings → Devices & services**.
3. Configure the discovered **AgentCore Light**. If discovery does not appear,
   choose **Add integration → AgentCore Light** and enter the light's Bluetooth
   address, for example `AA:BB:CC:DD:EE:FF`.
4. Open the new device page to find its lights, sensors, and buzzer controls.
5. Add the light entities to a dashboard or use them in automations.

No YAML configuration is needed. HA selects a reachable Bluetooth adapter/proxy
automatically. The integration does not disable or take over your ESPHome entry.

## Using the controls

### Lights

Each color supports brightness from 0–100%. Changing one preserves the others,
including simultaneous HA commands.

Effects are **shared by the hardware**: selecting Blink or Breathe on one color
applies that effect to all currently lit colors. Blink uses 500 ms on/off;
Breathe uses a two-second period. Select Solid for steady output.

The device's stored master brightness still limits output. Its factory default
may be low, so HA brightness 100% does not necessarily mean full hardware power.
This integration does not change master light brightness or sleep preferences.

### Buzzer

- **Beep** plays a finite tone; default 2700 Hz for 200 ms.
- **Stop buzzer** stops a beep or ringtone.
- **Buzzer enabled** is the device master mute switch.
- **Buzzer volume** is master volume, 0–100%; the factory default is 10%.
- **Beep pitch** accepts 95–10000 Hz.
- **Beep duration** accepts 20–60000 milliseconds.

These settings are saved in HA and reapplied after reconnect/restart. Device
preference writes use `SAVE=0`, avoiding a flash write on every slider change.
There is no automatic beep on setup or reconnect.

### Retro phone ringtone

**Play ringtone** plays an original six-second monophonic melody inspired by early
mobile phones. The melody was generated with the Sound plugin and transcribed
from that existing audio for the single-tone buzzer. It is not a branded ringtone.
The source audio checksum is recorded in `ringtone.py`.

The ringtone uses the existing master buzzer volume. Beep pitch/duration affect
individual beeps only. **Stop buzzer** stops playback, and **Beep** replaces it
with a single beep. **Ringtone playing** reports whether it is running.

Playback uses standalone finite tones, preserving light levels and their effect.
BLE latency may slightly affect timing. A ringtone plays once and is not resumed
after a lost connection or HA restart.

### Actions

Entity IDs depend on your device name and area; replace these examples with the
IDs shown on your device page. In **Tools → Actions**, these are ordinary HA actions:

```yaml
action: light.turn_on
target:
  entity_id: light.agentcore_light_green
data:
  brightness_pct: 60
  effect: Breathe
```

```yaml
action: button.press
target:
  entity_id: button.agentcore_light_play_ringtone
```

## Connection and power behavior

- HA keeps one BLE connection and a control session open while the integration is
  enabled. It checks status and renews the 30-second lease every ten seconds.
- **First setup and an HA restart start all three custom lights off.**
- During a connection interruption, entities become unavailable. When the light
  is reachable again, HA restores the last acknowledged light output from the
  current run. Failed commands do not become future desired state.
- The control session prevents the light's normal idle sleep. Keep this in mind
  when running from its battery.
- Disabling the integration or shutting down HA releases control. The device may
  return to its built-in green idle indication. After a crash, the lease timeout
  releases it instead.
- HA cannot power the light on remotely. Long-press power-off and physical mode
  switching retain their device behavior.
- Battery percentage is a voltage-based estimate, not a precise fuel gauge.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No discovery | Power, Bluetooth mode, range, and an active/connectable proxy; try manual setup |
| `BUSY` | Close another controller or wait for its session lease to expire |
| Unavailable after HA restart | Allow time for the proxy to reconnect and the light to advertise; setup retries automatically |
| Unavailable for longer | Check the light/proxy, then reload AgentCore Light from Devices & services |
| No sound | Check Buzzer enabled and Buzzer volume; zero volume intentionally stays silent |
| Dim lights at 100% | The device's master brightness still applies |
| Missing integration after copying | Check the folder layout, restart HA, and refresh the browser |

For debug logs, use the integration's **Enable debug logging** option, reproduce
the issue, and include the relevant log excerpt in a
[GitHub issue](https://github.com/i6-xx/ha-agentcore-light/issues).
Remove device addresses and other personal details before posting logs.

## Updating or removing

For HACS installations, download the update in HACS and restart HA. For manual
installations, replace `custom_components/agentcore_light` with the new version
and restart HA. Existing entity unique IDs and your device entry remain the same.

To remove the integration, delete its entry under Devices & services. You can
then remove its source folder or uninstall it in HACS.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for validation, tests, and release packaging.
See [CHANGELOG.md](CHANGELOG.md) for changes.

## License

[MIT](LICENSE).
