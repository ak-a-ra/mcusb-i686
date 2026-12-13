"""Enumeration tools — list devices, topology."""

import json

import usb.core
import usb.util

from mcusb._classes import class_name, speed_name
from mcusb._state import device_id_from, mcp


@mcp.tool()
async def list_usb_devices(
    class_id: int | None = None,
    vendor_id: int | None = None,
    product_id: int | None = None,
    grep: str | None = None,
) -> str:
    """List connected USB devices with optional filtering.

    Args:
        class_id: Filter by USB class code (e.g. 0x08 for Mass Storage)
        vendor_id: Filter by vendor ID (e.g. 0x1d6b for Linux Foundation)
        product_id: Filter by product ID
        grep: Case-insensitive text search across device description fields
    """
    kwargs: dict = {}
    if vendor_id is not None:
        kwargs["idVendor"] = vendor_id
    if product_id is not None:
        kwargs["idProduct"] = product_id

    devices = list(usb.core.find(find_all=True, **kwargs))

    results = []
    for dev in devices:
        dev_class = dev.bDeviceClass
        # Class 0 means per-interface — check first interface for actual class
        if dev_class == 0:
            try:
                cfg = dev.get_active_configuration()
                if cfg:
                    intf = cfg[(0, 0)]
                    dev_class = intf.bInterfaceClass
            except (usb.core.USBError, ValueError, IndexError):
                pass

        if class_id is not None and dev_class != class_id:
            continue

        cls = class_name(dev_class)
        did = device_id_from(dev)
        vid_pid = f"{dev.idVendor:04x}:{dev.idProduct:04x}"
        spd = speed_name(getattr(dev, "speed", None))

        manufacturer = ""
        product = ""
        try:
            if dev.iManufacturer:
                manufacturer = usb.util.get_string(dev, dev.iManufacturer) or ""
        except (usb.core.USBError, ValueError):
            pass
        try:
            if dev.iProduct:
                product = usb.util.get_string(dev, dev.iProduct) or ""
        except (usb.core.USBError, ValueError):
            pass

        entry = {
            "device_id": did,
            "vid_pid": vid_pid,
            "class": cls,
            "speed": spd,
            "manufacturer": manufacturer,
            "product": product,
        }

        if grep:
            searchable = " ".join(str(v) for v in entry.values()).lower()
            if grep.lower() not in searchable:
                continue

        results.append(entry)

    if not results:
        return "No USB devices found matching the criteria."

    return json.dumps(results, indent=2)


@mcp.tool()
async def usb_topology() -> str:
    """Show USB device tree organized by bus — reveals physical port relationships.

    Returns a hierarchical view of all USB buses with their connected devices,
    showing hub/device relationships and port numbers.
    """
    devices = list(usb.core.find(find_all=True))
    if not devices:
        return "No USB devices found."

    buses: dict[int, list] = {}
    for dev in devices:
        buses.setdefault(dev.bus, []).append(dev)

    lines = []
    for bus_num in sorted(buses):
        bus_devices = sorted(buses[bus_num], key=lambda d: d.address)
        lines.append(f"Bus {bus_num:03d}")

        for dev in bus_devices:
            vid_pid = f"{dev.idVendor:04x}:{dev.idProduct:04x}"
            did = device_id_from(dev)
            cls = class_name(dev.bDeviceClass)
            spd = speed_name(getattr(dev, "speed", None))

            product = ""
            try:
                if dev.iProduct:
                    product = usb.util.get_string(dev, dev.iProduct) or ""
            except (usb.core.USBError, ValueError):
                pass

            port = getattr(dev, "port_number", None)
            port_str = f"port {port}" if port else "root"

            indent = "  \u251c\u2500 " if dev != bus_devices[-1] else "  \u2514\u2500 "
            label = product or cls
            lines.append(f"{indent}[{did}] {vid_pid} {label} ({spd}, {port_str})")

    return "\n".join(lines)
