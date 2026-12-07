"""Validation structurelle des fichiers de l'intégration (équivalent partiel de hassfest).

Vérifie : JSON valide, parité des clés strings.json/translations, présence des
clés requises du manifest, cohérence des translation_key des entités.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INT = ROOT / "custom_components" / "odwb"
errors: list[str] = []


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        errors.append(f"{path.name}: JSON invalide ({err})")
        return {}


def flatten(node: dict, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        keys.add(path)
        if isinstance(value, dict):
            keys |= flatten(value, path)
    return keys


# 1. JSON valides
manifest = load(INT / "manifest.json")
strings = load(INT / "strings.json")
fr = load(INT / "translations" / "fr.json")
en = load(INT / "translations" / "en.json")
hacs = load(ROOT / "hacs.json")

# 2. Parité des clés de traduction
base = flatten(strings)
for name, data in [("fr.json", fr), ("en.json", en)]:
    keys = flatten(data)
    if keys != base:
        missing = sorted(base - keys)
        extra = sorted(keys - base)
        if missing:
            errors.append(f"{name}: clés manquantes {missing}")
        if extra:
            errors.append(f"{name}: clés en trop {extra}")

# 3. Manifest
required = {
    "domain": "odwb",
    "name": str,
    "codeowners": list,
    "config_flow": True,
    "documentation": str,
    "integration_type": str,
    "iot_class": "cloud_polling",
    "issue_tracker": str,
    "requirements": list,
    "version": str,
}
for key, expected in required.items():
    if key not in manifest:
        errors.append(f"manifest: clé manquante {key!r}")
        continue
    value = manifest[key]
    if expected is str:
        if not isinstance(value, str) or not value:
            errors.append(f"manifest: {key} doit être une chaîne non vide")
    elif expected is True:
        if value is not True:
            errors.append(f"manifest: {key} doit être true")
    elif isinstance(expected, type):
        if not isinstance(value, expected):
            errors.append(f"manifest: {key} de type {type(value).__name__}")
    elif value != expected:
        errors.append(f"manifest: {key} attendu {expected!r}, obtenu {value!r}")
if manifest.get("domain") != INT.name:
    errors.append("manifest: domain != nom du dossier")
if not re.fullmatch(r"\d+\.\d+\.\d+", str(manifest.get("version", ""))):
    errors.append("manifest: version non sémantique")
for url_key in ("documentation", "issue_tracker"):
    url = manifest.get(url_key, "")
    if not url.startswith("https://github.com/gofflotn/odwb"):
        errors.append(f"manifest: {url_key} inattendu ({url})")

# 4. Codeowners : doit correspondre à un compte réel (testé via gh ailleurs)
if manifest.get("codeowners") != ["@gofflotn"]:
    errors.append("manifest: codeowners inattendu")

# 5. translation_key des entités <-> strings.json
sensor_src = (INT / "sensor.py").read_text(encoding="utf-8")
for match in re.finditer(r'_attr_translation_key = "(\w+)"', sensor_src):
    key = match.group(1)
    if key not in strings.get("entity", {}).get("sensor", {}):
        errors.append(f"sensor.py: translation_key {key!r} absent de strings.json")

# 6. hacs.json
for key in ("name", "render_readme"):
    if key not in hacs:
        errors.append(f"hacs.json: clé manquante {key!r}")

# 7. Config flow : les clés d'erreur/étapes citées existent dans strings
flow_src = (INT / "config_flow.py").read_text(encoding="utf-8")
for match in re.finditer(r'reason="(\w+)"', flow_src):
    if match.group(1) not in strings.get("config", {}).get("abort", {}):
        errors.append(f"config_flow: raison {match.group(1)!r} absente de strings.json")
for step in re.findall(r'step_id="(\w+)"', flow_src):
    section = "options" if step == "init" and "async_step_init" in flow_src else "config"
    # steps init peuvent exister dans les deux sections ; on tolère l'un ou l'autre
    if step not in strings.get("config", {}).get("step", {}) and step not in strings.get(
        "options", {}
    ).get("step", {}):
        errors.append(f"config_flow: étape {step!r} absente de strings.json")
for err_key in re.findall(r'errors\["base"\] = "(\w+)"', flow_src) + re.findall(
    r'return "(\w+)"', flow_src
):
    if err_key in {"cannot_connect", "no_groups", "unknown"}:
        if err_key not in strings.get("config", {}).get("error", {}):
            errors.append(f"config_flow: erreur {err_key!r} absente de strings.json")

if errors:
    print("ÉCHEC :")
    for err in errors:
        print(" -", err)
    sys.exit(1)
print("VALIDATION OK : manifest, traductions (parité fr/en/strings), hacs.json, config flow, translation_key")
