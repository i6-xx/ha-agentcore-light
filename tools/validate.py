#!/usr/bin/env python3
"""Validate source syntax, JSON, and basic repository metadata."""

import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
integration = root / "custom_components/agentcore_light"
for path in list(integration.rglob("*.py")) + list((root / "tests").glob("*.py")):
    compile(path.read_text(), str(path), "exec")
for path in list(integration.rglob("*.json")) + [root / "hacs.json"]:
    json.loads(path.read_text())
manifest = json.loads((integration / "manifest.json").read_text())
for key in ("domain", "name", "version", "config_flow", "documentation", "issue_tracker", "codeowners"):
    assert key in manifest, f"Missing manifest field: {key}"
assert manifest["domain"] == integration.name
assert (integration / "brand/icon.png").is_file()
assert (root / "README.md").is_file()
print(f"Validated {manifest['name']} {manifest['version']}")
