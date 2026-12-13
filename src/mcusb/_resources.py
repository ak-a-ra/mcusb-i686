"""MCP resources — live device data and reference tables."""

import json

import usb.core
import usb.util

from mcusb._classes import USB_CLASSES, class_name, speed_name
from mcusb._state import device_id_from, mcp


@mcp.resource("usb://devices")
async def device_list() -> str:
    """Live JSON list of connected USB devices."""
    devices = list(usb.core.find(find_all=True))
    results = []
    for dev in devices:
        cls = class_name(dev.bDeviceClass)
        did = device_id_from(dev)
        vid_pid = f"{dev.idVendor:04x}:{dev.idProduct:04x}"
        spd = speed_name(getattr(dev, "speed", None))

        product = ""
        try:
            if dev.iProduct:
                product = usb.util.get_string(dev, dev.iProduct) or ""
        except (usb.core.USBError, ValueError):
            pass

        results.append({
            "device_id": did,
            "vid_pid": vid_pid,
            "class": cls,
            "speed": spd,
            "product": product,
        })

    return json.dumps(results, indent=2)


@mcp.resource("usb://classes")
async def class_reference() -> str:
    """USB class code reference table."""
    table = [
        {"code": f"0x{code:02X}", "name": name}
        for code, name in sorted(USB_CLASSES.items())
    ]
    return json.dumps(table, indent=2)


@mcp.resource("usb://{device_id}/info")
async def device_info(device_id: str) -> str:
    """Full descriptor tree for a specific USB device."""
    from mcusb._inspect import inspect_device

    return await inspect_device(device_id, include_endpoints=True)
