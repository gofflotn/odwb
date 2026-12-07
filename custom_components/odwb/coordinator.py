"""Coordonnateur : interroge l'API ODWB pour les groupes sélectionnés."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import ParkingStatus, fetch_status
from .const import (
    CONF_GROUPS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    KNOWN_GROUPS,
)

_LOGGER = logging.getLogger(__name__)


def selected_groups(entry: ConfigEntry) -> list[str]:
    """Groupes de parking configurés (les options priment sur les données)."""
    groups = entry.options.get(CONF_GROUPS) or entry.data.get(CONF_GROUPS)
    return list(groups) if groups else list(KNOWN_GROUPS)


def configured_scan_interval(entry: ConfigEntry) -> int:
    """Intervalle de rafraîchissement configuré (secondes)."""
    interval = entry.options.get(CONF_SCAN_INTERVAL)
    if interval is None:
        interval = entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    return int(interval)


class OdwbDataUpdateCoordinator(DataUpdateCoordinator[dict[str, ParkingStatus]]):
    """État de tous les groupes de parking suivis."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        groups = selected_groups(entry)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} ({', '.join(KNOWN_GROUPS.get(g, g) for g in groups)})",
            update_interval=timedelta(seconds=configured_scan_interval(entry)),
        )
        self.groups = groups

    async def _async_update_data(self) -> dict[str, ParkingStatus]:
        session = async_get_clientsession(self.hass)
        results = await asyncio.gather(
            *(
                fetch_status(session, group, KNOWN_GROUPS.get(group, group))
                for group in self.groups
            ),
            return_exceptions=True,
        )

        statuses: dict[str, ParkingStatus] = {}
        errors: list[BaseException] = []
        for group, result in zip(self.groups, results):
            if isinstance(result, BaseException):
                errors.append(result)
            else:
                statuses[result.group] = result

        if not statuses and errors:
            raise UpdateFailed(
                f"Échec de la récupération des données ODWB : {errors[0]}"
            ) from errors[0]
        if errors:
            _LOGGER.warning(
                "Données incomplètes pour %s groupe(s) : %s",
                len(errors),
                "; ".join(str(err) for err in errors),
            )
        return statuses
