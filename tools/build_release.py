#!/usr/bin/env python3
"""Build an installable HA integration archive without local/private files."""

import hashlib
import json
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
integration = root / "custom_components/agentcore_light"
manifest = json.loads((integration / "manifest.json").read_text())
output = root / "dist"
output.mkdir(exist_ok=True)
archive = output / f"agentcore-light-ha-{manifest['version']}.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
    for path in sorted(integration.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".dat"):
            bundle.write(path, path.relative_to(root))
    for name in ("README.md", "LICENSE", "CHANGELOG.md"):
        bundle.write(root / name, name)
    for path in sorted((root / "docs/images").glob("*.png")):
        bundle.write(path, path.relative_to(root))
with zipfile.ZipFile(archive) as bundle:
    assert bundle.testzip() is None
archive.with_suffix(".zip.sha256").write_text(
    f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
)
print(archive)
