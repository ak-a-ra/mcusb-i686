"""Tests for USB device inspection tools."""

import json

from fastmcp import Client


async def test_inspect_device(client: Client):
    result = await client.call_tool("inspect_device", {"device_id": "1:2"})
    data = json.loads(result.content[0].text)
    assert data["device_id"] == "1:2"
    assert data["vid_pid"] == "1234:5678"
    assert data["manufacturer"] == "TestMfg"
    assert data["product"] == "TestProduct"
    assert data["serial_number"] == "SN12345"
    assert "configurations" in data
    assert len(data["configurations"]) == 1

    cfg = data["configurations"][0]
    assert len(cfg["interfaces"]) == 1

    intf = cfg["interfaces"][0]
    assert intf["class"] == "Mass Storage"
    assert "endpoints" in intf


async def test_inspect_device_no_endpoints(client: Client):
    result = await client.call_tool(
        "inspect_device", {"device_id": "1:2", "include_endpoints": False}
    )
    data = json.loads(result.content[0].text)
    intf = data["configurations"][0]["interfaces"][0]
    assert "endpoints" not in intf


async def test_find_endpoints(client: Client):
    result = await client.call_tool("find_endpoints", {"device_id": "1:2"})
    data = json.loads(result.content[0].text)
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["direction"] == "IN"
    assert data[0]["transfer_type"] == "Bulk"


async def test_find_endpoints_filter_direction(client: Client):
    result = await client.call_tool(
        "find_endpoints", {"device_id": "1:2", "direction": "out"}
    )
    text = result.content[0].text
    assert "No matching endpoints" in text


async def test_identify_device(client: Client):
    result = await client.call_tool("identify_device", {"device_id": "1:2"})
    data = json.loads(result.content[0].text)
    assert data["device_id"] == "1:2"
    assert data["manufacturer"] == "TestMfg"
    assert data["product"] == "TestProduct"
    assert data["serial_number"] == "SN12345"
    assert data["dev_path"] == "/dev/bus/usb/001/002"
    assert data["permission_status"] == "ok"
