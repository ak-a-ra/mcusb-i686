"""Tests for USB device enumeration tools."""

import json

from fastmcp import Client


async def test_list_usb_devices(client: Client):
    result = await client.call_tool("list_usb_devices", {})
    data = json.loads(result.content[0].text)
    assert isinstance(data, list)
    assert len(data) == 2  # hub + device

    device_ids = [d["device_id"] for d in data]
    assert "1:1" in device_ids  # hub
    assert "1:2" in device_ids  # device


async def test_list_usb_devices_filter_vendor(client: Client):
    result = await client.call_tool("list_usb_devices", {"vendor_id": 0x1234})
    data = json.loads(result.content[0].text)
    assert len(data) == 1
    assert data[0]["vid_pid"] == "1234:5678"


async def test_list_usb_devices_filter_class(client: Client):
    result = await client.call_tool("list_usb_devices", {"class_id": 0x09})
    data = json.loads(result.content[0].text)
    assert len(data) == 1
    assert data[0]["class"] == "Hub"


async def test_list_usb_devices_grep(client: Client):
    result = await client.call_tool("list_usb_devices", {"grep": "Mass Storage"})
    data = json.loads(result.content[0].text)
    assert len(data) == 1
    assert data[0]["class"] == "Mass Storage"


async def test_list_usb_devices_no_match(client: Client):
    result = await client.call_tool("list_usb_devices", {"vendor_id": 0xDEAD})
    text = result.content[0].text
    assert "No USB devices found" in text


async def test_usb_topology(client: Client):
    result = await client.call_tool("usb_topology", {})
    text = result.content[0].text
    assert "Bus 001" in text
    assert "1:1" in text
    assert "1:2" in text
