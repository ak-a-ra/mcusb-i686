#!/bin/sh
# Install the mcusb bundle on the Alpine x86 (i686) laptop. Run as root:
#   tar xzf mcusb-alpine3.25-x86.tar.gz && sh install.sh
# Installs from the bundled wheelhouse (no PyPI needed for Python packages).
# It does NOT start or enable the service.
set -eu

[ "$(id -u)" = 0 ] || { echo "error: run as root" >&2; exit 1; }

HERE=$(cd "$(dirname "$0")" && pwd)

arch=$(apk --print-arch)
[ "$arch" = x86 ] || { echo "error: this bundle is for Alpine x86, this system is '$arch'" >&2; exit 1; }

want=$(cat "$HERE/ALPINE_VERSION")
have=$(cut -d. -f1,2 /etc/alpine-release)
if [ "$want" != "$have" ] && [ "${FORCE:-0}" != 1 ]; then
	echo "error: bundle was built on Alpine $want, this is Alpine $have." >&2
	echo "Python version must match. Use the same Alpine release, or FORCE=1 to try anyway." >&2
	exit 1
fi

# shellcheck disable=SC2046
apk add --no-cache $(grep -v '^#' "$HERE/apk-runtime.txt")

python3 -m venv --system-site-packages --without-pip /opt/mcusb
/opt/mcusb/bin/python -m pip install --no-index --find-links "$HERE/wheelhouse" --upgrade mcusb

install -m 755 "$HERE/mcusb.initd" /etc/init.d/mcusb
[ -e /etc/conf.d/mcusb ] || install -m 644 "$HERE/mcusb.confd" /etc/conf.d/mcusb

echo
echo "Installed. Next steps:"
echo "  1. Edit /etc/conf.d/mcusb (set MCUSB_HOST to your Tailscale IP to reach it from your phone)"
echo "  2. rc-service mcusb start        (and: rc-update add mcusb default)"
echo "  3. /opt/mcusb/bin/python $HERE/smoke_http.py http://<host>:8765/mcp"
