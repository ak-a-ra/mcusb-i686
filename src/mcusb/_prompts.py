"""Prompt templates for guided USB workflows."""

from mcusb._state import mcp


@mcp.prompt()
def explore_device(device_id: str = "") -> str:
    """Step-by-step guide to inspect a USB device."""
    if device_id:
        return (
            f"Explore USB device {device_id}:\n\n"
            f'1. Use identify_device(device_id="{device_id}") for a quick summary\n'
            f'2. Use inspect_device(device_id="{device_id}") for the full descriptor tree\n'
            f'3. Use find_endpoints(device_id="{device_id}") to see available endpoints\n'
            f'4. Use check_kernel_driver(device_id="{device_id}") to see driver status\n'
        )
    return (
        "Explore USB devices:\n\n"
        "1. Use list_usb_devices() to see all connected devices\n"
        "2. Use usb_topology() to see the bus/hub layout\n"
        "3. Pick a device_id and use identify_device() for a quick summary\n"
        "4. Use inspect_device() for the full descriptor tree\n"
        "5. Use find_endpoints() to discover available endpoints\n"
    )


@mcp.prompt()
def interact_with_device(device_id: str) -> str:
    """Safe workflow: inspect, claim, transfer, release."""
    return (
        f"Interact with USB device {device_id}:\n\n"
        f'1. Inspect: identify_device(device_id="{device_id}")\n'
        f'2. Check driver: check_kernel_driver(device_id="{device_id}")\n'
        f'3. Find endpoints: find_endpoints(device_id="{device_id}")\n'
        f'4. Claim interface: claim_interface(device_id="{device_id}", interface_number=0)\n'
        f"5. Transfer data using bulk/interrupt read/write tools\n"
        f'6. Release: release_interface(device_id="{device_id}", interface_number=0)\n'
    )


@mcp.prompt()
def debug_permissions(device_id: str) -> str:
    """Diagnose and fix USB permission issues."""
    return (
        f"Debug USB permissions for device {device_id}:\n\n"
        f'1. Check status: identify_device(device_id="{device_id}") — '
        f"look at permission_status\n"
        f"2. If denied, generate a udev rule: "
        f'generate_udev_rule(device_id="{device_id}")\n'
        f"3. Follow the install instructions from the udev rule output\n"
        f"4. After installing the rule and re-plugging, verify with identify_device() again\n"
        f"5. Alternative: add your user to the 'plugdev' group:\n"
        f"   sudo usermod -aG plugdev $USER\n"
        f"   (requires logout/login)\n"
    )
