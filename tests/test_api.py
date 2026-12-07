"""Tests du client API ODWB (sans Home Assistant)."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime

import aiohttp
import pytest
from aiohttp import web
from odwb.api import OdwbError, build_url, fetch_status, parse_payload
from odwb.const import KNOWN_GROUPS

FETCHED_AT = datetime(2026, 12, 7, 18, 0, 0)

PAYLOAD = {
    "nhits": 59,
    "facet_groups": [
        {
            "name": "jsondatas_status_value",
            "facets": [
                {"name": "Libre", "count": 54},
                {"name": "Occupé", "count": 5},
            ],
        },
        {
            "name": "jsondatas_refparkinggroup_value",
            "facets": [{"name": "Busch", "count": 59, "state": "refined"}],
        },
    ],
    "records": [
        {
            "fields": {
                "jsondatas_status_metadata_timestamp_value": "2026-12-07T17:51:02.00Z",
                "jsondatas_status_value": "Libre",
            }
        }
    ],
}


def test_parse_payload_counts():
    """Les facettes donnent libre/occupé et nhits le total."""
    status = parse_payload(PAYLOAD, "Busch", "Henry Busch", FETCHED_AT)
    assert status.group == "Busch"
    assert status.label == "Henry Busch"
    assert status.total == 59
    assert status.free == 54
    assert status.occupied == 5
    assert status.occupancy_rate == 8.5


def test_parse_payload_timestamp():
    """L'horodatage UTC du relevé est bien parsé."""
    status = parse_payload(PAYLOAD, "Busch", "Henry Busch", FETCHED_AT)
    assert status.data_timestamp is not None
    assert status.data_timestamp.isoformat() == "2026-12-07T17:51:02+00:00"
    assert status.fetched_at == FETCHED_AT


def test_parse_payload_empty_group():
    """Un groupe sans place : total 0, taux d'occupation indisponible."""
    status = parse_payload({"nhits": 0}, "X", "X", FETCHED_AT)
    assert (status.total, status.free, status.occupied) == (0, 0, 0)
    assert status.occupancy_rate is None
    assert status.data_timestamp is None


def test_parse_payload_other_status():
    """Un statut inconnu est ignoré mais reste inclus dans le total."""
    payload = {
        "nhits": 10,
        "facet_groups": [
            {
                "name": "jsondatas_status_value",
                "facets": [{"name": "Libre", "count": 6}],
            }
        ],
    }
    status = parse_payload(payload, "G", "G", FETCHED_AT)
    assert status.free == 6
    assert status.occupied == 0
    assert status.total == 10


def test_build_url():
    """L'URL encode le groupe et embarque facettes + tri."""
    url = build_url("Chasseurs Ardennais sans PMR")
    assert url.startswith("https://www.odwb.be/api/records/1.0/search/?")
    assert "refine.jsondatas_refparkinggroup_value=Chasseurs+Ardennais+sans+PMR" in url
    assert "facet=jsondatas_status_value" in url
    assert "sort=-jsondatas_status_metadata_timestamp_value" in url
    assert "dataset=shop-and-drive-kiss-and-ride-real-time" in url


async def _serve(handler):
    """Démarre un serveur HTTP local et renvoie (session, url de base)."""
    app = web.Application()
    app.router.add_get("/search", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    session = aiohttp.ClientSession()
    return session, runner, f"http://127.0.0.1:{port}/search"


@pytest.mark.enable_socket
def test_fetch_status_ok():
    """Le client récupère et parse la réponse d'un serveur réel."""

    async def handler(request):
        return web.json_response(PAYLOAD)

    async def scenario():
        session, runner, url = await _serve(handler)
        try:
            # On pointe build_url vers le serveur local via un monkeypatch local
            import odwb.api as api

            original = api.API_ENDPOINT
            api.API_ENDPOINT = url.split("?")[0]
            try:
                status = await fetch_status(session, "Busch", "Henry Busch")
            finally:
                api.API_ENDPOINT = original
        finally:
            await session.close()
            await runner.cleanup()
        return status

    status = asyncio.run(scenario())
    assert status.free == 54
    assert status.total == 59
    assert status.data_timestamp is not None


@pytest.mark.enable_socket
def test_fetch_status_http_error():
    """Une réponse non-200 lève OdwbError."""

    async def handler(request):
        return web.Response(status=503, text="nope")

    async def scenario():
        session, runner, url = await _serve(handler)
        try:
            import odwb.api as api

            original = api.API_ENDPOINT
            api.API_ENDPOINT = url.split("?")[0]
            try:
                with pytest.raises(OdwbError):
                    await fetch_status(session, "Busch", "Henry Busch")
            finally:
                api.API_ENDPOINT = original
        finally:
            await session.close()
            await runner.cleanup()

    asyncio.run(scenario())


@pytest.mark.enable_socket
def test_fetch_status_network_error():
    """Une erreur réseau lève OdwbError (port fermé)."""

    async def scenario():
        session = aiohttp.ClientSession()
        try:
            import odwb.api as api

            original = api.API_ENDPOINT
            api.API_ENDPOINT = "http://127.0.0.1:1"
            try:
                with pytest.raises(OdwbError):
                    await fetch_status(session, "Busch", "Henry Busch")
            finally:
                api.API_ENDPOINT = original
        finally:
            await session.close()

    asyncio.run(scenario())


@pytest.mark.enable_socket
@pytest.mark.skipif(
    not os.environ.get("ODWB_LIVE"),
    reason="test en conditions réelles (ODWB_LIVE=1)",
)
def test_fetch_status_live(monkeypatch):
    """Contre l'API réelle ODWB pour les quatre groupes d'Arlon."""
    import socket

    try:
        import pytest_socket
    except ImportError:
        pass
    else:
        # pytest_socket (actif via phacc) bloque connect() hors 127.0.0.1
        pytest_socket._remove_restrictions()

    try:
        from pytest_homeassistant_custom_component import plugins as phacc_plugins
    except ImportError:
        pass
    else:
        # phacc désactive le DNS dans les tests : on restaure l'original
        monkeypatch.setattr(socket, "getaddrinfo", phacc_plugins._real_getaddrinfo)

    async def scenario():
        session = aiohttp.ClientSession()
        try:
            results = []
            for refine, label in KNOWN_GROUPS.items():
                results.append(await fetch_status(session, refine, label))
            return results
        finally:
            await session.close()

    results = asyncio.run(scenario())
    assert len(results) == 4
    for status in results:
        assert status.total > 0, f"{status.label} : aucune place retournée"
        assert status.free >= 0
        assert status.data_timestamp is not None, f"{status.label} : pas d'horodatage"
