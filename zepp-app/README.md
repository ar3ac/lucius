# ⚡ Lucius Watch (Zepp OS 4.x — Amazfit Bip 6)

Minimal, on-demand **Zepp OS 4.x** companion Mini Program for **Amazfit Bip 6** (`390×450`, API Level 4.0–4.2) that lets you browse and execute your whitelisted **Lucius** shell commands right from your wrist over your trusted local LAN.

---

## Features

- **Zero Background Battery Drain**: 100% on-demand (no background services or alarms).
- **Dynamic Command List + Instant Cache**: Loads your enabled commands from `GET /api/commands` in your exact custom order and caches them locally (`@zos/storage`) for instant startup.
- **Accidental-Tap Protection**: Commands marked `"confirm": true` in Lucius open a native confirmation modal (`createModal`) before execution.
- **Live Output & Haptic Feedback**: Dedicated execution screen showing exit code, compact output tail, vibration feedback, and a **Run Again** button.
- **LAN HTTP Ready**: Built for trusted local networks (e.g. `http://192.168.1.84:8000`) with full HTTPS support as well.
- **In-App Zepp Settings + i18n**: Configure server URL and PIN / API Token inside the official Zepp mobile app with a **Test Connection** button, localized in **English (`en-US`)** and **Italian (`it-IT`)**.

---

## Quick Sideload Setup

1. Ensure your Lucius server is updated to include `/api/commands` and `/api/run/{command}` (`sudo /opt/lucius/update.sh`).
2. Enable **Developer Mode** in the official Zepp mobile app (*Profile → Settings → About → tap Zepp logo 7 times*).
3. Build and preview from your computer:
   ```bash
   cd zepp-app
   npm install
   npm run login    # Sign in with your Zepp Developer account
   npm run preview  # Generates a QR code in the terminal
   ```
4. In the Zepp app, go to **Profile → Amazfit Bip 6 → Developer Mode → Scan** and scan the QR code.
5. Open **Lucius → Settings** inside the Zepp app, enter your LAN URL (e.g. `http://192.168.1.84:8000`) and your `LUCIUS_PIN` (or `LUCIUS_API_TOKEN`), and tap **Test Connection**.
6. Launch **Lucius** on your Amazfit Bip 6 and tap any command!
