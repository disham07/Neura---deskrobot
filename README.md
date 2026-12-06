# NEURA v2.0 — what changed

Run: `python3 -m neura` then open http://127.0.0.1:8080 in **Chrome or Edge** (needed for voice input).

| # | Feature | How it works | Needs |
|---|---|---|---|
| 1 | Voice without repeats | One submit per utterance (final result only), request-ID cache, 6 s duplicate-utterance filter on the server, mic muted while Neura speaks, single speech path (browser voice by default) | Chrome/Edge |
| 2 | Wake / sleep saves energy | "go to sleep" / "wake up": AI calls gated, camera stream suspended, display dimmed (`/bright`, if BL_PIN wired), slower polling; a due reminder wakes her. Savings are a **model estimate** (`POWER_ACTIVE_W`, `POWER_SLEEP_W`) | — |
| 3 | Scene understanding → Telegram | Eye Board frame → Groq vision model → description + photo sent to Telegram; "what do you see?", button, `/scene` in Telegram, or patrol every N min | Eye Board, GROQ_API_KEY, Telegram token + chat id |
| 4 | Long-term memory | `neura_facts.json` (durable facts), `neura_memory.json` (2000 messages), keyword retrieval injected into the LLM prompt; "remember that …", "what do you remember about …", "forget …" | — |
| 5 | English / Hindi / Kannada | Script detection, localised replies and commands, language-specific speech recognition (en-IN, hi-IN, kn-IN). Kannada speech output needs a Kannada voice in the browser/OS, otherwise text only | Chrome/Edge |
| 6 | Smart scheduler | "remind me to … at 5 pm / in 10 minutes / tomorrow at 9", form UI, priorities, daily/weekly repeat, heads-up + due alerts (banner, voice, alert face, Telegram), snooze | — |

New endpoints: `/api/scene`, `/api/scene/watch`, `/api/scenes`, `/api/tasks` (+`/done` `/delete` `/snooze`), `/api/memory` (+`/add` `/forget` `/clear`), `/api/mouth`.
Telegram bot commands: `/photo /scene /status /tasks /sleep /wake /help` (only from the configured chat id).

Honest notes: scene understanding and Telegram need internet and your own keys; energy numbers are modelled, not measured; Kannada natural-language scheduling is not supported (use the form).

---

# NEURA — Complete Local Project Package

This package joins the Neura Home website to the supplied ESP32 Eye Board and Face Board firmware.

## Important reality check
- The website/backend is a **local network website**, not a public internet deployment. It controls devices on your home Wi-Fi. A public deployment requires a hosting account/domain and a secure VPN or relay architecture; exposing ESP32 boards or this unauthenticated local control server directly to the internet is unsafe.
- Hardware-dependent features require powered boards, correct wiring, correct Wi-Fi credentials and reachable IP addresses. No software package can guarantee zero errors on untested physical hardware.
- The browser voice button uses Web Speech API (Chrome/Edge support varies); laptop speech output uses macOS `say`. The frontend and backend include single-flight chat submission, request-id deduplication and single-process speech playback.
- Groq AI and Telegram are optional and require your own API credentials. A saved key does not guarantee Groq network access; HTTP 403 / Cloudflare blocks must be resolved by the provider/network.
- Eye Board firmware performs simple pixel-change motion detection, not person/face/emotion recognition.
- The Eye Board's firmware motion alerts operate independently. Dashboard Guard is a UI state indicator; it does not arm/disarm the firmware detector.

## Files
- `neura/server.py`: standard-library Python web server and JSON API.
- `neura/static/`: Neura Home frontend.
- `firmware/eye_board.ino`: ESP32-S3 + OV7670 camera/surveillance firmware, credentials replaced with placeholders.
- `firmware/face_board.ino`: ESP32 + TFT face firmware, credentials replaced with placeholders.
- `.env.example`: local configuration template.
- `run_neura.command`: macOS one-click launcher.
- `requirements.txt`: no third-party Python packages required for the local server.

## 1. Configure firmware
### Face Board
1. Open `firmware/face_board.ino` in Arduino IDE.
2. Replace `YOUR_WIFI_SSID` and `YOUR_WIFI_PASSWORD`.
3. Keep your already-working TFT_eSPI `User_Setup.h`, SPFD5408 driver, GPIO wiring and ESP32 core 2.0.17 unchanged.
4. Board: ESP32 Dev Module; upload speed 115200.
5. Upload, open Serial Monitor at 115200 and note `Face Board ready: http://...`.

