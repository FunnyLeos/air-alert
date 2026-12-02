# Air Alert Overlay for Steam Frame

**English** | [Українська](README.uk.md)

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

## Disclaimer

**This app is a convenience, not a safety system. Do not rely on it for your safety or for any critical purpose.**

- **Comfort only.** It is a personal hobby project made to be a nice extra in VR. It is not an official alert source and is not
  affiliated with or endorsed by the authorities or by the alert data provider. Always follow official alerts and sirens.
- **Best effort, no guarantees.** It works only for as long as the author's server is running, which means it needs electricity and an
  internet connection. It can stop at any time, without notice, with no promise of uptime, accuracy, speed or support.
- **Delays and gaps happen.** The data comes from a third-party service ([alerts.in.ua](https://alerts.in.ua)). That service itself
  warns that its API must not be used for critical infrastructure, that information can arrive late because of technical issues or the human factor,
  and that it may be temporarily unavailable. On top of that, my server, your internet, SteamVR and this app can fail, freeze or
  show a wrong or outdated state, including "all clear" when there is danger.
- **Use at your own risk.** You use the app and everything it shows entirely at your own discretion and risk. To the fullest extent permitted by law,
  neither the author of this app nor the data provider is responsible or liable to anyone for any direct, indirect, special or other
  damage or loss resulting from using, or being unable to use, the app or its data.
- **Third-party terms.** By using the app you also accept the rules of the data provider's API and take on any responsibility that may follow from them.
- The app is provided "as is", without warranties of any kind.

## Install (Steam Frame)

Download **AirAlert-Installer.desktop** from the [latest release](../../releases/latest), double-click it, wait for "Done",
then pick your city in the SteamVR dashboard's **Air Alert** tab.

Sometimes it opens as a txt file, in this case, open Properties->Permissions->Allow executing file as program. Press OK and double-click the file to start installation

## Install (Windows, SteamVR on PC)

Download **AirAlert-Setup.exe** from the [latest release](../../releases/latest) and run it. Windows SmartScreen may warn about an
unknown publisher: click More info > Run anyway. After installing, start SteamVR once; from then on SteamVR launches the app by itself,
with no windows on the desktop. Pick your city in the SteamVR dashboard's **Air Alert** tab.

## Repo layout

| Path | What |
|---|---|
| `alert_overlay.py`, `install.sh`, `AirAlert-Installer.desktop` | the headset app |
| `installer_win.py`, `.github/workflows/` | the Windows installer (built into an .exe automatically) |
| `server/`, `captain-definition` | the CapRover relay (holds the alerts.in.ua token) |

Maintainers: see **[GUIDE.md](GUIDE.md)** for the full step-by-step setup, publishing updates from the GitHub website, and troubleshooting.
