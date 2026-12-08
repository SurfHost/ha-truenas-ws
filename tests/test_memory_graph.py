"""Memory and ARC size from the reporting graphs (TrueNAS 25.10 has no reporting.realtime)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

from custom_components.truenas_ws.api import TrueNASAPIError, TrueNASWebSocketClient

GIB = 1024**3


def _client(reports: dict[str, Any]) -> TrueNASWebSocketClient:
    client = TrueNASWebSocketClient(host="nas", api_key="key", session=MagicMock())

    async def send(method: str, params: Any = None) -> Any:
        if method == "reporting.realtime":
            raise TrueNASAPIError("Method does not exist")
        if method == "reporting.get_data":
            return reports.get(params[0][0]["name"], [])
        if method == "system.info":
            return {"physmem": 32 * GIB, "loadavg": [0.2, 0.2, 0.2], "cores": 4}
        return None

    client._send_request = AsyncMock(side_effect=send)  # type: ignore[method-assign]
    return client


async def test_trailing_zero_row_is_skipped() -> None:
    rows = [[1, 24 * GIB], [2, 25 * GIB], [3, 0]]
    client = _client({"arcsize": [{"legend": ["time", "size"], "data": rows}]})
    assert await client._fetch_latest_graph_value("arcsize") == 25 * GIB


async def test_available_column_is_free_memory_not_used() -> None:
    memory = [{"legend": ["time", "available"], "data": [[1, 3 * GIB], [2, 4 * GIB], [3, 0]]}]
    arc = [{"legend": ["time", "size"], "data": [[1, 24 * GIB], [2, 0]]}]
    stats = await _client({"memory": memory, "arcsize": arc}).get_system_stats()
    assert stats.memory_free_bytes == 4 * GIB
    assert stats.memory_used_bytes == 28 * GIB
    assert stats.memory_usage_percent == 87.5
    assert stats.arc_size == 24 * GIB


async def test_used_column_still_read_as_used() -> None:
    memory = [{"legend": ["time", "used"], "data": [[1, 8 * GIB]]}]
    stats = await _client({"memory": memory}).get_system_stats()
    assert stats.memory_used_bytes == 8 * GIB
    assert stats.memory_free_bytes == 24 * GIB
