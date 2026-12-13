"""mcusb entry point — USB MCP server."""

import os
import sys

import mcusb._drivers  # noqa: F401
import mcusb._enumerate  # noqa: F401
import mcusb._hotplug  # noqa: F401
import mcusb._inspect  # noqa: F401
import mcusb._prompts  # noqa: F401
import mcusb._resources  # noqa: F401
import mcusb._transfers  # noqa: F401
import mcusb._udev  # noqa: F401
from mcusb import __version__
from mcusb._state import mcp  # noqa: F401


def main():
    print(f"mcusb v{__version__}", file=sys.stderr)

    # Fork addition: allow a network transport so a remote client (e.g. a phone
    # over Tailscale) can connect. Default stays stdio, same as upstream.
    transport = os.environ.get("MCUSB_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()
        return
    if transport not in ("http", "sse"):
        sys.exit(f"mcusb: MCUSB_TRANSPORT must be stdio, http or sse (got '{transport}')")
    host = os.environ.get("MCUSB_HOST", "127.0.0.1")
    port = int(os.environ.get("MCUSB_PORT", "8765"))
    print(f"mcusb: serving {transport} on {host}:{port}", file=sys.stderr)
    mcp.run(transport=transport, host=host, port=port)
