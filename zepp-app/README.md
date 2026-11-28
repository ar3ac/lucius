# ⚡ Lucius Watch (Zepp OS 4.x Companion)

[![Ko-fi](https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/ar3ac)
![Zepp OS](https://img.shields.io/badge/Zepp%20OS-4.0%2B-00C896)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

Minimal, on-demand **Zepp OS 4.x** companion Mini Program for **Amazfit** smartwatches (**Square & Round** screens — tested live on **Amazfit Bip 6** over local LAN HTTP). Browse and execute your whitelisted **Lucius** shell commands right from your wrist — no cloud, no SSH, zero background battery drain.

---

## ✨ Features

- **Adaptive Square & Round UI**: Responsive dark AMOLED layout supporting both square (`390×450`, e.g. Amazfit Bip 6 / Active) and round (`480×480`, e.g. Amazfit Balance / T-Rex 3 / Active 2) Zepp OS 4.x smartwatches.
- **Zero Background Battery Drain**: 100% on-demand — no alarms, no background services running when closed.
- **Dynamic Command List + Instant Cache**: Fetches your enabled commands from `GET /api/commands` in your exact custom order and caches them locally (`@zos/storage`) for instant startup.
- **Accidental-Tap Protection**: Commands marked `"confirm": true` in Lucius automatically trigger a native watch confirmation modal (`createModal`) before execution.
- **Live Output & Haptic Feedback**: Dedicated execution screen displaying exit code, compact output tail, vibration feedback, and a **Run Again** button.
- **Trusted LAN HTTP Ready**: Works out of the box over local Wi-Fi HTTP (`http://<server-ip>:8000`) as well as HTTPS behind a reverse proxy.
- **In-App Zepp Settings & i18n**: Configure server URL and PIN / API Token inside the official Zepp mobile app with a **Test Connection** button. Ships with **English (`en-US`, default)** and **Italian (`it-IT`)** localizations.

---

## 🚀 Quick Sideload Setup

1. Make sure your Lucius server is up to date (`sudo /opt/lucius/update.sh`) so `/api/commands` and `/api/run/{command}` are active.
2. Enable **Developer Mode** in the official Zepp mobile app (*Profile → Settings → About → tap the Zepp logo 7 times*).
3. Build and preview from your computer:
   ```bash
   cd zepp-app
   npm install
   npm run login    # Sign in with your Zepp Developer account
   npm run preview  # Compiles and renders a QR code in the terminal
   ```
4. In the Zepp app, go to **Profile → [Your Watch] → Developer Mode → Scan** and scan the QR code.
5. Open **Lucius → Settings** inside the Zepp app, enter your LAN URL (e.g. `http://192.168.1.100:8000`) and your `LUCIUS_API_TOKEN` (or `LUCIUS_PIN`), and tap **Test Connection**. See [Creating a Dedicated API Token](../README.md#creating-a-dedicated-api-token) in the main README for step-by-step instructions on generating a dedicated token.
6. Open **Lucius** on your watch and tap any command!

> **Note on `appId`**: The `appId` in `zepp-app/app.json` works out of the box for personal sideloading via `zeus preview`. If you plan to publish a fork to the official Zepp App Store, replace it with your own `appId` from the Zepp Developer Console.

---

## 📁 Structure

```text
zepp-app/
├── app.json               # Zepp OS v3 multi-device manifest (Square + Round, API 4.0+)
├── app.js                 # ZML BaseApp entry
├── page/
│   ├── index.js           # Scrollable command list with cache & native confirmation modal
│   ├── result.js          # Execution view with exit code, output tail & vibration feedback
│   └── i18n/              # en-US & it-IT watch UI translations
├── app-side/
│   ├── index.js           # Zepp phone-side service bridging BLE <-> Lucius REST API
│   └── i18n/              # en-US & it-IT app-side metadata translations
├── setting/
│   ├── index.js           # Configuration & Test Connection UI inside the Zepp app
│   └── i18n/              # en-US & it-IT phone settings translations
├── utils/
│   ├── cache.js           # Local command cache (@zos/storage)
│   └── layout.js          # Responsive Square / Round coordinate helper (@zos/device)
└── assets/                # Adaptive watch icons (common.s & common.r)
```

---

Back to the main [Lucius README](../README.md).
