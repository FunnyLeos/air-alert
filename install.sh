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
# A SteamOS update can swap the system Python and leave an older private folder broken ("No module named pip"):
# if it cannot import pip, rebuild it from scratch.
if [ -d "$LIBS" ] && ! "$LIBS/bin/python" -c "import pip" >/dev/null 2>&1; then rm -rf "$LIBS"; fi
if [ ! -x "$LIBS/bin/python" ]; then
  python3 -m venv "$LIBS" 2>/dev/null || { rm -rf "$LIBS"; python3 -m venv --without-pip "$LIBS"; }
fi
if ! "$LIBS/bin/python" -c "import pip" >/dev/null 2>&1; then   # this Python ships without pip: fetch it
  curl -fsSL https://bootstrap.pypa.io/get-pip.py -o "$INSTALL_DIR/get-pip.py"
  "$LIBS/bin/python" "$INSTALL_DIR/get-pip.py" --quiet
  rm -f "$INSTALL_DIR/get-pip.py"
fi
"$LIBS/bin/python" -m pip install --quiet --upgrade pip
"$LIBS/bin/python" -m pip install --quiet "openvr==$PYOPENVR_VERSION" "pillow>=10.1" requests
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

# Talk to the real user service manager (a Konsole/desktop shell points at a nested one that does not run our units).
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"

# Clean up anything from an earlier install first (old launcher loop and its app copy).
pkill -f "$INSTALL_DIR/run.sh" 2>/dev/null || true
pkill -f "$INSTALL_DIR/alert_overlay.py" 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/air-alert-overlay.desktop" "$INSTALL_DIR/run.sh"

# Same wiring as the other Frame add-ons (e.g. frameeyeosc): a user service tied to steamvr.service,
# so it starts and stops together with SteamVR, with or without desktop mode.
cat > "$UNIT_DIR/air-alert-overlay.service" <<UNIT
[Unit]
Description=Air Alert Overlay (SteamVR overlay)
After=steamvr.service
PartOf=steamvr.service
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
ExecStart=$LIBS/bin/python $INSTALL_DIR/alert_overlay.py
Restart=always
RestartSec=5

[Install]
WantedBy=steamvr.service
UNIT
systemctl --user daemon-reload
systemctl --user enable air-alert-overlay.service || true
# make sure the link exists even if enable could not create it
mkdir -p "$UNIT_DIR/steamvr.service.wants"
ln -sf "$UNIT_DIR/air-alert-overlay.service" "$UNIT_DIR/steamvr.service.wants/air-alert-overlay.service"
systemctl --user daemon-reload
# start it now if SteamVR is already running; otherwise it starts with SteamVR
if systemctl --user is-active --quiet steamvr.service; then
  systemctl --user restart air-alert-overlay.service || true
fi

echo
echo "Done! It now starts together with SteamVR. Open the SteamVR dashboard and pick the 'Air Alert' tab to choose your city."
