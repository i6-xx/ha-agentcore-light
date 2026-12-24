# Development

The integration requires Home Assistant 2026.12.3 or newer. Its code is under
`custom_components/agentcore_light`. Do not add proxy credentials or machine-specific
deployment commands to the repository.

## Quick checks

Using Python 3.12 or newer:

```bash
python3 tools/validate.py
python3 -m unittest discover -v
```

The protocol tests do not require Home Assistant or Bluetooth hardware. HA-specific
tests are skipped if the `homeassistant` package is absent.

## Full integration tests

Use the same dependency set as the tested HA release. Docker provides a convenient
isolated environment without touching a running Home Assistant instance:

```bash
docker run --rm \
  -v "$PWD:/work:ro" \
  -w /work \
  --entrypoint python \
  ghcr.io/home-assistant/home-assistant:2026.12.3 \
  -m unittest discover -v
```

The tests use a simulated BLE device and cover fragmented replies, request
serialization, ownership conflicts, missing acknowledgements, independent lights,
shared effects, connection recovery, buzzer settings, and ringtone lifecycle.
The full integration suite contains **25 tests**.

The **Validate** GitHub Actions workflow runs HACS, Hassfest, and the complete
integration suite on pushes and pull requests, with a daily validation run.
HACS validation must pass with no ignored checks before a catalog submission.

The hardware protocol was separately verified with an AgentCore-Light and an
M5Atom proxy. Hardware and end-to-end sound quality cannot be established by the
simulated tests alone.

## Packaging a release

Update `version` in the integration's `manifest.json` and add a changelog entry,
then run:

```bash
python3 tools/validate.py
python3 tools/build_release.py
```

This writes an installable ZIP and SHA-256 checksum to `dist/`. The archive contains
the `custom_components/agentcore_light/` tree, README, changelog, and license. It
excludes tests, caches, local helper scripts, and private audio continuation files.

Publish the archive and checksum on a GitHub release tagged `v<VERSION>`.
HACS can also install directly from the repository's default branch.

## Protocol design

- Keep all API commands serialized and wait for the matching request receipt.
- Treat telemetry and events separately from command acknowledgements.
- Every light write must include all three channels; merge changes under the
  coordinator's lock to prevent simultaneous service calls losing updates.
- Use HA's Bluetooth manager and the Bleak ESPHome backend. Do not open a separate
  native API connection to a proxy already managed by HA.
- Renew the control lease and release the session on unload/shutdown.
- Stop ringtone playback cooperatively, allowing an in-flight fragmented command
  to finish before sending the next command.
- `ringtone.py` is a transcription of an existing Sound-generated clip. Do not
  replace it with a copied branded tune or a protected song.
