"""Tests for USB data transfer tools."""

import json
import os
from unittest.mock import patch

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError


async def test_control_read(client: Client, mock_device):
    mock_device.ctrl_transfer.return_value = b"\x48\x65\x6c\x6c\x6f"
    result = await client.call_tool("usb_control_read", {
        "device_id": "1:2",
        "request_type": 0x80,
        "request": 0x06,
        "value": 0x0300,
        "index": 0,
        "length": 64,
    })
    data = json.loads(result.content[0].text)
    assert data["hex"] == "48656c6c6f"
    assert data["length"] == 5
    assert data["text"] == "Hello"


async def test_control_read_binary(client: Client, mock_device):
    mock_device.ctrl_transfer.return_value = b"\x00\x01\x02\xff"
    result = await client.call_tool("usb_control_read", {
        "device_id": "1:2",
        "request_type": 0x80,
        "request": 0x06,
        "value": 0x0100,
        "index": 0,
        "length": 18,
    })
    data = json.loads(result.content[0].text)
    assert data["hex"] == "000102ff"
    assert "text" not in data  # non-printable, so no text field


async def test_control_write_blocked_without_ungated(client: Client, mock_device):
    """Control write should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError, match="elicitation"):
            await client.call_tool("usb_control_write", {
                "device_id": "1:2",
                "request_type": 0x40,
                "request": 0x01,
                "value": 0,
                "index": 0,
                "data_hex": "deadbeef",
            })


async def test_control_write_with_ungated(client: Client, mock_device):
    mock_device.ctrl_transfer.return_value = 4
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool("usb_control_write", {
            "device_id": "1:2",
            "request_type": 0x40,
            "request": 0x01,
            "value": 0,
            "index": 0,
            "data_hex": "deadbeef",
        })
    data = json.loads(result.content[0].text)
    assert data["status"] == "ok"
    assert data["bytes_written"] == 4


async def test_bulk_read(client: Client, mock_device):
    mock_device.read.return_value = b"\x01\x02\x03"
    result = await client.call_tool("usb_bulk_read", {
        "device_id": "1:2",
        "endpoint": 0x81,
        "length": 64,
    })
    data = json.loads(result.content[0].text)
    assert data["hex"] == "010203"
    assert data["endpoint"] == "0x81"


async def test_bulk_write_blocked(client: Client, mock_device):
    """Bulk write should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError, match="elicitation"):
            await client.call_tool("usb_bulk_write", {
                "device_id": "1:2",
                "endpoint": 0x02,
                "data_hex": "ff",
            })


async def test_interrupt_read(client: Client, mock_device):
    mock_device.read.return_value = b"\xaa\xbb"
    result = await client.call_tool("usb_interrupt_read", {
        "device_id": "1:2",
        "endpoint": 0x83,
        "length": 8,
    })
    data = json.loads(result.content[0].text)
    assert data["hex"] == "aabb"


async def test_interrupt_write_blocked(client: Client, mock_device):
    """Interrupt write should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError, match="elicitation"):
            await client.call_tool("usb_interrupt_write", {
                "device_id": "1:2",
                "endpoint": 0x04,
                "data_hex": "cafe",
            })


async def test_isochronous_read(client: Client, mock_device):
    mock_device.read.return_value = b"\x10\x20\x30"
    result = await client.call_tool("usb_isochronous_read", {
        "device_id": "1:2",
        "endpoint": 0x85,
        "length": 64,
    })
    data = json.loads(result.content[0].text)
    assert data["hex"] == "102030"
    assert data["endpoint"] == "0x85"
    assert data["length"] == 3


async def test_isochronous_write_blocked(client: Client, mock_device):
    """Isochronous write should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError, match="elicitation"):
            await client.call_tool("usb_isochronous_write", {
                "device_id": "1:2",
                "endpoint": 0x06,
                "data_hex": "aabbcc",
            })


async def test_isochronous_write_with_ungated(client: Client, mock_device):
    mock_device.write.return_value = 3
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool("usb_isochronous_write", {
            "device_id": "1:2",
            "endpoint": 0x06,
            "data_hex": "aabbcc",
        })
    data = json.loads(result.content[0].text)
    assert data["status"] == "ok"
    assert data["bytes_written"] == 3
    assert data["endpoint"] == "0x06"


async def test_get_string_descriptor(client: Client, mock_device):
    result = await client.call_tool("get_string_descriptor", {
        "device_id": "1:2",
        "index": 2,
    })
    data = json.loads(result.content[0].text)
    assert data["value"] == "TestProduct"


async def test_invalid_hex_string(client: Client, mock_device):
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        with pytest.raises(ToolError, match="Invalid hex"):
            await client.call_tool("usb_control_write", {
                "device_id": "1:2",
                "request_type": 0x40,
                "request": 0x01,
                "value": 0,
                "index": 0,
                "data_hex": "zzzz",
            })


async def test_length_validation(client: Client, mock_device):
    with pytest.raises(ToolError, match="length must be"):
        await client.call_tool("usb_control_read", {
            "device_id": "1:2",
            "request_type": 0x80,
            "request": 0x06,
            "value": 0,
            "index": 0,
            "length": -1,
        })


async def test_length_too_large(client: Client, mock_device):
    with pytest.raises(ToolError, match="length must be"):
        await client.call_tool("usb_bulk_read", {
            "device_id": "1:2",
            "endpoint": 0x81,
            "length": 999999999,
        })
