"""Air Alert Overlay - Windows setup program (built into AirAlert-Setup.exe by GitHub Actions).
Downloads the newest release, prepares a private Python, starts the app. No admin rights needed."""
import ctypes, json, os, re, subprocess, sys, threading, time, urllib.request, zipfile, shutil, tempfile

REPO = "FunnyLeos/air-alert"          # maintainer: your GitHub repo
NO_WINDOW = 0x08000000
DETACHED = 0x00000008

APP = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "AirAlertOverlay")
VENV = os.path.join(APP, "venv")

def get(url, dest=None, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "AirAlert-Setup"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        final = r.geturl()
        data = r.read()
    if dest:
        with open(dest, "wb") as f:
            f.write(data)
    return final, data

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "command failed").strip()[-300:])

def install(say):
    os.makedirs(APP, exist_ok=True)
    say("Looking for the newest version...")
    tag = "main"
    try:
        final, _ = get("https://github.com/%s/releases/latest" % REPO)
        m = re.search(r"/tag/([^/?#]+)$", final)
        if m: tag = m.group(1)
    except Exception:
        pass

    say("Stopping the old copy (if any)...")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*alert_overlay.py*' } "
                    "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"],
                   capture_output=True, creationflags=NO_WINDOW)
    time.sleep(1)

    say("Downloading Air Alert %s..." % tag)
    raw = "https://raw.githubusercontent.com/%s/%s" % (REPO, tag)
    get(raw + "/alert_overlay.py", os.path.join(APP, "alert_overlay.py"))
    try: get(raw + "/uninstall.ps1", os.path.join(APP, "uninstall.ps1"))
    except Exception: pass
    try: os.remove(os.path.join(os.environ.get("APPDATA", ""), "AirAlertOverlay", "pending_update"))
    except OSError: pass

    uv = os.path.join(APP, "uv.exe")
    if not os.path.exists(uv):
        say("Downloading the Python helper...")
        tmp = tempfile.mkdtemp()
        z = os.path.join(tmp, "uv.zip")
        get("https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip", z, 180)
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.lower().endswith("uv.exe"):
                    with zf.open(n) as src, open(uv, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    break
        shutil.rmtree(tmp, ignore_errors=True)

    py = os.path.join(VENV, "Scripts", "python.exe")
    if not os.path.exists(py):
        say("Preparing Python (about a minute)...")
        run([uv, "venv", VENV, "--python", "3.12"])
    say("Installing the app's libraries...")
    run([uv, "pip", "install", "--python", py, "openvr==2.12.1401", "pillow>=10.1", "requests"])

    say("Starting Air Alert...")
    subprocess.Popen([os.path.join(VENV, "Scripts", "pythonw.exe"), os.path.join(APP, "alert_overlay.py")],
                     creationflags=NO_WINDOW | DETACHED, close_fds=True)

def main():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("Air Alert Setup - bunnyleos")
    try:
        root.iconbitmap(os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "icon.ico"))
    except Exception:
        pass
    root.geometry("440x190")
    root.resizable(False, False)
    msg = tk.StringVar(value="Starting...")
    tk.Label(root, text="Air Alert Overlay", font=("Segoe UI", 14, "bold")).pack(pady=(14, 0))
    tk.Label(root, text="by bunnyleos", font=("Segoe UI", 9), fg="#777777").pack()
    tk.Label(root, textvariable=msg, wraplength=400, justify="center", font=("Segoe UI", 10)).pack(pady=4, expand=True)
    bar = ttk.Progressbar(root, mode="indeterminate", length=380)
    bar.pack(pady=(0, 6)); bar.start(12)
    btn = ttk.Button(root, text="Close", command=root.destroy)

    def worker():
        try:
            install(lambda t: msg.set(t))
            msg.set("Done! Start SteamVR. The first time, the app registers itself there;\n"
                    "after that SteamVR starts it every time. Pick your city in the\nSteamVR dashboard's \"Air Alert\" tab.")
        except Exception as e:
            msg.set("Setup failed:\n%s" % str(e)[:300])
        bar.stop(); bar.pack_forget(); btn.pack(pady=(0, 10))
    threading.Thread(target=worker, daemon=True).start()
    root.mainloop()

if __name__ == "__main__":
    main()
