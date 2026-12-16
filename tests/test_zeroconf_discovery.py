"""Tests for finding TrueNAS systems with mDNS."""

from __future__ import annotations

from ipaddress import ip_address
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_IGNORE, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.truenas_ws.const import CONF_API_KEY, DOMAIN
from custom_components.truenas_ws.errors import TrueNASAuthenticationError

HOST = "192.168.106.3"

DISCOVERY = ZeroconfServiceInfo(
    ip_address=ip_address(HOST),
    ip_addresses=[ip_address(HOST)],
    port=9,
    hostname="truenas.local.",
    type="_device-info._tcp.local.",
    name="truenas._device-info._tcp.local.",
    properties={"model": "MacPro7,1@ECOLOR=226,226,224"},
)


def _client(hostname: str = "truenas", connect_error: Exception | None = None) -> AsyncMock:
    client = AsyncMock()
    client.connect.side_effect = connect_error
    client.get_system_info.return_value.hostname = hostname
    return client


def _versions(aioclient_mock: AiohttpClientMocker, body: object = None, status: int = 200) -> None:
    aioclient_mock.get(
        f"https://{HOST}/api/versions",
        status=status,
        json=["v25.04.0", "v25.10.5"] if body is None else body,
    )


async def _discover(hass: HomeAssistant, info: ZeroconfServiceInfo = DISCOVERY):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
    )


async def test_discovery_creates_entry(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A discovered TrueNAS asks for an API key and connects by IP address."""
    _versions(aioclient_mock)
    result = await _discover(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {"name": "truenas", "host": HOST}

    with (
        patch(
            "custom_components.truenas_ws.config_flow.TrueNASWebSocketClient",
            return_value=_client(),
        ),
        patch("custom_components.truenas_ws.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "key", CONF_VERIFY_SSL: False}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "truenas"
    assert result["data"] == {CONF_HOST: HOST, CONF_API_KEY: "key", CONF_VERIFY_SSL: False}
    assert result["result"].unique_id == "truenas"


async def test_discovery_bad_key_shows_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A wrong API key keeps the form open."""
    _versions(aioclient_mock)
    result = await _discover(hass)
    with patch(
        "custom_components.truenas_ws.config_flow.TrueNASWebSocketClient",
        return_value=_client(connect_error=TrueNASAuthenticationError("no")),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "bad"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


@pytest.mark.parametrize(
    ("unique_id", "host"),
    [("truenas", "10.0.0.9"), ("other", HOST), ("other", "truenas.local")],
)
async def test_discovery_aborts_when_configured(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, unique_id: str, host: str
) -> None:
    """A system that is already set up, by name or address, is not offered again."""
    MockConfigEntry(domain=DOMAIN, unique_id=unique_id, data={CONF_HOST: host}).add_to_hass(hass)
    _versions(aioclient_mock)
    result = await _discover(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert aioclient_mock.call_count == 0


async def test_discovery_respects_ignore(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """An ignored discovery stays ignored."""
    MockConfigEntry(domain=DOMAIN, unique_id="truenas", source=SOURCE_IGNORE).add_to_hass(hass)
    result = await _discover(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(("status", "body"), [(404, []), (200, {"error": "nope"}), (200, [])])
async def test_discovery_aborts_when_not_truenas(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, body: object
) -> None:
    """A Samba server that only looks like TrueNAS is dropped."""
    _versions(aioclient_mock, body=body, status=status)
    aioclient_mock.get(f"http://{HOST}/api/versions", status=404)
    result = await _discover(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_truenas"


async def test_discovery_ignores_ipv6(hass: HomeAssistant) -> None:
    """Only IPv4 addresses are offered."""
    info = ZeroconfServiceInfo(
        ip_address=ip_address("fe80::1"),
        ip_addresses=[ip_address("fe80::1")],
        port=80,
        hostname="truenas.local.",
        type="_http._tcp.local.",
        name="truenas._http._tcp.local.",
        properties={},
    )
    result = await _discover(hass, info)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_ipv4_address"
