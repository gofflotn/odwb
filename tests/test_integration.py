"""Tests d'intégration Home Assistant : config flow, setup, capteurs."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip(
    "pytest_homeassistant_custom_component",
    reason="tests d'intégration : pytest-homeassistant-custom-component requis",
)

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.odwb.api import OdwbError, ParkingStatus  # noqa: E402
from custom_components.odwb.const import DOMAIN, KNOWN_GROUPS  # noqa: E402


@pytest.fixture(autouse=True)
def enable_custom_components(enable_custom_integrations: None) -> None:
    """phacc pré-remplit le cache des custom components à vide.

    Le fixture ``enable_custom_integrations`` le vide pour que le loader de
    Home Assistant rescanne et découvre ``custom_components/odwb``.
    """
    yield


def _status(group: str, label: str) -> ParkingStatus:
    return ParkingStatus(
        group=group,
        label=label,
        total=100,
        free=42,
        occupied=58,
        data_timestamp=datetime(2026, 12, 7, 17, 51, 2, tzinfo=UTC),
        fetched_at=datetime(2026, 12, 7, 18, 0, 0, tzinfo=UTC),
    )


async def _fake_fetch(session, group: str, label: str) -> ParkingStatus:
    return _status(group, label)


@pytest.fixture
def mock_api():
    """Patch le client API dans les deux namespaces qui l'importent."""
    with (
        patch(
            "custom_components.odwb.config_flow.fetch_status",
            new=AsyncMock(side_effect=_fake_fetch),
        ) as flow_mock,
        patch(
            "custom_components.odwb.coordinator.fetch_status",
            new=AsyncMock(side_effect=_fake_fetch),
        ) as coord_mock,
    ):
        yield {"flow": flow_mock, "coordinator": coord_mock}


async def _run_user_flow(hass: HomeAssistant, user_input: dict):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] == "form"
    assert result["errors"] == {}
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )


async def test_config_flow_and_sensors(hass: HomeAssistant, mock_api) -> None:
    """Config flow complet puis vérification des capteurs créés."""
    result = await _run_user_flow(
        hass, {"groups": ["Busch", "Schalbert"], "scan_interval": "60"}
    )
    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.title == "ODWB Parkings"
    assert entry.data == {"groups": ["Busch", "Schalbert"], "scan_interval": 60}

    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    # Deux capteurs, un par groupe sélectionné
    entity_ids = hass.states.async_entity_ids("sensor")
    assert len(entity_ids) == 2, entity_ids
    busch_id = next(eid for eid in entity_ids if "busch" in eid)
    schalbert_id = next(eid for eid in entity_ids if "schalbert" in eid)
    assert hass.states.get(schalbert_id) is not None

    state = hass.states.get(busch_id)
    assert state is not None
    assert state.state == "42"
    assert state.attributes["total"] == 100
    assert state.attributes["occupied"] == 58
    assert state.attributes["occupancy_rate"] == 58.0
    assert state.attributes["parking_group"] == "Busch"
    assert state.attributes["data_timestamp"] is not None
    assert state.attributes["unit_of_measurement"] == "places"

    # Chaque groupe est un appareil dédié
    from homeassistant.helpers import device_registry as dr

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "Busch"), entry.entry_id
    )
    assert device is not None
    assert device.name == "Parking Henry Busch"

    # L'API a bien été appelée pour chaque groupe
    requested_groups = sorted(
        call.args[1] for call in mock_api["coordinator"].await_args_list
    )
    assert requested_groups == ["Busch", "Schalbert"]


async def test_config_flow_cannot_connect(hass: HomeAssistant) -> None:
    """L'API injoignable affiche l'erreur cannot_connect."""
    with patch(
        "custom_components.odwb.config_flow.fetch_status",
        new=AsyncMock(side_effect=OdwbError("boom")),
    ):
        result = await _run_user_flow(
            hass, {"groups": ["Busch"], "scan_interval": "60"}
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_single_instance(hass: HomeAssistant, mock_api) -> None:
    """Instance unique : un second flux est refusé."""
    result = await _run_user_flow(
        hass, {"groups": ["Busch"], "scan_interval": "60"}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert second["type"] == "abort"
    assert second["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant, mock_api) -> None:
    """Les options modifient les groupes suivis et rechargent l'entrée."""
    result = await _run_user_flow(
        hass, {"groups": ["Busch"], "scan_interval": "60"}
    )
    entry = result["result"]
    await hass.async_block_till_done()
    assert len(hass.states.async_entity_ids("sensor")) == 1

    options = await hass.config_entries.options.async_init(entry.entry_id)
    options = await hass.config_entries.options.async_configure(
        options["flow_id"],
        {"groups": ["Grand Place sans PMR", "Busch"], "scan_interval": "300"},
    )
    assert options["type"] == "create_entry"
    assert entry.options["groups"] == ["Grand Place sans PMR", "Busch"]
    assert entry.options["scan_interval"] == 300

    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    # Deux capteurs après rechargement
    entity_ids = hass.states.async_entity_ids("sensor")
    assert len(entity_ids) == 2, entity_ids
    assert any("grand_place" in eid for eid in entity_ids)


async def test_known_groups_match_api(hass: HomeAssistant) -> None:
    """Les quatre groupes d'Arlon sont bien déclarés."""
    assert KNOWN_GROUPS == {
        "Chasseurs Ardennais sans PMR": "Chasseurs Ardennais",
        "Busch": "Henry Busch",
        "Schalbert": "Schalbert",
        "Grand Place sans PMR": "Grand Place",
    }
