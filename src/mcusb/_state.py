"""FastMCP server instance and lifespan management."""

import asyncio
import atexit
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import usb.core
import usb.util
from fastmcp import FastMCP

DEFAULT_TIMEOUT = int(os.environ.get("MCUSB_DEFAULT_TIMEOUT", "1000"))
MAX_TRANSFER_SIZE = int(os.environ.get("MCUSB_MAX_TRANSFER_SIZE", "1048576"))  # 1 MB

INSTRUCTIONS = """\
USB device bridge — enumerate, inspect, and transfer data with USB devices \
through structured tools.

Workflow: list_usb_devices -> inspect_device / find_endpoints -> \
claim_interface -> read/write -> release_interface

Device IDs use "bus:addr" format (e.g. "1:1" for root hub). \
Use list_usb_devices() to discover devices.

All data transfers use hex strings for binary data \
(e.g. "48656c6c6f" for "Hello").

Write operations require user confirmation via elicitation.
"""


@dataclass
class ClaimedInterface:
    """Track a claimed USB interface for cleanup."""

    device: usb.core.Device
    interface_number: int
    had_kernel_driver: bool


@dataclass
class DeviceState:
    """Track open USB devices and claimed interfaces."""

    claimed: dict[str, list[ClaimedInterface]] = field(default_factory=dict)

    def add_claim(
        self,
        device_id: str,
        device: usb.core.Device,
        interface_number: int,
        had_kernel_driver: bool,
    ):
        existing = self.claimed.get(device_id, [])
        for claim in existing:
            if claim.interface_number == interface_number:
                return  # already claimed
        if device_id not in self.claimed:
            self.claimed[device_id] = []
        self.claimed[device_id].append(
            ClaimedInterface(device, interface_number, had_kernel_driver)
        )

    def get_device(self, device_id: str) -> usb.core.Device | None:
        """Return the device handle used for claims, if any interface is claimed."""
        claims = self.claimed.get(device_id)
        if claims:
            return claims[0].device
        return None

    def remove_claim(self, device_id: str, interface_number: int) -> ClaimedInterface | None:
        if device_id not in self.claimed:
            return None
        for i, claim in enumerate(self.claimed[device_id]):
            if claim.interface_number == interface_number:
                self.claimed[device_id].pop(i)
                if not self.claimed[device_id]:
                    del self.claimed[device_id]
                return claim
        return None

    def cleanup_sync(self):
        """Synchronous cleanup — atexit fallback."""
        for device_id, claims in list(self.claimed.items()):
            for claim in claims:
                try:
                    usb.util.release_interface(claim.device, claim.interface_number)
                except Exception as e:
                    print(
                        f"mcusb: atexit release failed "
                        f"{device_id}:{claim.interface_number}: {e}",
                        file=sys.stderr,
                    )
                if claim.had_kernel_driver:
                    try:
                        claim.device.attach_kernel_driver(claim.interface_number)
                    except Exception as e:
                        print(
                            f"mcusb: atexit driver reattach failed "
                            f"{device_id}:{claim.interface_number}: {e}",
                            file=sys.stderr,
                        )
        self.claimed.clear()
        print("mcusb: cleanup complete (atexit)", file=sys.stderr)

    async def cleanup(self):
        """Release all claimed interfaces and reattach kernel drivers."""
        for device_id, claims in list(self.claimed.items()):
            for claim in claims:
                try:
                    usb.util.release_interface(claim.device, claim.interface_number)
                    print(
                        f"mcusb: released interface {claim.interface_number} on {device_id}",
                        file=sys.stderr,
                    )
                except Exception as e:
                    print(
                        f"mcusb: failed to release {device_id}:{claim.interface_number}: {e}",
                        file=sys.stderr,
                    )
                if claim.had_kernel_driver:
                    try:
                        claim.device.attach_kernel_driver(claim.interface_number)
                        print(
                            f"mcusb: reattached driver on {device_id}:{claim.interface_number}",
                            file=sys.stderr,
                        )
                    except Exception as e:
                        print(
                            f"mcusb: driver reattach failed {device_id}:{claim.interface_number}"
                            f": {e}",
                            file=sys.stderr,
                        )
        self.claimed.clear()


_state: DeviceState | None = None


def _atexit_cleanup():
    if _state:
        _state.cleanup_sync()


atexit.register(_atexit_cleanup)


@asynccontextmanager
async def lifespan(server: FastMCP):
    """Manage USB device state lifecycle."""
    global _state
    state = DeviceState()
    _state = state
    print("mcusb: USB MCP server starting", file=sys.stderr)

    # Start hotplug monitor if pyudev is available
    _hotplug_stop = None
    try:
        from mcusb._hotplug import start_hotplug_monitor, stop_hotplug_monitor
        start_hotplug_monitor(asyncio.get_running_loop())
        _hotplug_stop = stop_hotplug_monitor
    except ImportError:
        print("mcusb: pyudev not available, hotplug detection disabled", file=sys.stderr)

    try:
        yield state
    finally:
        if _hotplug_stop:
            _hotplug_stop()
        await state.cleanup()
        _state = None
        print("mcusb: USB resources released", file=sys.stderr)


def get_state(ctx) -> DeviceState:
    """Get DeviceState from the request context."""
    state = ctx.request_context.lifespan_context
    if not isinstance(state, DeviceState):
        raise RuntimeError("DeviceState not available — server lifespan not running")
    return state


def find_device(device_id: str) -> usb.core.Device:
    """Find a USB device by 'bus:addr' string.

    If the device has claimed interfaces, returns the same handle used for
    claiming — this is required because libusb binds claims to a specific
    file descriptor.
    """
    try:
        bus, addr = device_id.split(":")
        bus_num = int(bus)
        addr_num = int(addr)
    except (ValueError, AttributeError):
        from fastmcp.exceptions import ToolError

        raise ToolError(f"Invalid device_id '{device_id}' — expected 'bus:addr' (e.g. '1:1')")

    # Reuse the handle from an active claim if one exists
    if _state is not None:
        existing = _state.get_device(device_id)
        if existing is not None:
            return existing

    dev = usb.core.find(bus=bus_num, address=addr_num)
    if dev is None:
        from fastmcp.exceptions import ToolError

        raise ToolError(f"USB device {device_id} not found — it may have been disconnected")
    return dev


def device_id_from(dev: usb.core.Device) -> str:
    """Build a device_id string from a pyusb Device."""
    return f"{dev.bus}:{dev.address}"


def permission_error_info(dev: usb.core.Device) -> dict:
    """Build structured permission error with device path and hints."""
    device_id = device_id_from(dev)
    bus = f"{dev.bus:03d}"
    addr = f"{dev.address:03d}"
    dev_path = f"/dev/bus/usb/{bus}/{addr}"
    return {
        "error": "permission_denied",
        "device_id": device_id,
        "dev_path": dev_path,
        "hint": (
            f"No permission to access {dev_path}. Options:\n"
            f"1. Run with sudo (temporary)\n"
            f"2. Use generate_udev_rule(device_id='{device_id}') "
            f"to create a persistent rule\n"
            f"3. Add your user to the 'plugdev' group"
        ),
    }


mcp = FastMCP(
    name="mcusb",
    instructions=INSTRUCTIONS,
    lifespan=lifespan,
)
