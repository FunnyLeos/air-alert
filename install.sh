#!/usr/bin/env bash
# Installs / updates Air Alert Overlay on the Steam Frame. No root, no questions asked.
# Usually started by the double-click installer (AirAlert-Installer.desktop), which passes the GitHub repo:
#   bash install.sh OWNER/NAME
set -euo pipefail
REPO="${1:-}"
[[ "$REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "Missing GitHub repo (OWNER/NAME)." >&2; exit 1; }

PYOPENVR_VERSION="2.12.1401"
OPENVR_TAG="v2.12.14"   # matches the pyopenvr version above
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/air-alert-overlay"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/air-alert-overlay"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
LIBS="$INSTALL_DIR/venv"    # private folder with the app's Python libraries (keeps the system untouched)

case "$(uname -m)" in
  aarch64) OPENVR_ARCH="linuxarm64" ;;
  x86_64)  OPENVR_ARCH="linux64" ;;
  *) echo "Unsupported CPU: $(uname -m)" >&2; exit 1 ;;
esac

RAW="https://raw.githubusercontent.com/$REPO"
TAG="$(curl -fsSIL -o /dev/null -w "%{url_effective}" "https://github.com/$REPO/releases/latest" 2>/dev/null | sed -E "s#.*/tag/##" || true)"
case "$TAG" in */*|"") TAG="main" ;; esac     # no release yet -> use main
echo "==> Downloading Air Alert ($TAG)"
mkdir -p "$INSTALL_DIR" "$CONFIG_DIR" "$UNIT_DIR"
curl -fsSL "$RAW/$TAG/alert_overlay.py" -o "$INSTALL_DIR/alert_overlay.py"
curl -fsSL "$RAW/$TAG/uninstall.sh"     -o "$INSTALL_DIR/uninstall.sh" || true
chmod 755 "$INSTALL_DIR/alert_overlay.py" "$INSTALL_DIR/uninstall.sh" 2>/dev/null || true
rm -f "$CONFIG_DIR/pending_update"

echo "==> Preparing the app (about a minute)"
[ -x "$LIBS/bin/python" ] || python3 -m venv "$LIBS"
"$LIBS/bin/pip" install --quiet --upgrade pip
"$LIBS/bin/pip" install --quiet "openvr==$PYOPENVR_VERSION" "pillow>=10.1" requests
PKG_DIR="$("$LIBS/bin/python" -c 'import importlib.util, os; print(os.path.dirname(importlib.util.find_spec("openvr").origin))')"
curl -fsSL -o "$PKG_DIR/libopenvr_api_64.so" \
  "https://raw.githubusercontent.com/ValveSoftware/openvr/$OPENVR_TAG/bin/$OPENVR_ARCH/libopenvr_api.so"

echo "==> Setting it to start with the headset"
# Small launcher that restarts the app if it exits (needed for in-app updates).
cat > "$INSTALL_DIR/run.sh" <<RUN
#!/usr/bin/env bash
while true; do "$LIBS/bin/python" "$INSTALL_DIR/alert_overlay.py"; sleep 5; done
RUN
chmod 755 "$INSTALL_DIR/run.sh"

# Started from a double-click there may be no user-session variables; point at the standard locations.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"

# Let the user service start at boot even without a login session (harmless if not permitted).
loginctl enable-linger "$USER" 2>/dev/null || true

# Clean up anything from an earlier install first.
pkill -f "$INSTALL_DIR/run.sh" 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/air-alert-overlay.desktop"

if systemctl --user daemon-reload 2>/dev/null; then
  HAVE_SD=1
else
  HAVE_SD=0
fi
if [ "$HAVE_SD" = 1 ]; then
  cat > "$UNIT_DIR/air-alert-overlay.service" <<UNIT
[Unit]
Description=Air Alert Overlay (SteamVR overlay)
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
ExecStart=$LIBS/bin/python $INSTALL_DIR/alert_overlay.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
  if systemctl --user daemon-reload 2>/dev/null \
     && systemctl --user enable air-alert-overlay.service 2>/dev/null \
     && systemctl --user restart air-alert-overlay.service 2>/dev/null; then
    echo "(autostart: system service)"
  else
    HAVE_SD=0
  fi
fi
if [ "$HAVE_SD" = 0 ]; then
  # No user service manager available: start with the desktop session instead.
  mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
  cat > "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/air-alert-overlay.desktop" <<AUTO
[Desktop Entry]
Type=Application
Name=Air Alert Overlay
Exec=$INSTALL_DIR/run.sh
X-KDE-autostart-after=panel
AUTO
  nohup setsid "$INSTALL_DIR/run.sh" >/dev/null 2>&1 &
  echo "(autostart: desktop login entry)"
fi

echo
echo "Done! Start SteamVR once: the app registers itself there, and from then on SteamVR launches it every time."
echo "Then open the SteamVR dashboard and pick the 'Air Alert' tab to choose your city."
