"""USB class/subclass/protocol lookup tables."""

USB_CLASSES: dict[int, str] = {
    0x00: "Device (per-interface)",
    0x01: "Audio",
    0x02: "Communications (CDC)",
    0x03: "Human Interface Device (HID)",
    0x05: "Physical",
    0x06: "Image",
    0x07: "Printer",
    0x08: "Mass Storage",
    0x09: "Hub",
    0x0A: "CDC-Data",
    0x0B: "Smart Card",
    0x0D: "Content Security",
    0x0E: "Video",
    0x0F: "Personal Healthcare",
    0x10: "Audio/Video",
    0x11: "Billboard",
    0x12: "USB Type-C Bridge",
    0x13: "USB Bulk Display Protocol",
    0x14: "MCTP over USB",
    0x3C: "I3C",
    0xDC: "Diagnostic",
    0xE0: "Wireless Controller",
    0xEF: "Miscellaneous",
    0xFE: "Application Specific",
    0xFF: "Vendor Specific",
}

USB_SUBCLASSES: dict[tuple[int, int], str] = {
    # HID
    (0x03, 0x00): "No Subclass",
    (0x03, 0x01): "Boot Interface",
    # Mass Storage
    (0x08, 0x01): "RBC",
    (0x08, 0x02): "SFF-8020i (ATAPI)",
    (0x08, 0x03): "QIC-157",
    (0x08, 0x04): "UFI (Floppy)",
    (0x08, 0x05): "SFF-8070i",
    (0x08, 0x06): "SCSI Transparent",
    # CDC
    (0x02, 0x01): "Direct Line",
    (0x02, 0x02): "Abstract Control (Modem)",
    (0x02, 0x03): "Telephone",
    (0x02, 0x06): "Ethernet Networking",
    (0x02, 0x0D): "Network Control",
    # Wireless
    (0xE0, 0x01): "Bluetooth",
    (0xE0, 0x02): "UWB Radio Control",
    # Miscellaneous
    (0xEF, 0x01): "ActiveSync",
    (0xEF, 0x02): "Interface Association",
    # Application Specific
    (0xFE, 0x01): "Device Firmware Upgrade",
    (0xFE, 0x02): "IrDA Bridge",
    (0xFE, 0x03): "Test & Measurement",
}

USB_PROTOCOLS: dict[tuple[int, int, int], str] = {
    # HID Boot protocols
    (0x03, 0x01, 0x01): "Keyboard",
    (0x03, 0x01, 0x02): "Mouse",
    # Mass Storage protocols
    (0x08, 0x06, 0x50): "Bulk-Only Transport",
    (0x08, 0x06, 0x62): "UAS",
    # CDC protocols
    (0x02, 0x02, 0x01): "AT Commands (V.25ter)",
    (0x02, 0x02, 0xFF): "Vendor-Specific",
    # Hub protocols
    (0x09, 0x00, 0x00): "Full-Speed Hub",
    (0x09, 0x00, 0x01): "Hi-Speed Hub (single TT)",
    (0x09, 0x00, 0x02): "Hi-Speed Hub (multiple TT)",
    (0x09, 0x00, 0x03): "SuperSpeed Hub",
    # Wireless
    (0xE0, 0x01, 0x01): "Bluetooth Programming",
    (0xE0, 0x01, 0x04): "Bluetooth AMP",
}

SPEED_NAMES: dict[int | None, str] = {
    None: "unknown",
    0: "unknown",
    1: "Low (1.5 Mbps)",
    2: "Full (12 Mbps)",
    3: "High (480 Mbps)",
    4: "SuperSpeed (5 Gbps)",
    5: "SuperSpeed+ (10 Gbps)",
}

TRANSFER_TYPES: dict[int, str] = {
    0: "Control",
    1: "Isochronous",
    2: "Bulk",
    3: "Interrupt",
}


def class_name(class_id: int) -> str:
    """Look up USB class name by class code."""
    return USB_CLASSES.get(class_id, f"Unknown (0x{class_id:02X})")


def subclass_name(class_id: int, subclass_id: int) -> str:
    """Look up USB subclass name."""
    return USB_SUBCLASSES.get((class_id, subclass_id), f"0x{subclass_id:02X}")


def protocol_name(class_id: int, subclass_id: int, protocol_id: int) -> str:
    """Look up USB protocol name."""
    return USB_PROTOCOLS.get(
        (class_id, subclass_id, protocol_id),
        f"0x{protocol_id:02X}",
    )


def speed_name(speed: int | None) -> str:
    """Look up USB speed name."""
    return SPEED_NAMES.get(speed, f"Unknown ({speed})")


def transfer_type_name(bm_attributes: int) -> str:
    """Get transfer type from endpoint bmAttributes."""
    return TRANSFER_TYPES.get(bm_attributes & 0x03, "Unknown")


def endpoint_direction(b_endpoint_address: int) -> str:
    """Get direction from endpoint address."""
    return "IN" if b_endpoint_address & 0x80 else "OUT"
