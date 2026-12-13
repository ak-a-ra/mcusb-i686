"""Smoke test: connect to a running mcusb HTTP server and list its tools.

Usage: python smoke_http.py [URL]    (default http://127.0.0.1:8765/mcp)
Exit code 0 = server answered and exposes at least the 23 upstream tools.
"""

import asyncio
import sys
import time

from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"
MIN_TOOLS = 23  # upstream mcusb 2026.3.6.2 ships 23 tools
WAIT_SECONDS = 40


async def list_tools_once() -> list[str]:
    async with Client(URL) as client:
        return sorted(t.name for t in await client.list_tools())


def main() -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            names = asyncio.run(list_tools_once())
        except Exception as exc:  # server may still be starting
            last_error = exc
            time.sleep(1)
            continue
        print(f"{len(names)} tools at {URL}")
        if len(names) < MIN_TOOLS:
            sys.exit(f"expected at least {MIN_TOOLS} tools, got {len(names)}")
        return
    sys.exit(f"no answer from {URL} after {WAIT_SECONDS}s: {last_error!r}")


if __name__ == "__main__":
    main()
