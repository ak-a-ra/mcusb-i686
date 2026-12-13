"""Data transfer tools — control, bulk, interrupt I/O with hex string encoding."""

import json
import sys

import usb.core
from fastmcp import Context
from fastmcp.exceptions import ToolError

from mcusb._drivers import _confirm_or_abort
from mcusb._state import (
    DEFAULT_TIMEOUT,
    MAX_TRANSFER_SIZE,
    find_device,
    mcp,
    permission_error_info,
)


def _bytes_to_hex(data: bytes | list[int]) -> str:
    """Convert bytes/array to hex string."""
    if isinstance(data, (bytes, bytearray)):
        return data.hex()
    return bytes(data).hex()


def _hex_to_bytes(hex_str: str) -> bytes:
    """Convert hex string to bytes."""
    try:
        return bytes.fromhex(hex_str)
    except ValueError as e:
        raise ToolError(f"Invalid hex string: {e}") from e


def _try_decode(data: bytes) -> str:
    """Try to decode bytes as UTF-8, return empty string if not text-like."""
    try:
        text = data.decode("utf-8", errors="replace")
        if all(c.isprintable() or c in "\n\r\t" for c in text):
            return text
    except Exception:
        pass
    return ""


def _validate_length(length: int) -> None:
    """Validate transfer length is within bounds."""
    if length < 0 or length > MAX_TRANSFER_SIZE:
        raise ToolError(f"length must be between 0 and {MAX_TRANSFER_SIZE} (got {length})")


def _validate_data_size(data: bytes) -> None:
    """Validate transfer data is within bounds."""
    if len(data) > MAX_TRANSFER_SIZE:
        raise ToolError(
            f"Data too large ({len(data)} bytes, max {MAX_TRANSFER_SIZE})"
        )


def _resolve_timeout(timeout: int | None) -> int:
    """Resolve timeout: None uses default, explicit values (including 0) pass through."""
    return DEFAULT_TIMEOUT if timeout is None else timeout


# --- Control Transfers ---


