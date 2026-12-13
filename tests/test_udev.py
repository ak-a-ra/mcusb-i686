"""Tests for udev rule generation."""

import json

from fastmcp import Client


async def test_generate_udev_rule(client: Client):
    result = await client.call_tool("generate_udev_rule", {"device_id": "1:2"})
    data = json.loads(result.content[0].text)
    assert "1234" in data["rule"]
    assert "5678" in data["rule"]
    assert '0666' in data["rule"]
    assert data["filename"] == "99-usb-1234-5678.rules"
    assert "udevadm" in data["install_instructions"]


async def test_generate_udev_rule_with_group(client: Client):
    result = await client.call_tool(
        "generate_udev_rule", {"device_id": "1:2", "group": "plugdev"}
    )
    data = json.loads(result.content[0].text)
    assert 'GROUP="plugdev"' in data["rule"]
    assert 'MODE="0666"' in data["rule"]


async def test_generate_udev_rule_custom_mode(client: Client):
    result = await client.call_tool(
        "generate_udev_rule", {"device_id": "1:2", "mode": "0660", "group": "dialout"}
    )
    data = json.loads(result.content[0].text)
    assert 'MODE="0660"' in data["rule"]
    assert 'GROUP="dialout"' in data["rule"]
