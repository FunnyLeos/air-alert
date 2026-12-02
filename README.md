**English** | [Українська](README.uk.md)
# Air Alert Overlay for Steam Frame

Runs **on the headset**, starts with it, and shows a small SteamVR overlay with Ukraine's two-level alert system
for your city:

**(WARNING, I VIBECODED THE HELL OUT OF THIS TOOL TO JUST USE IT MYSELF AND SHARE IT WITH MY FRIENDS. NOT INTENDED AS AN OFFICIAL SOURCE OF THREAT INFORMATION. STAY SAFE)**
| | |
|---|---|
| 🟢 green | all clear |
| 🟡 yellow | drone threat |
| 🔴 red | missiles / massive attack |
| ⚪ grey | no data (never shown as "calm") |

The card lists the active threats (drones, ballistic/cruise missiles, MiG-31K takeoff...) and how long the alert has
lasted; a short tone plays on yellow, red and all-clear. Pick your city in the SteamVR dashboard's **Air Alert** tab.
When a new release is published here, an **Install update** button appears in that tab.
Unofficial - always follow official alerts and sirens.

## Install (Steam Frame)

Download **AirAlert-Installer.desktop** from the [latest release](../../releases/latest), double-click it, wait for "Done",
then pick your city in the SteamVR dashboard's **Air Alert** tab.

Sometimes it opens as a txt file, in this case, open Properties->Permissions->Allow executing file as program. Press OK and double-click the file to start installation

## Repo layout

| Path | What |
|---|---|
| `alert_overlay.py`, `install.sh`, `AirAlert-Installer.desktop` | the headset app |
| `server/`, `captain-definition` | the CapRover relay (holds the alerts.in.ua token) |

Maintainers: see **[GUIDE.md](GUIDE.md)** for the full step-by-step setup, publishing updates from the GitHub website, and troubleshooting.
