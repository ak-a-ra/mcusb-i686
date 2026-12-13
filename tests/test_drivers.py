"""Tests for kernel driver management and interface claiming."""

import json
import os
from unittest.mock import patch

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError


async def test_check_kernel_driver(client: Client):
    result = await client.call_tool("check_kernel_driver", {"device_id": "1:2"})
    data = json.loads(result.content[0].text)
    assert data["device_id"] == "1:2"
    assert data["interface_number"] == 0
    assert data["kernel_driver_active"] is False


async def test_check_kernel_driver_active(client: Client, mock_device):
    mock_device.is_kernel_driver_active.return_value = True
    result = await client.call_tool(
        "check_kernel_driver", {"device_id": "1:2", "interface_number": 0}
    )
    data = json.loads(result.content[0].text)
    assert data["kernel_driver_active"] is True


async def test_claim_interface(client: Client):
    result = await client.call_tool(
        "claim_interface", {"device_id": "1:2", "interface_number": 0}
    )
    data = json.loads(result.content[0].text)
    assert data["status"] == "claimed"
    assert data["kernel_driver_detached"] is False


async def test_claim_interface_detaches_kernel(client: Client, mock_device):
    mock_device.is_kernel_driver_active.return_value = True
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool(
            "claim_interface", {"device_id": "1:2", "interface_number": 0}
        )
    data = json.loads(result.content[0].text)
    assert data["status"] == "claimed"
    assert data["kernel_driver_detached"] is True
    mock_device.detach_kernel_driver.assert_called_with(0)


async def test_release_interface(client: Client):
    # Claim first, then release
    await client.call_tool("claim_interface", {"device_id": "1:2", "interface_number": 0})
    result = await client.call_tool(
        "release_interface", {"device_id": "1:2", "interface_number": 0}
    )
    data = json.loads(result.content[0].text)
    assert data["status"] == "released"


async def test_release_reattaches_kernel(client: Client, mock_device):
    mock_device.is_kernel_driver_active.return_value = True
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        await client.call_tool("claim_interface", {"device_id": "1:2", "interface_number": 0})
    # After claiming, driver is detached — now release should reattach
    mock_device.is_kernel_driver_active.return_value = False
    result = await client.call_tool(
        "release_interface", {"device_id": "1:2", "interface_number": 0}
    )
    data = json.loads(result.content[0].text)
    assert data["status"] == "released"
    assert data["kernel_driver_reattached"] is True
    mock_device.attach_kernel_driver.assert_called_with(0)


async def test_detach_kernel_driver_no_elicitation(client: Client, mock_device):
    """Without MCUSB_ALLOW_UNGATED_WRITES, detach should fail (fail-closed)."""
    mock_device.is_kernel_driver_active.return_value = True
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError):
            await client.call_tool(
                "detach_kernel_driver", {"device_id": "1:2", "interface_number": 0}
            )


async def test_detach_kernel_driver_ungated(client: Client, mock_device):
    """With MCUSB_ALLOW_UNGATED_WRITES=1, detach proceeds without elicitation."""
    mock_device.is_kernel_driver_active.return_value = True
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool(
            "detach_kernel_driver", {"device_id": "1:2", "interface_number": 0}
        )
    data = json.loads(result.content[0].text)
    assert data["status"] == "detached"


async def test_reattach_kernel_driver_already_active(client: Client, mock_device):
    mock_device.is_kernel_driver_active.return_value = True
    result = await client.call_tool(
        "reattach_kernel_driver", {"device_id": "1:2", "interface_number": 0}
    )
    data = json.loads(result.content[0].text)
    assert data["status"] == "already_active"


async def test_set_configuration(client: Client, mock_device):
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool("set_configuration", {
            "device_id": "1:2",
            "config_value": 1,
        })
    data = json.loads(result.content[0].text)
    assert data["status"] == "ok"
    assert data["config_value"] == 1
    mock_device.set_configuration.assert_called_with(1)


async def test_set_configuration_blocked(client: Client, mock_device):
    """set_configuration should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError):
            await client.call_tool("set_configuration", {
                "device_id": "1:2",
                "config_value": 2,
            })


async def test_set_configuration_releases_claimed(client: Client, mock_device):
    """Switching configuration should release all claimed interfaces first."""
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        await client.call_tool("claim_interface", {
            "device_id": "1:2",
            "interface_number": 0,
        })
        result = await client.call_tool("set_configuration", {
            "device_id": "1:2",
            "config_value": 2,
        })
    data = json.loads(result.content[0].text)
    assert data["status"] == "ok"
    mock_device.set_configuration.assert_called_with(2)


async def test_set_interface_alt(client: Client, mock_device):
    with patch.dict(os.environ, {"MCUSB_ALLOW_UNGATED_WRITES": "1"}):
        result = await client.call_tool("set_interface_alt", {
            "device_id": "1:2",
            "interface_number": 0,
            "alt_setting": 1,
        })
    data = json.loads(result.content[0].text)
    assert data["status"] == "ok"
    assert data["alt_setting"] == 1
    mock_device.set_interface_altsetting.assert_called_with(0, 1)


async def test_set_interface_alt_blocked(client: Client, mock_device):
    """set_interface_alt should fail without MCUSB_ALLOW_UNGATED_WRITES."""
    env = {k: v for k, v in os.environ.items() if k != "MCUSB_ALLOW_UNGATED_WRITES"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ToolError):
            await client.call_tool("set_interface_alt", {
                "device_id": "1:2",
                "interface_number": 0,
                "alt_setting": 1,
            })


async def test_find_device_invalid_format(client: Client):
    with pytest.raises(ToolError):
        await client.call_tool("check_kernel_driver", {"device_id": "invalid"})


async def test_find_device_not_found(client: Client):
    with pytest.raises(ToolError):
        await client.call_tool("check_kernel_driver", {"device_id": "99:99"})
