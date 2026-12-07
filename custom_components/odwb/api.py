"""Client asynchrone pour l'API OpenDataWallonieBruxelles (odwb.be).

Ce module est volontairement indépendant de Home Assistant afin de pouvoir
être testé isolément (voir tests/).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import aiohttp

from .const import API_ENDPOINT, DATASET, STATUS_FREE, STATUS_OCCUPIED

REQUEST_TIMEOUT = 30


class OdwbError(Exception):
    """Erreur de communication avec l'API ODWB."""


@dataclass(frozen=True, slots=True)
class ParkingStatus:
    """État d'un groupe de parking à un instant donné."""

    group: str
    label: str
    total: int
    free: int
    occupied: int
    data_timestamp: datetime | None
    fetched_at: datetime

    @property
    def occupancy_rate(self) -> float | None:
        """Taux d'occupation en pourcentage (0-100)."""
        if self.total == 0:
            return None
        return round(100 * self.occupied / self.total, 1)


def build_url(group: str) -> str:
    """Construit l'URL de recherche pour un groupe de parking.

    Une seule requête suffit : ``rows=1`` avec tri sur l'horodatage du statut
    donne le dernier état connu, ``facet=jsondatas_status_value`` donne les
    compteurs Libre/Occupé et ``nhits`` donne le total des places.
    """
    params = {
        "dataset": DATASET,
        "refine.jsondatas_refparkinggroup_value": group,
        "rows": "1",
        "sort": "-jsondatas_status_metadata_timestamp_value",
        "facet": "jsondatas_status_value",
        "timezone": "Europe/Brussels",
        "lang": "fr",
    }
    return f"{API_ENDPOINT}?{urlencode(params)}"


def parse_payload(
    payload: dict[str, Any],
    group: str,
    label: str,
    fetched_at: datetime,
) -> ParkingStatus:
    """Extrait l'état d'un groupe depuis la réponse JSON de l'API ODS."""
    total = int(payload.get("nhits", 0))

    free = 0
    occupied = 0
    for facet_group in payload.get("facet_groups") or []:
        if facet_group.get("name") != "jsondatas_status_value":
            continue
        for facet in facet_group.get("facets") or []:
            if facet.get("name") == STATUS_FREE:
                free = int(facet.get("count", 0))
            elif facet.get("name") == STATUS_OCCUPIED:
                occupied = int(facet.get("count", 0))

    data_timestamp: datetime | None = None
    records = payload.get("records") or []
    if records:
        raw = (
            records[0].get("fields", {}).get(
                "jsondatas_status_metadata_timestamp_value"
            )
        )
        if isinstance(raw, str) and raw:
            try:
                data_timestamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                data_timestamp = None

    return ParkingStatus(
        group=group,
        label=label,
        total=total,
        free=free,
        occupied=occupied,
        data_timestamp=data_timestamp,
        fetched_at=fetched_at,
    )


async def fetch_status(
    session: aiohttp.ClientSession,
    group: str,
    label: str,
) -> ParkingStatus:
    """Récupère l'état d'un groupe de parking (1 requête HTTP)."""
    url = build_url(group)
    try:
        async with session.get(
            url,
            headers={"Accept": "application/json"},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as response:
            if response.status != 200:
                raise OdwbError(
                    f"HTTP {response.status} pour le groupe {group!r}"
                )
            payload = await response.json(content_type=None)
    except aiohttp.ClientError as err:
        raise OdwbError(f"Erreur réseau pour le groupe {group!r} : {err}") from err

    return parse_payload(payload, group, label, datetime.now(UTC))
