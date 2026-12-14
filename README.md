# mcusb-i686

Fork of [mcusb](https://pypi.org/project/mcusb/) (USB MCP server, MIT, by Ryan Malloy), built for
**Alpine Linux 3.25 on x86 (i686)** so an old 32-bit laptop can serve USB to an agent over the network.

Differences from upstream 2026.3.6.2:

- **HTTP/SSE transport.** `MCUSB_TRANSPORT=http` (or `sse`), `MCUSB_HOST` (default `127.0.0.1`),
  `MCUSB_PORT` (default `8765`). Default is still stdio, as upstream. The server has **no login**:
  bind it to localhost or your Tailscale IP, never `0.0.0.0`.
- **GitHub Actions build** on Alpine v3.25 x86 that tests the code, runs an HTTP smoke test, and
  publishes an offline install bundle as a release.

Upstream source: the PyPI sdist `mcusb-2026.3.6.2`. Its repository is on
`git.supported.systems/warehack.ing/mcusb`, not GitHub.

## Install on the laptop (Alpine 3.25 x86, as root)

Download `mcusb-alpine3.25-x86.tar.gz` and `SHA256SUMS` from the latest release, then:

```sh
sha256sum -c SHA256SUMS
tar xzf mcusb-alpine3.25-x86.tar.gz
sh install.sh
```

Then edit `/etc/conf.d/mcusb`, run `rc-service mcusb start`, and check it with
`/opt/mcusb/bin/python smoke_http.py http://<host>:8765/mcp`.

The bundle must match the laptop's Alpine release (same Python, 3.14 on Alpine 3.25). PyPI has no
i686/musl wheel for cryptography, cffi, PyYAML and pydantic-core, so CI compiles them into the
bundle. A normal CI run takes about 15 minutes for that reason.

## Build a release

A push to `main` builds and tests only. A release is made when you push a `v*` tag, push a commit
whose message starts with `release:`, or run the workflow by hand (Actions tab, build-alpine-x86).
The bundle is also kept as a build artifact on every run.

## Upstream README (mcusb)

USB device bridge for [Model Context Protocol](https://modelcontextprotocol.io/). Enumerate, inspect,
and transfer data with USB devices through structured tools. Built with
[FastMCP](https://github.com/jlowin/fastmcp) and [PyUSB](https://github.com/pyusb/pyusb).

**23 tools:** enumerate, inspect (descriptors, endpoints), transfer (control, bulk, interrupt,
isochronous), manage (kernel drivers, interface claiming, configuration), monitor (hot-plug via pyudev).

**4 resources:** `usb://devices`, `usb://classes`, `usb://{device_id}/info`, `usb://events`.

All binary data uses hex strings. Device IDs use `bus:addr` format (e.g. `1:2`). Write operations
need confirmation through MCP elicitation; if the client cannot elicit, writes are refused unless
`MCUSB_ALLOW_UNGATED_WRITES` is set (do not set it on a network-facing server).

| Variable | Default | Purpose |
|----------|---------|---------|
| `MCUSB_DEFAULT_TIMEOUT` | `1000` | Transfer timeout (ms) |
| `MCUSB_MAX_TRANSFER_SIZE` | `1048576` | Max bytes per transfer |
| `MCUSB_ALLOW_UNGATED_WRITES` | _(unset)_ | Allow writes without elicitation |
| `MCUSB_HOTPLUG_BUFFER_SIZE` | `50` | Hot-plug event ring buffer size |
| `MCUSB_WATCH_TIMEOUT` | `30` | Default watch_hotplug timeout (s) |

USB access needs root or a udev rule (`generate_udev_rule` tool). Requires Python 3.10+ and libusb.

## License

MIT. See `LICENSE`.