@mcp.tool()
async def usb_control_read(
    device_id: str,
    request_type: int,
    request: int,
    value: int,
    index: int,
    length: int,
    timeout: int | None = None,
) -> str:
    """Control IN transfer — read data from a USB device via control pipe.

    Args:
        device_id: Device identifier in "bus:addr" format
        request_type: bmRequestType byte (e.g. 0x80 for standard device-to-host)
        request: bRequest byte (e.g. 0x06 for GET_DESCRIPTOR)
        value: wValue (request-specific)
        index: wIndex (request-specific)
        length: Maximum number of bytes to read
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    _validate_length(length)
    dev = find_device(device_id)
    t = _resolve_timeout(timeout)

    try:
        data = dev.ctrl_transfer(request_type, request, value, index, length, t)
        raw = bytes(data)
        decoded = _try_decode(raw)
        result = {
            "device_id": device_id,
            "hex": _bytes_to_hex(raw),
            "length": len(raw),
        }
        if decoded:
            result["text"] = decoded
        return json.dumps(result, indent=2)
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Control read failed: {e}") from e


@mcp.tool()
async def usb_control_write(
    device_id: str,
    request_type: int,
    request: int,
    value: int,
    index: int,
    data_hex: str,
    ctx: Context,
    timeout: int | None = None,
) -> str:
    """Control OUT transfer — write data to a USB device via control pipe.

    Args:
        device_id: Device identifier in "bus:addr" format
        request_type: bmRequestType byte (e.g. 0x40 for vendor host-to-device)
        request: bRequest byte
        value: wValue (request-specific)
        index: wIndex (request-specific)
        data_hex: Hex-encoded data to send (e.g. "48656c6c6f" for "Hello")
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    dev = find_device(device_id)
    data = _hex_to_bytes(data_hex)
    _validate_data_size(data)
    t = _resolve_timeout(timeout)

    await _confirm_or_abort(
        ctx,
        f"Send control write to {device_id}:\n"
        f"  request_type=0x{request_type:02X} request=0x{request:02X}\n"
        f"  value=0x{value:04X} index=0x{index:04X}\n"
        f"  data={data_hex} ({len(data)} bytes)",
        f"control write to {device_id}",
    )

    try:
        bytes_written = dev.ctrl_transfer(request_type, request, value, index, data, t)
        print(
            f"mcusb: control write {device_id} req=0x{request:02X} {len(data)}B",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "bytes_written": bytes_written,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Control write failed: {e}") from e


# --- Bulk Transfers ---


@mcp.tool()
async def usb_bulk_read(
    device_id: str,
    endpoint: int,
    length: int,
    timeout: int | None = None,
) -> str:
    """Bulk IN transfer — read data from a claimed interface endpoint.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x81 for EP1 IN)
        length: Maximum number of bytes to read
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    _validate_length(length)
    dev = find_device(device_id)
    t = _resolve_timeout(timeout)

    try:
        data = dev.read(endpoint, length, t)
        raw = bytes(data)
        decoded = _try_decode(raw)
        result = {
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "hex": _bytes_to_hex(raw),
            "length": len(raw),
        }
        if decoded:
            result["text"] = decoded
        return json.dumps(result, indent=2)
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Bulk read failed: {e}") from e


@mcp.tool()
async def usb_bulk_write(
    device_id: str,
    endpoint: int,
    data_hex: str,
    ctx: Context,
    timeout: int | None = None,
) -> str:
    """Bulk OUT transfer — write data to a claimed interface endpoint.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x02 for EP2 OUT)
        data_hex: Hex-encoded data to send
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    dev = find_device(device_id)
    data = _hex_to_bytes(data_hex)
    _validate_data_size(data)
    t = _resolve_timeout(timeout)

    await _confirm_or_abort(
        ctx,
        f"Send bulk write to {device_id} endpoint 0x{endpoint:02X}:\n"
        f"  data={data_hex} ({len(data)} bytes)",
        f"bulk write to {device_id}:0x{endpoint:02X}",
    )

    try:
        bytes_written = dev.write(endpoint, data, t)
        print(
            f"mcusb: bulk write {device_id} ep=0x{endpoint:02X} {len(data)}B",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "bytes_written": bytes_written,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Bulk write failed: {e}") from e


# --- Interrupt Transfers ---


@mcp.tool()
async def usb_interrupt_read(
    device_id: str,
    endpoint: int,
    length: int,
    timeout: int | None = None,
) -> str:
    """Interrupt IN transfer — read data from an interrupt endpoint.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x81 for EP1 IN)
        length: Maximum number of bytes to read
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    _validate_length(length)
    dev = find_device(device_id)
    t = _resolve_timeout(timeout)

    try:
        data = dev.read(endpoint, length, t)
        raw = bytes(data)
        decoded = _try_decode(raw)
        result = {
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "hex": _bytes_to_hex(raw),
            "length": len(raw),
        }
        if decoded:
            result["text"] = decoded
        return json.dumps(result, indent=2)
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Interrupt read failed: {e}") from e


@mcp.tool()
async def usb_interrupt_write(
    device_id: str,
    endpoint: int,
    data_hex: str,
    ctx: Context,
    timeout: int | None = None,
) -> str:
    """Interrupt OUT transfer — write data to an interrupt endpoint.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x02 for EP2 OUT)
        data_hex: Hex-encoded data to send
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    dev = find_device(device_id)
    data = _hex_to_bytes(data_hex)
    _validate_data_size(data)
    t = _resolve_timeout(timeout)

    await _confirm_or_abort(
        ctx,
        f"Send interrupt write to {device_id} endpoint 0x{endpoint:02X}:\n"
        f"  data={data_hex} ({len(data)} bytes)",
        f"interrupt write to {device_id}:0x{endpoint:02X}",
    )

    try:
        bytes_written = dev.write(endpoint, data, t)
        print(
            f"mcusb: interrupt write {device_id} ep=0x{endpoint:02X} {len(data)}B",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "bytes_written": bytes_written,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Interrupt write failed: {e}") from e


# --- Isochronous Transfers ---


@mcp.tool()
async def usb_isochronous_read(
    device_id: str,
    endpoint: int,
    length: int,
    timeout: int | None = None,
) -> str:
    """Isochronous IN transfer — read streaming data from an isochronous endpoint.

    Used for time-sensitive data like audio or video. Unlike bulk transfers,
    isochronous transfers have guaranteed bandwidth but no retry on error.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x81 for EP1 IN)
        length: Maximum number of bytes to read
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    _validate_length(length)
    dev = find_device(device_id)
    t = _resolve_timeout(timeout)

    try:
        data = dev.read(endpoint, length, t)
        raw = bytes(data)
        decoded = _try_decode(raw)
        result = {
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "hex": _bytes_to_hex(raw),
            "length": len(raw),
        }
        if decoded:
            result["text"] = decoded
        return json.dumps(result, indent=2)
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Isochronous read failed: {e}") from e


@mcp.tool()
async def usb_isochronous_write(
    device_id: str,
    endpoint: int,
    data_hex: str,
    ctx: Context,
    timeout: int | None = None,
) -> str:
    """Isochronous OUT transfer — write streaming data to an isochronous endpoint.

    Used for time-sensitive data like audio or video. Unlike bulk transfers,
    isochronous transfers have guaranteed bandwidth but no retry on error.

    Args:
        device_id: Device identifier in "bus:addr" format
        endpoint: Endpoint address (e.g. 0x02 for EP2 OUT)
        data_hex: Hex-encoded data to send
        timeout: Timeout in milliseconds (default from MCUSB_DEFAULT_TIMEOUT env var)
    """
    dev = find_device(device_id)
    data = _hex_to_bytes(data_hex)
    _validate_data_size(data)
    t = _resolve_timeout(timeout)

    await _confirm_or_abort(
        ctx,
        f"Send isochronous write to {device_id} endpoint 0x{endpoint:02X}:\n"
        f"  data={data_hex} ({len(data)} bytes)",
        f"isochronous write to {device_id}:0x{endpoint:02X}",
    )

    try:
        bytes_written = dev.write(endpoint, data, t)
        print(
            f"mcusb: isochronous write {device_id} ep=0x{endpoint:02X} {len(data)}B",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "endpoint": f"0x{endpoint:02X}",
            "bytes_written": bytes_written,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Isochronous write failed: {e}") from e


# --- String Descriptors ---


@mcp.tool()
async def get_string_descriptor(
    device_id: str,
    index: int,
    langid: int | None = None,
) -> str:
    """Read a string descriptor by index from a USB device.

    Args:
        device_id: Device identifier in "bus:addr" format
        index: String descriptor index (0 returns supported language IDs)
        langid: Language ID (default: first supported language)
    """
    dev = find_device(device_id)

    try:
        if langid is not None:
            value = usb.util.get_string(dev, index, langid)
        else:
            value = usb.util.get_string(dev, index)
        return json.dumps({
            "device_id": device_id,
            "index": index,
            "value": value or "",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Failed to read string descriptor {index}: {e}") from e
