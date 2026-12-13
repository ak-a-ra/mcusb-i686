"""Tests for USB class/subclass/protocol lookup tables."""

from mcusb._classes import (
    class_name,
    endpoint_direction,
    protocol_name,
    speed_name,
    subclass_name,
    transfer_type_name,
)


def test_class_name_known():
    assert class_name(0x09) == "Hub"
    assert class_name(0x08) == "Mass Storage"
    assert class_name(0x03) == "Human Interface Device (HID)"


def test_class_name_unknown():
    result = class_name(0xAB)
    assert "0xAB" in result
    assert "Unknown" in result


def test_subclass_name_known():
    assert subclass_name(0x08, 0x06) == "SCSI Transparent"
    assert subclass_name(0x03, 0x01) == "Boot Interface"


def test_subclass_name_unknown():
    result = subclass_name(0xFF, 0x01)
    assert "0x01" in result


def test_protocol_name_known():
    assert protocol_name(0x03, 0x01, 0x01) == "Keyboard"
    assert protocol_name(0x03, 0x01, 0x02) == "Mouse"
    assert protocol_name(0x08, 0x06, 0x50) == "Bulk-Only Transport"


def test_protocol_name_unknown():
    result = protocol_name(0xFF, 0xFF, 0xFF)
    assert "0xFF" in result


def test_speed_name():
    assert speed_name(None) == "unknown"
    assert speed_name(1) == "Low (1.5 Mbps)"
    assert speed_name(3) == "High (480 Mbps)"
    assert speed_name(4) == "SuperSpeed (5 Gbps)"


def test_speed_name_unknown():
    result = speed_name(99)
    assert "99" in result


def test_transfer_type_name():
    assert transfer_type_name(0x00) == "Control"
    assert transfer_type_name(0x02) == "Bulk"
    assert transfer_type_name(0x03) == "Interrupt"
    # bmAttributes has other bits too — only lower 2 matter
    assert transfer_type_name(0x82) == "Bulk"


def test_endpoint_direction():
    assert endpoint_direction(0x81) == "IN"
    assert endpoint_direction(0x02) == "OUT"
    assert endpoint_direction(0x80) == "IN"
    assert endpoint_direction(0x00) == "OUT"
