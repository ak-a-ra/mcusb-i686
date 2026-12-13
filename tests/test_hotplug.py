"""Tests for hot-plug detection."""

import asyncio
import json
import time
from collections import deque
from unittest.mock import AsyncMock, patch

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from mcusb._hotplug import HOTPLUG_BUFFER_SIZE, HotplugEvent, HotplugState


def _make_event(action="add", vid="1234", pid="5678", name="TestDev"):
    return HotplugEvent(
        action=action,
        sys_path="/sys/devices/usb1/1-1",
        device_node="/dev/bus/usb/001/002",
        vendor_id=vid,
        product_id=pid,
        product_name=name,
        timestamp=time.time(),
    )


def _make_state(events=None, monitor_thread=True):
    """Build a HotplugState with optional pre-loaded events."""
    state = HotplugState()
    if events:
        for e in events:
            state.events.append(e)
        state.unnotified_count = len(events)
    if not monitor_thread:
        state.monitor_thread = None
    else:
        # Fake a non-None thread reference
        from unittest.mock import MagicMock
        state.monitor_thread = MagicMock()
    return state


async def test_watch_hotplug_immediate_empty(client: Client):
    """timeout=0 with empty buffer returns empty list."""
    state = _make_state()
    with patch("mcusb._hotplug.get_hotplug_state", return_value=state):
        result = await client.call_tool("watch_hotplug", {"timeout": 0})
    data = json.loads(result.content[0].text)
    assert data["mode"] == "immediate"
    assert data["events"] == []
    assert data["total_buffered"] == 0
    assert data["new_since_last_watch"] == 0


async def test_watch_hotplug_immediate_with_events(client: Client):
    """timeout=0 with pre-loaded events returns them."""
    events = [_make_event("add"), _make_event("remove")]
    state = _make_state(events=events)
    with patch("mcusb._hotplug.get_hotplug_state", return_value=state):
        result = await client.call_tool("watch_hotplug", {"timeout": 0})
    data = json.loads(result.content[0].text)
    assert data["mode"] == "immediate"
    assert len(data["events"]) == 2
    assert data["events"][0]["action"] == "add"
    assert data["events"][1]["action"] == "remove"
    assert data["new_since_last_watch"] == 2
    # Counter should be reset after read
    assert state.unnotified_count == 0


async def test_watch_hotplug_timeout(client: Client):
    """Short timeout with no events returns timeout response."""
    state = _make_state()
    with patch("mcusb._hotplug.get_hotplug_state", return_value=state):
        result = await client.call_tool("watch_hotplug", {"timeout": 1})
    data = json.loads(result.content[0].text)
    assert data["mode"] == "timeout"
    assert data["events"] == []


async def test_watch_hotplug_event_arrives(client: Client):
    """Signal triggers event return."""
    state = _make_state()

    async def _simulate_event():
        await asyncio.sleep(0.1)
        state.events.append(_make_event("add"))
        state.unnotified_count = 1
        state.signal.set()

    with patch("mcusb._hotplug.get_hotplug_state", return_value=state):
        task = asyncio.create_task(_simulate_event())
        result = await client.call_tool("watch_hotplug", {"timeout": 5})
        await task

    data = json.loads(result.content[0].text)
    assert data["mode"] == "event"
    assert len(data["events"]) == 1
    assert data["events"][0]["action"] == "add"


async def test_watch_hotplug_no_pyudev(client: Client):
    """When monitor_thread is None and pyudev unavailable, raise ToolError."""
    state = _make_state(monitor_thread=False)
    with patch("mcusb._hotplug.get_hotplug_state", return_value=state), \
         patch("mcusb._hotplug._pyudev_available", return_value=False):
        with pytest.raises(ToolError, match="pyudev"):
            await client.call_tool("watch_hotplug", {"timeout": 0})


async def test_hotplug_events_resource(client: Client):
    """Read usb://events resource returns buffered events."""
    events = [_make_event("add")]
    state = _make_state(events=events)
    with patch("mcusb._hotplug.get_hotplug_state", return_value=state):
        result = await client.read_resource("usb://events")
    data = json.loads(result[0].text)
    assert data["available"] is True
    assert data["buffer_size"] == HOTPLUG_BUFFER_SIZE
    assert len(data["events"]) == 1


async def test_hotplug_events_resource_unavailable(client: Client):
    """When hotplug state is None, resource says unavailable."""
    with patch("mcusb._hotplug.get_hotplug_state", return_value=None):
        result = await client.read_resource("usb://events")
    data = json.loads(result[0].text)
    assert data["available"] is False
    assert data["events"] == []


def test_hotplug_event_to_dict():
    """Serialization unit test."""
    event = _make_event("add", "abcd", "1234", "Widget")
    d = event.to_dict()
    assert d["action"] == "add"
    assert d["vendor_id"] == "abcd"
    assert d["product_id"] == "1234"
    assert d["product_name"] == "Widget"
    assert d["sys_path"] == "/sys/devices/usb1/1-1"
    assert d["device_node"] == "/dev/bus/usb/001/002"
    assert isinstance(d["timestamp"], float)
