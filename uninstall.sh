#!/usr/bin/env bash
# Removes Air Alert Overlay (service, program files and settings).
set -u
systemctl --user disable --now air-alert-overlay.service 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/air-alert-overlay.service"
systemctl --user daemon-reload 2>/dev/null || true
pkill -f air-alert-overlay/run.sh 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/air-alert-overlay.desktop"
rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/air-alert-overlay"
rm -rf "${XDG_DATA_HOME:-$HOME/.local/share}/air-alert-overlay"
echo "Air Alert Overlay removed."
