"""Udev rule generation for USB device permissions."""

import json
import re

from fastmcp.exceptions import ToolError

from mcusb._state import find_device, mcp


@mcp.tool()
async def generate_udev_rule(
    device_id: str,
    mode: str = "0666",
    group: str | None = None,
) -> str:
    """Generate a udev rule for persistent USB device permissions.

    Args:
        device_id: Device identifier in "bus:addr" format
        mode: File permission mode (default "0666" for world read/write)
        group: Optional group name (e.g. "plugdev") — sets MODE and GROUP
    """
    if not re.match(r"^[0-7]{4}$", mode):
        raise ToolError(f"Invalid mode '{mode}' — must be 4 octal digits (e.g. '0666')")
    if group and not re.match(r"^[a-z_][a-z0-9_-]*$", group):
        raise ToolError(f"Invalid group name '{group}'")
    dev = find_device(device_id)
    vid = f"{dev.idVendor:04x}"
    pid = f"{dev.idProduct:04x}"

    attrs = f'SUBSYSTEM=="usb", ATTR{{idVendor}}=="{vid}", ATTR{{idProduct}}=="{pid}"'
    if group:
        rule = f'{attrs}, MODE="{mode}", GROUP="{group}"'
    else:
        rule = f'{attrs}, MODE="{mode}"'

    filename = f"99-usb-{vid}-{pid}.rules"

    return json.dumps({
        "rule": rule,
        "filename": filename,
        "install_instructions": (
            f"1. Save the rule:\n"
            f"   sudo tee /etc/udev/rules.d/{filename} <<< '{rule}'\n"
            f"2. Reload udev rules:\n"
            f"   sudo udevadm control --reload-rules\n"
            f"3. Re-plug the device or trigger:\n"
            f"   sudo udevadm trigger"
        ),
    }, indent=2)
