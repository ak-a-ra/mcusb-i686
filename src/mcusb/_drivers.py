"""Kernel driver management and interface claiming."""

import json
import os
import sys

import usb.core
import usb.util
from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.elicitation import AcceptedElicitation, CancelledElicitation

from mcusb._state import find_device, get_state, mcp, permission_error_info


async def _confirm_or_abort(ctx: Context, message: str, operation: str) -> None:
    """Elicit user confirmation; raise ToolError or return silently to proceed."""
    try:
        result = await ctx.elicit(
            message,
            {
                "confirm": {"title": "Yes, proceed"},
                "deny": {"title": "No, cancel"},
            },
        )
    except Exception:
        # Client doesn't implement elicitation at the protocol level
        result = CancelledElicitation()

    if isinstance(result, AcceptedElicitation) and result.data == "confirm":
        return
    if isinstance(result, CancelledElicitation):
        if not os.environ.get("MCUSB_ALLOW_UNGATED_WRITES"):
            raise ToolError(
                "Write operations require user confirmation, but this client does not "
                "support elicitation. Set MCUSB_ALLOW_UNGATED_WRITES=1 to override."
            )
        print(f"mcusb: elicitation unavailable, proceeding with {operation}", file=sys.stderr)
        return
    raise ToolError("Operation cancelled by user.")


@mcp.tool()
async def check_kernel_driver(device_id: str, interface_number: int = 0) -> str:
    """Check if a kernel driver is attached to a device interface.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number to check (default 0)
    """
    dev = find_device(device_id)
    try:
        attached = dev.is_kernel_driver_active(interface_number)
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "kernel_driver_active": attached,
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Error checking kernel driver: {e}") from e


@mcp.tool()
async def detach_kernel_driver(
    device_id: str, interface_number: int, ctx: Context
) -> str:
    """Detach the kernel driver from a USB interface. This removes OS control.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number to detach driver from
    """
    dev = find_device(device_id)

    await _confirm_or_abort(
        ctx,
        f"Detach kernel driver from {device_id} interface {interface_number}?\n"
        f"This removes OS control of the interface until reattached.",
        f"detach kernel driver {device_id}:{interface_number}",
    )

    try:
        if not dev.is_kernel_driver_active(interface_number):
            return json.dumps({
                "device_id": device_id,
                "interface_number": interface_number,
                "status": "no_driver",
                "message": "No kernel driver was attached",
            })

        dev.detach_kernel_driver(interface_number)
        print(
            f"mcusb: detached kernel driver {device_id}:{interface_number}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "status": "detached",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Error detaching kernel driver: {e}") from e


@mcp.tool()
async def reattach_kernel_driver(device_id: str, interface_number: int) -> str:
    """Reattach the kernel driver to restore OS control of a USB interface.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number to reattach driver to
    """
    dev = find_device(device_id)

    try:
        if dev.is_kernel_driver_active(interface_number):
            return json.dumps({
                "device_id": device_id,
                "interface_number": interface_number,
                "status": "already_active",
                "message": "Kernel driver is already attached",
            })

        dev.attach_kernel_driver(interface_number)
        print(
            f"mcusb: reattached kernel driver {device_id}:{interface_number}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "status": "reattached",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Error reattaching kernel driver: {e}") from e


@mcp.tool()
async def set_configuration(
    device_id: str,
    config_value: int,
    ctx: Context,
) -> str:
    """Switch the active USB configuration. Releases all claimed interfaces first.

    Most devices have a single configuration, but some (like composite devices)
    expose multiple. Changing configuration invalidates all interface claims.

    Args:
        device_id: Device identifier in "bus:addr" format
        config_value: bConfigurationValue to activate (from inspect_device output)
    """
    dev = find_device(device_id)
    state = get_state(ctx)

    await _confirm_or_abort(
        ctx,
        f"Switch {device_id} to configuration {config_value}?\n"
        f"This will release all claimed interfaces on this device.",
        f"set_configuration {device_id} -> {config_value}",
    )

    # Release all tracked claims for this device before switching
    if device_id in state.claimed:
        for claim in state.claimed[device_id]:
            try:
                usb.util.release_interface(claim.device, claim.interface_number)
            except Exception:
                pass
        del state.claimed[device_id]

    try:
        dev.set_configuration(config_value)
        print(
            f"mcusb: set configuration {device_id} -> {config_value}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "config_value": config_value,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Failed to set configuration: {e}") from e


