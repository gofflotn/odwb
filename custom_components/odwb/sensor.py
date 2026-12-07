"""Capteurs : places de parking disponibles par groupe."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ParkingStatus
from .const import DATASET, DOMAIN, KNOWN_GROUPS
from .coordinator import OdwbDataUpdateCoordinator

ICON = "mdi:car-parking"
UNIT = "places"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crée un capteur par groupe de parking configuré."""
    coordinator: OdwbDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        OdwbParkingSensor(coordinator, group) for group in coordinator.groups
    )


class OdwbParkingSensor(
    CoordinatorEntity[OdwbDataUpdateCoordinator], SensorEntity
):
    """Nombre de places disponibles pour un groupe de parking."""

    _attr_has_entity_name = True
    _attr_icon = ICON
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UNIT

    def __init__(
        self, coordinator: OdwbDataUpdateCoordinator, group: str
    ) -> None:
        super().__init__(coordinator)
        self._group = group
        label = KNOWN_GROUPS.get(group, group)
        self._attr_translation_key = "free_spots"
        self._attr_unique_id = f"{DOMAIN}_{group}_free_spots"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, group)},
            name=f"Parking {label}",
            manufacturer="ODWB",
            model=DATASET,
            configuration_url=(
                "https://www.odwb.be/explore/assets/"
                "visualisation-shop-and-drive-kiss-and-ride-real-time/view/"
            ),
        )

    @property
    def status(self) -> ParkingStatus | None:
        """Dernier état connu du groupe, ou ``None`` s'il est absent."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._group)

    @property
    def available(self) -> bool:
        """Disponible si la mise à jour a réussi et a livré ce groupe."""
        return super().available and self.status is not None

    @property
    def native_value(self) -> int | None:
        """Places libres."""
        status = self.status
        return status.free if status else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Détails du groupe : total, occupées, taux, horodatages."""
        status = self.status
        if status is None:
            return {}
        return {
            "parking_group": status.group,
            "total": status.total,
            "occupied": status.occupied,
            "occupancy_rate": status.occupancy_rate,
            "data_timestamp": (
                status.data_timestamp.isoformat() if status.data_timestamp else None
            ),
            "last_fetch": status.fetched_at.isoformat(),
        }
