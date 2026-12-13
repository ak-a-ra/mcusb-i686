"""Hot-plug detection via pyudev — optional, Linux-only."""

import asyncio
import json
import os
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from fastmcp import Context
from fastmcp.exceptions import ToolError

from mcusb._state import mcp

HOTPLUG_BUFFER_SIZE = int(os.environ.get("MCUSB_HOTPLUG_BUFFER_SIZE", "50"))
WATCH_TIMEOUT = int(os.environ.get("MCUSB_WATCH_TIMEOUT", "30"))


def _pyudev_available() -> bool:
    """Check if pyudev is importable."""
    try:
        import pyudev  # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class HotplugEvent:
    """A single USB hotplug event."""

    action: str  # "add" or "remove"
    sys_path: str
    device_node: str | None
    vendor_id: str | None
    product_id: str | None
    product_name: str | None
    timestamp: float

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "sys_path": self.sys_path,
            "device_node": self.device_node,
            "vendor_id": self.vendor_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "timestamp": self.timestamp,
        }


@dataclass
class HotplugState:
    """Shared state between the monitor thread and async tool handlers."""

    events: deque[HotplugEvent] = field(default_factory=lambda: deque(maxlen=HOTPLUG_BUFFER_SIZE))
    signal: asyncio.Event = field(default_factory=asyncio.Event)
    unnotified_count: int = 0
    monitor_thread: threading.Thread | None = None
    stop_flag: threading.Event = field(default_factory=threading.Event)


_hotplug_state: HotplugState | None = None


def get_hotplug_state() -> HotplugState | None:
    return _hotplug_state


def _monitor_thread(state: HotplugState, loop: asyncio.AbstractEventLoop) -> None:
    """Poll pyudev for USB events, append to ring buffer, signal asyncio."""
    import pyudev

    context = pyudev.Context()
    monitor = pyudev.Monitor.from_netlink(context)
    monitor.filter_by(subsystem="usb")

    while not state.stop_flag.is_set():
        # poll with 1s timeout so we can check stop_flag
        device = monitor.poll(timeout=1)
        if device is None:
            continue

        action = device.action
        if action not in ("add", "remove"):
            continue

        event = HotplugEvent(
            action=action,
            sys_path=device.sys_path,
            device_node=device.device_node,
            vendor_id=device.get("ID_VENDOR_ID"),
            product_id=device.get("ID_MODEL_ID"),
            product_name=device.get("ID_MODEL"),
            timestamp=time.time(),
        )
        state.events.append(event)
        state.unnotified_count += 1

        # Signal the asyncio side from this thread
        try:
            loop.call_soon_threadsafe(state.signal.set)
        except RuntimeError:
            # Loop closed — we're shutting down
            break

    print("mcusb: hotplug monitor thread exiting", file=sys.stderr)


def start_hotplug_monitor(loop: asyncio.AbstractEventLoop) -> HotplugState:
    """Start the pyudev monitor daemon thread. Returns shared state."""
    global _hotplug_state
    state = HotplugState()
    _hotplug_state = state

    thread = threading.Thread(
        target=_monitor_thread,
        args=(state, loop),
        daemon=True,
        name="mcusb-hotplug",
    )
    state.monitor_thread = thread
    thread.start()
    print("mcusb: hotplug monitor started", file=sys.stderr)
    return state


def stop_hotplug_monitor() -> None:
    """Signal the monitor thread to stop and wait for it."""
    global _hotplug_state
    if _hotplug_state is None:
        return

    state = _hotplug_state
    state.stop_flag.set()
    if state.monitor_thread and state.monitor_thread.is_alive():
        state.monitor_thread.join(timeout=3)
    _hotplug_state = None
    print("mcusb: hotplug monitor stopped", file=sys.stderr)


@mcp.tool()
async def watch_hotplug(
    ctx: Context,
    timeout: int | None = None,
) -> str:
    """Watch for USB hot-plug events (device connect/disconnect).

    Long-polls for pyudev events and sends MCP resource list notifications
    when devices change. Use timeout=0 for immediate mode (return buffered
    events without waiting).

    Requires the 'hotplug' extra: pip install mcusb[hotplug]

    Args:
        timeout: Seconds to wait for events. 0 = immediate, None = default (30s).
    """
    state = get_hotplug_state()
    if state is None or state.monitor_thread is None:
        if not _pyudev_available():
            raise ToolError(
                "Hot-plug detection requires pyudev. "
                "Install with: pip install mcusb[hotplug]"
            )
        raise ToolError("Hotplug monitor not running — server may need restart.")

    t = WATCH_TIMEOUT if timeout is None else timeout

    if t == 0:
        # Immediate mode — return whatever is buffered
        events = [e.to_dict() for e in state.events]
        count = state.unnotified_count
        state.unnotified_count = 0
        return json.dumps({
            "mode": "immediate",
            "events": events,
            "total_buffered": len(events),
            "new_since_last_watch": count,
        }, indent=2)

    # Long-poll: wait for signal or timeout
    state.signal.clear()
    try:
        await asyncio.wait_for(state.signal.wait(), timeout=t)
    except asyncio.TimeoutError:
        return json.dumps({
            "mode": "timeout",
            "timeout_seconds": t,
            "events": [],
            "message": f"No USB events within {t}s",
        })

    # Event(s) arrived — collect and notify
    events = [e.to_dict() for e in state.events]
    count = state.unnotified_count
    state.unnotified_count = 0

    # Send MCP resource list changed notification
    try:
        await ctx.send_resource_list_changed()
    except Exception:
        pass  # Best-effort — some clients may not support this

    return json.dumps({
        "mode": "event",
        "events": events,
        "total_buffered": len(events),
        "new_since_last_watch": count,
    }, indent=2)


@mcp.resource("usb://events")
async def hotplug_events() -> str:
    """Snapshot of the hotplug event ring buffer as JSON."""
    state = get_hotplug_state()
    if state is None:
        return json.dumps({
            "available": False,
            "message": "Hotplug monitoring not active (pyudev not installed or not Linux)",
            "events": [],
        })
    return json.dumps({
        "available": True,
        "buffer_size": HOTPLUG_BUFFER_SIZE,
        "events": [e.to_dict() for e in state.events],
    }, indent=2)
