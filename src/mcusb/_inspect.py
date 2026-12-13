"""Inspection tools — device descriptors, endpoints, identification."""

import json

import usb.core
import usb.util
from fastmcp.exceptions import ToolError

from mcusb._classes import (
    class_name,
    endpoint_direction,
    protocol_name,
    speed_name,
    subclass_name,
    transfer_type_name,
)
from mcusb._state import find_device, mcp


@mcp.tool()
async def inspect_device(device_id: str, include_endpoints: bool = True) -> str:
    """Full descriptor tree for a USB device: configs, interfaces, endpoints.

    Args:
        device_id: Device identifier in "bus:addr" format (e.g. "1:1")
        include_endpoints: Include endpoint details in output (default True)
    """
    dev = find_device(device_id)

    result = {
        "device_id": device_id,
        "vid_pid": f"{dev.idVendor:04x}:{dev.idProduct:04x}",
        "class": class_name(dev.bDeviceClass),
        "subclass": subclass_name(dev.bDeviceClass, dev.bDeviceSubClass),
        "protocol": protocol_name(dev.bDeviceClass, dev.bDeviceSubClass, dev.bDeviceProtocol),
        "usb_version": f"{dev.bcdUSB >> 8}.{(dev.bcdUSB >> 4) & 0xF}{dev.bcdUSB & 0xF}",
        "speed": speed_name(getattr(dev, "speed", None)),
        "max_packet_size": dev.bMaxPacketSize0,
        "num_configurations": dev.bNumConfigurations,
    }

    for attr, idx_attr in [
        ("manufacturer", "iManufacturer"),
        ("product", "iProduct"),
        ("serial_number", "iSerialNumber"),
    ]:
        try:
            idx = getattr(dev, idx_attr, 0)
            if idx:
                result[attr] = usb.util.get_string(dev, idx) or ""
            else:
                result[attr] = ""
        except (usb.core.USBError, ValueError):
            result[attr] = "(permission denied)"

    configs = []
    for cfg in dev:
        cfg_info = {
            "configuration_value": cfg.bConfigurationValue,
            "num_interfaces": cfg.bNumInterfaces,
            "max_power_mA": cfg.bMaxPower * 2,
            "self_powered": bool(cfg.bmAttributes & 0x40),
            "remote_wakeup": bool(cfg.bmAttributes & 0x20),
            "interfaces": [],
        }

        for intf in cfg:
            intf_info = {
                "interface_number": intf.bInterfaceNumber,
                "alternate_setting": intf.bAlternateSetting,
                "class": class_name(intf.bInterfaceClass),
                "subclass": subclass_name(intf.bInterfaceClass, intf.bInterfaceSubClass),
                "protocol": protocol_name(
                    intf.bInterfaceClass, intf.bInterfaceSubClass, intf.bInterfaceProtocol
                ),
                "num_endpoints": intf.bNumEndpoints,
            }

            if include_endpoints:
                eps = []
                for ep in intf:
                    ep_info = {
                        "address": f"0x{ep.bEndpointAddress:02X}",
                        "direction": endpoint_direction(ep.bEndpointAddress),
                        "transfer_type": transfer_type_name(ep.bmAttributes),
                        "max_packet_size": ep.wMaxPacketSize,
                    }
                    if (ep.bmAttributes & 0x03) == 3:  # Interrupt
                        ep_info["interval_ms"] = ep.bInterval
                    eps.append(ep_info)
                intf_info["endpoints"] = eps

            cfg_info["interfaces"].append(intf_info)

        configs.append(cfg_info)

    result["configurations"] = configs
    return json.dumps(result, indent=2)


@mcp.tool()
async def find_endpoints(
    device_id: str,
    direction: str | None = None,
    transfer_type: str | None = None,
) -> str:
    """Find endpoints on a device matching criteria.

    Args:
        device_id: Device identifier in "bus:addr" format
        direction: Filter by direction — "in" or "out"
        transfer_type: Filter by type — "bulk", "interrupt", "isochronous", or "control"
    """
    dev = find_device(device_id)

    type_map = {
        "control": 0,
        "isochronous": 1,
        "iso": 1,
        "bulk": 2,
        "interrupt": 3,
    }
    dir_map = {"in": 0x80, "out": 0x00}

    if direction and direction.lower() not in dir_map:
        raise ToolError(f"Invalid direction '{direction}' — use 'in' or 'out'")
    if transfer_type and transfer_type.lower() not in type_map:
        raise ToolError(
            f"Invalid transfer_type '{transfer_type}' — "
            f"use 'bulk', 'interrupt', 'isochronous', or 'control'"
        )

    results = []
    for cfg in dev:
        for intf in cfg:
            for ep in intf:
                ep_dir = ep.bEndpointAddress & 0x80
                ep_type = ep.bmAttributes & 0x03

                if direction and ep_dir != dir_map[direction.lower()]:
                    continue
                if transfer_type and ep_type != type_map[transfer_type.lower()]:
                    continue

                results.append({
                    "address": f"0x{ep.bEndpointAddress:02X}",
                    "direction": endpoint_direction(ep.bEndpointAddress),
                    "transfer_type": transfer_type_name(ep.bmAttributes),
                    "max_packet_size": ep.wMaxPacketSize,
                    "interface_number": intf.bInterfaceNumber,
                    "interface_class": class_name(intf.bInterfaceClass),
                })

    if not results:
        return "No matching endpoints found."

    return json.dumps(results, indent=2)


@mcp.tool()
async def identify_device(device_id: str) -> str:
    """Concise human-readable summary of a USB device.

    Args:
        device_id: Device identifier in "bus:addr" format
    """
    dev = find_device(device_id)

    vid_pid = f"{dev.idVendor:04x}:{dev.idProduct:04x}"
    cls = class_name(dev.bDeviceClass)
    spd = speed_name(getattr(dev, "speed", None))
    bus_str = f"{dev.bus:03d}"
    addr_str = f"{dev.address:03d}"
    dev_path = f"/dev/bus/usb/{bus_str}/{addr_str}"

    manufacturer = ""
    product = ""
    serial = ""
    permission_ok = True

    try:
        if dev.iManufacturer:
            manufacturer = usb.util.get_string(dev, dev.iManufacturer) or ""
        if dev.iProduct:
            product = usb.util.get_string(dev, dev.iProduct) or ""
        if dev.iSerialNumber:
            serial = usb.util.get_string(dev, dev.iSerialNumber) or ""
    except (usb.core.USBError, ValueError):
        permission_ok = False

    result = {
        "device_id": device_id,
        "vid_pid": vid_pid,
        "manufacturer": manufacturer,
        "product": product,
        "serial_number": serial,
        "class": cls,
        "speed": spd,
        "dev_path": dev_path,
        "permission_status": "ok" if permission_ok else "denied (need root or udev rule)",
    }

    return json.dumps(result, indent=2)