### Eye Board
1. Open `firmware/eye_board.ino`.
2. Replace `YOUR_WIFI_SSID`, `YOUR_WIFI_PASSWORD`, `YOUR_FACE_BOARD_IP`, `YOUR_TELEGRAM_BOT_TOKEN`, and `YOUR_TELEGRAM_CHAT_ID`.
3. If you do not want firmware Telegram alerts, leave token/chat ID empty only if the sketch supports empty checks; otherwise disable its Telegram send calls before upload.
4. Keep the camera pin mapping and PSRAM configuration that already worked on your board.
5. Board: ESP32S3 Dev Module; PSRAM: OPI PSRAM; USB CDC On Boot: Disabled; upload speed 115200.
6. Upload and note `Eye Board ready: http://...`.

Both boards and the Mac must be connected to the same 2.4 GHz Wi-Fi/LAN. Use DHCP reservations on your router so the board IP addresses do not change.

## 2. Configure the Mac app
1. Copy `.env.example` to `.env`.
2. Fill in `FACE_IP` and `EYE_IP` using the Serial Monitor addresses.
3. Optional: add `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID`.
4. Keep `.env` private; never upload it to GitHub.

## 3. Run the website
### Simple way
Double-click `run_neura.command`. If macOS blocks it, right-click > Open.

### Terminal way
```bash
cd /path/to/Neura_Complete_Project
python3 -m neura
```
Open `http://127.0.0.1:8080` on the Mac.
For phone access on the same Wi-Fi, open `http://MAC_LAN_IP:8080`.

To find the Mac IP:
```bash
ipconfig getifaddr en0
```
If you use another network interface, check System Settings > Network.

## 4. Website features and API routes
- `/api/state` GET — device and robot state/feed.
- `/api/telegram` GET — Telegram message list.\n- `/api/weather` GET — current weather and today's forecast from Open-Meteo.
- `/api/snapshot.jpg` GET — capture Eye Board photo.
- `/api/stream.mjpg` GET — MJPEG camera proxy.
- `/api/mood` POST — set face mood.
- `/api/theme` POST — set dashboard theme.
- `/api/sleep`, `/api/wake` POST — sleep/wake face.
- `/api/guard` POST — dashboard guard indicator.
- `/api/photo` POST — capture photo and send to Telegram if configured.
- `/api/chat` POST — local commands and optional Groq chat; saves up to 500 recent message records in `neura/neura_memory.json` and passes recent context to Groq. This is not unlimited or perfect memory.
- `/api/say` POST — macOS speech output.
- `/api/telegram/send` POST — Telegram message.
- `/api/discover` POST — scan local /24 for the two board root pages.
- `/api/devices` POST — manually set board IPs.
- `/api/diagnostics` POST — check server, boards, Groq and Telegram configuration.
- `/api/demo` POST — face mood demo.

## 5. First-day verification sequence
1. Open `http://FACE_IP/` and `http://EYE_IP/capture` in the browser.
2. Open Neura Home at port 8080.
3. Use “Type addresses myself” if automatic discovery does not find the boards.
4. Run Check-up. Face Board and Eye Board should show online.
5. Change mood to happy, sad, alert, neutral. Verify the TFT changes.
6. Check camera preview and open snapshot.
7. Test “Take a photo” and Telegram only after configuring new credentials.
8. Test chat commands: “who made you?”, “tell me a joke”, “happy face”, “take a photo”, “go to sleep”, “wake up”.
9. Test voice input in Chrome/Edge and speech output on the Mac.
10. Test motion alerts by moving in front of the camera; firmware alerts may trigger regardless of the dashboard Guard toggle.

## Troubleshooting
- **Website opens but boards offline:** confirm same Wi-Fi, check Serial Monitor IP, enter IPs manually, and ensure no VPN/client isolation is blocking LAN.
- **Face mood does not change:** open `http://FACE_IP/face?mood=happy` directly. Confirm Face Board server started and IP is correct.
- **Camera image fails:** open `http://EYE_IP/capture` directly; verify camera init and PSRAM in Serial Monitor.
- **Phone cannot open website:** Mac and phone must be on same LAN; allow incoming connections for Python in macOS firewall.
- **Telegram fails:** regenerate any token that was previously shared, check chat ID and start the bot chat first.
- **Groq fails:** check key, model name and internet connection. Without a key, basic local commands still work.
- **Microphone not available:** grant microphone permission to the browser and use Chrome/Edge; voice recognition is browser-dependent.

## Security
This server is intended for a trusted private LAN only. It has no production authentication, TLS, rate limiting or CSRF protection. Do not port-forward port 8080, publish it to the internet, or use public Wi-Fi. For remote access, use a trusted VPN (e.g. Tailscale) and restrict who can reach the Mac. Rotate credentials previously exposed in source files.

## Deployment status
The package is prepared for local deployment on your Mac and LAN access from your phone. It has not been uploaded to a public hosting provider because no hosting account, domain or deployment authorization was supplied. A public static host alone cannot directly reach ESP32 devices behind your home router. For a safe remote deployment, keep this control backend private and use a VPN.
