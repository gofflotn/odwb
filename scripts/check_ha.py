"""Vérification de l'intégration ODWB contre un vrai Home Assistant installé.

Exécution : .venv/bin/python scripts/check_ha.py
"""

import asyncio
import json
import logging
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from homeassistant.const import __version__
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

print("HA version:", __version__)

# Import de tous les modules de l'intégration (dépendances HA incluses)
import custom_components.odwb as pkg  # noqa: F401
import custom_components.odwb.api as api
import custom_components.odwb.config_flow as config_flow
import custom_components.odwb.const as const
import custom_components.odwb.coordinator as coordinator_mod  # noqa: F401
import custom_components.odwb.sensor as sensor

print("modules OK: const, api, coordinator, config_flow, sensor")

# --- Schémas du config flow -------------------------------------------------
schema = config_flow._config_schema(list(const.KNOWN_GROUPS), const.DEFAULT_SCAN_INTERVAL)
validated = schema({"groups": ["Busch", "Schalbert"], "scan_interval": "300"})
print("schema validated:", validated)
assert validated["scan_interval"] == "300"
assert validated["groups"] == ["Busch", "Schalbert"]

try:
    schema({"groups": ["Inexistant"], "scan_interval": "60"})
    raise SystemExit("ERREUR: groupe invalide accepté")
except Exception as err:  # noqa: BLE001
    print("groupe invalide rejeté:", type(err).__name__)

print("interval options:", [(o["value"], o["label"]) for o in config_flow.INTERVAL_OPTIONS])
print(
    "flow:", config_flow.OdwbConfigFlow.__name__,
    "| options:", config_flow.OdwbOptionsFlow.__name__,
)

# --- Entité capteur ---------------------------------------------------------


class FakeCoordinator(DataUpdateCoordinator):
    """Coordonnateur factice : pas de mise à jour réseau."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass, logging.getLogger(__name__), config_entry=None, name="fake")
        self.data = {}


async def _check_sensor() -> None:
    hass = HomeAssistant(tempfile.mkdtemp(prefix="ha-odwb-"))
    coordinator = FakeCoordinator(hass)
    entity = sensor.OdwbParkingSensor(coordinator, "Busch")

    print("unique_id:", entity.unique_id)
    di = entity.device_info
    # DeviceInfo : dict (TypedDict) ou dataclass selon la version de HA
    di_name = di.get("name") if isinstance(di, dict) else getattr(di, "name", None)
    di_ids = di.get("identifiers") if isinstance(di, dict) else getattr(di, "identifiers", None)
    print("device:", di_name, "|", di_ids)
    print("translation_key:", entity.translation_key)
    print("unit:", entity.native_unit_of_measurement)
    print("native_value (coordinator vide):", entity.native_value, "| available:", entity.available)
    assert entity.native_value is None
    assert entity.available is False

    now = datetime.now(UTC)
    coordinator.data = {
        "Busch": api.ParkingStatus(
            group="Busch",
            label="Henry Busch",
            total=59,
            free=54,
            occupied=5,
            data_timestamp=now,
            fetched_at=now,
        )
    }
    print("native_value (avec données):", entity.native_value)
    print("attributes:", entity.extra_state_attributes)
    print("available:", entity.available)
    assert entity.native_value == 54
    assert entity.extra_state_attributes["total"] == 59
    assert entity.available is True


asyncio.run(_check_sensor())

manifest = json.loads(Path("custom_components/odwb/manifest.json").read_text())
print("manifest:", manifest["domain"], manifest["version"], manifest["iot_class"])

print("TOUT OK")
