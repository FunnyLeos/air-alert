# Step-by-step setup guide

```
alerts.in.ua --(your token, every 20 s)--> CapRover relay --> every headset (no keys, no tokens for friends)
GitHub repo + Releases ----------------------------------> "Install update" button on every headset
```

- **Relay** (`server/`): holds *your* alerts.in.ua token, so friends need nothing.
- **Headset app** (repo root): runs on the Frame, starts with it, shows green / yellow / red.
- **Updates**: you edit the code on github.com and publish a **Release** there. Every headset notices the new release and shows an
  orange **Install update** button in its dashboard tab. Everything on your side happens in the browser.

Replace `FunnyLeos` with your GitHub name and `air-alert.yourdomain.com` with your relay's address everywhere below.

---

## Part 1 - What you need

- A **GitHub** account (turn on 2FA - see the security note in Part 5)
- A **CapRover** server (for the relay), plus **Node.js** on your PC to run the CapRover CLI once
- A **Steam Frame**

## Part 2 - One-time setup

### 1. Get the alerts.in.ua token
Request it at https://alerts.in.ua/api-request and wait for approval (continue with steps 2-4 meanwhile).
Before sharing with many people, check their API terms or ask them whether a relay like this is OK (I could not confirm it).

### 2. Create the GitHub repo and upload the project
1. github.com > **New repository** > name `air-alert` > **Public** (headsets download updates without logging in) > Create.
2. Unzip the project. In the new empty repo click **uploading an existing file** (or Add file > Upload files).
3. Drag **everything inside** the `air-alert` folder (`alert_overlay.py`, `install.sh`, `server/`, ... - not the folder itself) into the page.
   (Hidden files like `.gitignore` are optional.) Click **Commit changes**.

Check that `alert_overlay.py` and `install.sh` are at the top level of the repo, not inside a subfolder.

### 3. Put your two addresses into the files (on the website, once)
Nothing secret - just addresses. On github.com open each file > pencil icon > edit > **Commit changes**:
- `alert_overlay.py` (near the top): `RELAY_URL = "https://air-alert.yourdomain.com"` and `UPDATE_REPO = "FunnyLeos/air-alert"`
- `AirAlert-Installer.desktop`: replace both `FunnyLeos/air-alert` with your real repo name.

### 4. Publish the first release
Repo page > **Releases** (right side) > **Create a new release** >
- **Choose a tag**: type `v1.0.0`, then "Create new tag: v1.0.0 on publish"
- Title: `v1.0.0`
- leave "Set as the latest release" on, "pre-release" off > **Publish release**.

(The headsets look at the *latest release*; with none published the Update button just says "no release published yet".)

### 5. Deploy the relay on CapRover
1. CapRover dashboard > **Apps** > create an app named `air-alert`.
2. App > **HTTP Settings**: enable **HTTPS** (and Force HTTPS). Container HTTP port stays **80**.
3. App > **App Configs** > Environmental Variables: add `ALERTS_TOKEN` = your token (**required**). Save & Update.
   Optional: `POLL_SECONDS` (default 20, min 10), `MAX_AGE_SECONDS` (100), `RATE_PER_MIN` (120 requests/min per IP).
4. In a terminal in the unzipped project folder:
```
npm install -g caprover       # once
caprover login                # once
tar -cf deploy.tar captain-definition .dockerignore server
caprover deploy -t deploy.tar # pick the air-alert app
```
(`tar` is built into Windows 10/11 and macOS/Linux. If the folder is a git clone you can simply run `caprover deploy`.)
The relay almost never changes, so this is rarely needed again.

### 6. Check the relay
```
curl https://air-alert.yourdomain.com/healthz
curl https://air-alert.yourdomain.com/v1/alerts
```
`healthz` should say `"ok":true`; the second prints alerts JSON with an `age_s` of a few seconds.

## Part 3 - Install on your Steam Frame (same as your friends)

1. Switch the Frame to **desktop mode** (or use its file manager/browser) and open
   `https://github.com/FunnyLeos/air-alert/releases/latest`.
2. Download **AirAlert-Installer.desktop** (attach it to each release: Edit release > drag the file in. Do this once, for v1.0.0).
3. Double-click it. If the system asks whether to trust/launch it, choose **Launch/Yes**
   (if it just opens as text: right-click > Properties > Permissions > "Is executable", then double-click again).
4. A window shows progress for about a minute and says **Done**. Close it.
5. Put on the headset, open the SteamVR dashboard > **Air Alert** tab > choose your city with - / + > **Test alert**.

That is all a user ever does: no commands, no keys, no relay address. After that the app starts with the headset by itself,
and updates come through the orange **Install update** button in the same tab.

"What does it install?" The app plus a private folder with the Python libraries it needs (the installer downloads them),
and a background service that launches it with the headset. You don't have to know about either.

## Part 4 - Friends

Send them the link `https://github.com/FunnyLeos/air-alert/releases/latest` and say: "download the installer, double-click it, then pick your city in the SteamVR dashboard".

## Part 5 - Shipping an update (all on github.com)

1. Open `alert_overlay.py` in the repo > pencil icon. Make your change **and set the new version**, e.g. `__version__ = "1.0.1"`
   (search the page with Ctrl+F). **Commit changes** to `main`.
   Replacing the whole file instead? Add file > Upload files > drop the new `alert_overlay.py` > Commit.
2. **Releases > Draft a new release** > Choose a tag: type `v1.0.1` > Create new tag on publish > Publish release.
   The tag must match `__version__` in the file (without the `v`), and you must commit *before* publishing the release.
3. On headsets: within about an hour (or right after the app starts) the dashboard tab shows an orange
   **Install update v1.0.1** button. Press it: the app downloads the release, restarts in a few seconds, and you're on 1.0.1.
   Pressing **Check for updates** checks immediately and installs right away if there's something newer.

Good to know:
- Drafts and pre-releases are ignored; only a published "latest" release counts. Version numbers only go up, so to fix a bad release publish a higher one.
- A headset refuses a release whose file doesn't parse or whose `__version__` doesn't match the tag, and a new version that keeps crashing at start is rolled back automatically.
- The button only replaces `alert_overlay.py`. If you ever change `install.sh` or add a Python package, ask friends to double-click the installer again.
- Relay changes (`server/`) are separate: redeploy with the CapRover steps above.

**Security - please read:** headsets run whatever code your latest release contains, so your GitHub account *is* the key to every friend's
headset. Turn on 2FA, don't give write access to anyone you don't trust, and don't approve unknown pull requests.

## Part 6 - Troubleshooting

| Symptom | Fix |
|---|---|
| Grey **NO DATA: server has no fresh data** | the relay can't reach alerts.in.ua: check `ALERTS_TOKEN` in CapRover; `/healthz` shows the error |
| Grey **NO DATA** with a connection error | wrong `RELAY_URL` in `alert_overlay.py`, or the Frame is offline |
| No overlay at all | SteamVR must be running. Logs: `journalctl --user -u air-alert-overlay -n 50` |
| Update: "no GitHub repo" | `UPDATE_REPO` in `alert_overlay.py` is empty: fill it in (Part 2, step 3) and publish a new release |
| Update: "no release published yet" | publish a release (Part 2, step 4) |
| Update: "version in file != tag" | fix `__version__` in the file or publish a new tag that matches |
| Update: "Update failed: ..." | network problem or GitHub briefly unavailable; try again in a minute |

Remove the app: `~/.local/share/air-alert-overlay/uninstall.sh`

Unofficial tool - always follow official alerts and sirens.