@mcp.tool()
async def set_interface_alt(
    device_id: str,
    interface_number: int,
    alt_setting: int,
    ctx: Context,
) -> str:
    """Switch an interface to a different alternate setting.

    Alternate settings change the endpoint configuration (e.g. bandwidth)
    without switching the entire USB configuration. Common in audio/video
    devices that have zero-bandwidth idle and active streaming modes.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number
        alt_setting: Alternate setting number to activate
    """
    dev = find_device(device_id)

    await _confirm_or_abort(
        ctx,
        f"Switch {device_id} interface {interface_number} to alt setting {alt_setting}?",
        f"set_interface_alt {device_id}:{interface_number} -> alt {alt_setting}",
    )

    try:
        dev.set_interface_altsetting(interface_number, alt_setting)
        print(
            f"mcusb: set alt setting {device_id}:{interface_number} -> {alt_setting}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "alt_setting": alt_setting,
            "status": "ok",
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Failed to set alt setting: {e}") from e


@mcp.tool()
async def claim_interface(
    device_id: str,
    interface_number: int = 0,
    detach_kernel: bool = True,
    ctx: Context = None,
) -> str:
    """Claim a USB interface for direct I/O. Auto-detaches kernel driver if needed.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number to claim (default 0)
        detach_kernel: Auto-detach kernel driver if attached (default True)
    """
    dev = find_device(device_id)
    state = get_state(ctx)
    had_kernel = False

    try:
        if detach_kernel and dev.is_kernel_driver_active(interface_number):
            await _confirm_or_abort(
                ctx,
                f"Claiming interface {interface_number} on {device_id} requires "
                f"detaching the kernel driver. This removes OS control of the device.",
                f"detach+claim {device_id}:{interface_number}",
            )
            dev.detach_kernel_driver(interface_number)
            had_kernel = True
            print(
                f"mcusb: auto-detached kernel driver {device_id}:{interface_number}",
                file=sys.stderr,
            )

        usb.util.claim_interface(dev, interface_number)
        state.add_claim(device_id, dev, interface_number, had_kernel)
        print(
            f"mcusb: claimed interface {device_id}:{interface_number}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "status": "claimed",
            "kernel_driver_detached": had_kernel,
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Error claiming interface: {e}") from e


@mcp.tool()
async def release_interface(
    device_id: str,
    interface_number: int = 0,
    reattach_kernel: bool = True,
    ctx: Context = None,
) -> str:
    """Release a claimed USB interface, optionally reattaching the kernel driver.

    Args:
        device_id: Device identifier in "bus:addr" format
        interface_number: USB interface number to release (default 0)
        reattach_kernel: Reattach kernel driver if it was detached (default True)
    """
    dev = find_device(device_id)
    state = get_state(ctx)

    try:
        usb.util.release_interface(dev, interface_number)
        claim = state.remove_claim(device_id, interface_number)

        reattached = False
        if reattach_kernel and claim and claim.had_kernel_driver:
            try:
                dev.attach_kernel_driver(interface_number)
                reattached = True
                print(
                    f"mcusb: reattached kernel driver {device_id}:{interface_number}",
                    file=sys.stderr,
                )
            except usb.core.USBError as e:
                print(
                    f"mcusb: failed to reattach driver {device_id}:{interface_number}: {e}",
                    file=sys.stderr,
                )

        print(
            f"mcusb: released interface {device_id}:{interface_number}",
            file=sys.stderr,
        )
        return json.dumps({
            "device_id": device_id,
            "interface_number": interface_number,
            "status": "released",
            "kernel_driver_reattached": reattached,
        })
    except usb.core.USBError as e:
        if e.errno == 13:
            return json.dumps(permission_error_info(dev))
        raise ToolError(f"Error releasing interface: {e}") from e
