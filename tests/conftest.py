"""Test fixtures for mcusb."""

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from fastmcp import Client

from mcusb.server import mcp


@pytest.fixture(autouse=True)
def _reset_mcp_singleton():
    """Reset event-loop-bound state on the mcp singleton.

    FastMCP creates an asyncio.Event() at construction time. pytest-asyncio
    creates a fresh loop per test, so after test 1 the Event is bound to a
    dead loop and test 2 would crash. Re-creating these objects keeps every
    test isolated.
    """
    _PRIVATE_ATTRS = ("_started", "_lifespan_result", "_lifespan_result_set")
    for attr in _PRIVATE_ATTRS:
        if not hasattr(mcp, attr):
            raise AttributeError(
                f"FastMCP removed {attr!r} — fixture needs update "
                f"(fastmcp version may have changed)"
            )
    mcp._started = asyncio.Event()
    mcp._lifespan_result = None
    mcp._lifespan_result_set = False
    yield


def _make_endpoint(address=0x81, attributes=0x02, max_packet=512, interval=0):
    """Create a mock USB endpoint."""
    ep = MagicMock()
    ep.bEndpointAddress = address
    ep.bmAttributes = attributes
    ep.wMaxPacketSize = max_packet
    ep.bInterval = interval
    return ep


def _make_interface(number=0, cls=0x08, subcls=0x06, proto=0x50, endpoints=None):
    """Create a mock USB interface."""
    intf = MagicMock()
    intf.bInterfaceNumber = number
    intf.bAlternateSetting = 0
    intf.bInterfaceClass = cls
    intf.bInterfaceSubClass = subcls
    intf.bInterfaceProtocol = proto
    eps = endpoints or [_make_endpoint()]
    intf.bNumEndpoints = len(eps)
    intf.__iter__ = lambda self: iter(eps)
    return intf


def _make_config(value=1, interfaces=None):
    """Create a mock USB configuration."""
    cfg = MagicMock()
    cfg.bConfigurationValue = value
    intfs = interfaces or [_make_interface()]
    cfg.bNumInterfaces = len(intfs)
    cfg.bMaxPower = 250  # 500mA
    cfg.bmAttributes = 0x80  # Bus-powered
    cfg.__iter__ = lambda self: iter(intfs)
    cfg.__getitem__ = lambda self, key: intfs[key[0]] if isinstance(key, tuple) else intfs[key]
    return cfg


def _make_device(
    bus=1, address=2, vid=0x1234, pid=0x5678,
    dev_class=0x00, dev_subclass=0x00, dev_proto=0x00,
    speed=3, configs=None,
):
    """Create a mock USB device."""
    dev = MagicMock()
    dev.bus = bus
    dev.address = address
    dev.idVendor = vid
    dev.idProduct = pid
    dev.bDeviceClass = dev_class
    dev.bDeviceSubClass = dev_subclass
    dev.bDeviceProtocol = dev_proto
    dev.bcdUSB = 0x0200
    dev.bMaxPacketSize0 = 64
    dev.iManufacturer = 1
    dev.iProduct = 2
    dev.iSerialNumber = 3
    dev.speed = speed
    dev.port_number = 1
    cfgs = configs or [_make_config()]
    dev.bNumConfigurations = len(cfgs)
    dev.__iter__ = lambda self: iter(cfgs)
    dev.get_active_configuration.return_value = cfgs[0]
    dev.is_kernel_driver_active.return_value = False
    return dev


@pytest.fixture
def mock_device():
    """A mock USB device (Mass Storage class)."""
    return _make_device()


@pytest.fixture
def mock_hub():
    """A mock root hub device."""
    return _make_device(
        bus=1, address=1, vid=0x1D6B, pid=0x0002,
        dev_class=0x09, speed=3,
    )


@pytest.fixture
async def client(mock_device, mock_hub):
    """MCP client with mocked USB backend."""
    with patch("usb.core.find") as mock_find:
        def _find(find_all=False, **kwargs):
            devices = [mock_hub, mock_device]
            matched = [
                d for d in devices
                if all(getattr(d, k, None) == v for k, v in kwargs.items())
            ]
            if find_all:
                return matched
            return matched[0] if matched else None

        mock_find.side_effect = _find

        with patch("usb.util.get_string") as mock_get_string:
            def _get_string(dev, index, *args):
                strings = {1: "TestMfg", 2: "TestProduct", 3: "SN12345"}
                return strings.get(index, "")

            mock_get_string.side_effect = _get_string

            with patch("usb.util.claim_interface"), \
                 patch("usb.util.release_interface"):
                async with Client(mcp) as c:
                    yield c
