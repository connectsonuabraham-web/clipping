# Clip Farming

> **Note:** This product is now called Clip Farming (it was ClipKontrast). Internal names such as the `CLIPKONTRAST_*` environment variables, the `clipkontrast` folder, database and cookie names, and the `Start-ClipKontrast-*` script file names are unchanged, so existing installs keep working.

Built and maintained by **connectsonuabraham-web**.

Turn long videos and live streams into captioned vertical clips (Reels / Shorts / TikTok), on your own computer. Free, no sign-in required.

---

## How to run on your PC (3 steps)

1. **Download.** Click the green **Code** button above, then **Download ZIP**.
2. **Unzip** into a short folder path.
   - **Windows:** Right-click the ZIP, choose **Extract All**, and place the folder at `C:\ClipKontrast`.
     Do not put it deep inside Desktop or Downloads — Windows can't load the speech model from a very long path.
   - **Mac:** Double-click the ZIP and place the folder in your home folder.
3. **Start.**
   - **Windows:** Double-click `Start-ClipKontrast-Windows.bat`.
     If you see "Windows protected your PC", click **More info**, then **Run anyway**.
   - **Mac:** Right-click `Start-ClipKontrast-Mac.command`, click **Open**, then **Open** again (first time only).
   - **Linux:** Run `bash start-linux.sh` in a terminal.

The first launch takes 5–10 minutes: the script installs Python, ffmpeg, and other dependencies, and downloads the speech model (~480 MB). After that, the browser opens automatically. Next time, just double-click the same file and the app opens in seconds.

Keep the black terminal window open while you use the app. Closing it stops the app.

---

## Add an AI key (free, 2 minutes)

Clips are made without a key too, but only by audio loudness. For better clips:

1. Go to [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) and click **Create API key** (Google's free key).
2. In Clip Farming, open **Settings → AI**, choose **Gemini**, paste your key, and click **Save and test**.

Then paste a YouTube, Twitch, or Kick link and click **Make clips**.

---

## Troubleshooting

| Problem | What to do |
|---|---|
| `"winget is not available"` | Install **App Installer** from the Microsoft Store, then run again |
| `"DLL load failed ... too long"` | Move the folder to `C:\ClipKontrast` and run again |
| Error after Python installs | Close the window and double-click the `.bat` file again |
| Browser didn't open | Open it yourself: [http://127.0.0.1:8765](http://127.0.0.1:8765) |
| Mac: `"cannot be opened"` | Right-click, then **Open** (do not double-click) |

**Requirements:** Windows 10/11, macOS, or Linux — 8 GB RAM — ~3 GB free space. All video processing happens on your computer; your videos are never uploaded anywhere.

---

## For developers

Turn long videos and live streams into captioned vertical clips, ready to post. Free and open source: run it on your own computer or server, with your own AI key.

Paste a YouTube, Twitch, or Kick link (or upload a file) and Clip Farming finds the moments worth clipping, cuts them to 9:16, adds word-by-word captions and a hook, and can post them to your connected accounts. It can also record a creator's live stream and clip the highlights while the stream is still running.

### What it does

- **Clips from any video.** Transcribes the audio, asks an AI which moments would hold a stranger's attention, and renders each one with captions in one of three styles.
- **Live clipping.** Records a stream into a rolling buffer and clips as it happens, using loudness, chat activity, and the transcript.
- **Workspaces per creator.** Channels, clip settings, posting rules, and an activity log for each creator you clip.
- **Posting.** Connect YouTube and Instagram in one click through Zernio, then queue or auto-post finished clips with spacing and daily caps (get a key at [zernio.com](https://zernio.com) and put it in `.env` as `ZERNIO_API_KEY` — see `DEPLOY.md`).
- **No sign-in on your own computer.** It opens straight into the dashboard. On a shared server, switch accounts on (`CLIPKONTRAST_ACCOUNTS=1`) for email or Google sign-in and an admin dashboard.
- **Your own AI.** Gemini, OpenAI, Grok, Groq, OpenRouter, Claude, a local model through Ollama, or anything that speaks the OpenAI chat format. No key at all also works: clips are then picked by loudness.

---

## Quick start

You need **Python 3.10 or newer** and **ffmpeg**.

- **Windows:** `winget install Gyan.FFmpeg`
- **Mac:** `brew install ffmpeg`
- **Linux:** `sudo apt install ffmpeg`

Clip Farming detects ffmpeg automatically and tells you in the dashboard if it is missing.

Put Clip Farming in a short folder that stays put: `C:\clipkontrast` on Windows, `~/clipkontrast` on Mac or Linux. Not inside a temporary folder or an AI assistant's workspace.

**Windows:**
```
git clone https://github.com/connectsonuabraham-web/clipping C:\clipkontrast
cd C:\clipkontrast
```

**Mac / Linux:**
```
git clone https://github.com/connectsonuabraham-web/clipping ~/clipkontrast
cd ~/clipkontrast
```

```
pip install -r requirements.txt
```

Start the server:
```
python -m studio.server
```

The first start downloads the speech model (~480 MB, once). Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Go to **Settings → AI**, choose your AI service, paste your key, and press **Save and test**.

---

## Choose your AI

Clip Farming needs a chat model that can return JSON. The easy way is in the dashboard: **Settings → AI**. Pick the service, paste your key, press **Find models** to choose from the service's own list, then **Save and test**. The key is kept in the data folder on your machine and is never shown again.

If you prefer a file (or run a server), the same settings go in `.env`:

```
CLIPKONTRAST_AI_PROVIDER=gemini
CLIPKONTRAST_AI_MODELS=gemini-2.5-flash
CLIPKONTRAST_AI_KEY=your-key-here
```

| `CLIPKONTRAST_AI_PROVIDER` | Service | Where to get a key |
|---|---|---|
| `gemini` | Google Gemini | https://aistudio.google.com/apikey |
| `openai` | OpenAI | https://platform.openai.com/api-keys |
| `xai` | Grok (xAI) | https://console.x.ai |
| `groq` | Groq | https://console.groq.com/keys |
| `openrouter` | OpenRouter (many models, one key) | https://openrouter.ai/keys |
| `anthropic` | Claude | https://console.anthropic.com |
| `ollama` | A model on your own machine, no key | https://ollama.com |
| `custom` | Any OpenAI-compatible address — also set `CLIPKONTRAST_AI_BASE_URL` | — |

`CLIPKONTRAST_AI_MODELS` is the model ID exactly as the service names it. Several IDs separated by commas are tried in order, giving you a fallback. A fast, inexpensive model is the right choice — a one-hour video uses about four requests.

Speech to text runs on your own machine; audio never leaves it.

---

## Settings

Everything is configured through environment variables, normally in a `.env` file next to this README. `.env.example` lists every setting with a short explanation. The most important ones:

| Setting | What it is for |
|---|---|
| `CLIPKONTRAST_AI_PROVIDER`, `CLIPKONTRAST_AI_MODELS`, `CLIPKONTRAST_AI_KEY` | The AI that picks clips and writes titles (or set it in the dashboard) |
| `CLIPKONTRAST_ACCOUNTS` | `1` makes everyone sign in — use it on any server others can reach |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional: Sign in with Google and connect YouTube |
| `CLIPKONTRAST_SMTP_*`, `CLIPKONTRAST_MAIL_FROM` | Optional: confirmation and password emails |
| `CLIPKONTRAST_DATA` | Where videos, clips, and the database are kept (default: `./data`) |

`.env`, the `secrets/` folder, and all user data are ignored by git. Keep keys there, never in the code.

---

## Admins

This only matters with accounts switched on (`CLIPKONTRAST_ACCOUNTS=1`). An account is an admin only when the database says so — no email address is special in the code and no web request can change a role. Run this on the machine that runs Clip Farming:

```
python -m studio.admin grant you@example.com
```

`revoke` and `list` work the same way. The admin dashboard is at `/admin` and returns "not found" to everyone else.

---

## How it is built

| Part | What it is |
|---|---|
| `studio/` | The server: FastAPI, the clip pipeline, live recording, accounts |
| `studio/ai.py` | The only file that talks to an AI service — add a provider here |
| `web/` | The pages: landing, sign-in, the app, the admin dashboard (plain HTML, CSS and JS — no build step) |
| `tests/` | Tests that run against a throwaway copy of the app |
| `deploy/`, `Dockerfile`, `docker-compose.yml` | One-server deployment with PostgreSQL and automatic HTTPS |

Video work is done with **ffmpeg** and **yt-dlp**. Speech is transcribed with **sherpa-onnx** and the Parakeet model. Data is kept per user: accounts in the database (SQLite on your own computer, PostgreSQL on a server), videos and clips in each user's own folder. `AGENTS.md` is a short map of the code for contributors and AI coding assistants.

---

## Where your videos and clips are kept

Everything Clip Farming keeps is in one folder: videos, clips, recordings, creators, settings, and the speech model. By default it is the `data` folder inside Clip Farming. **Settings → Storage** shows the folder, how much room its drive has, opens it in one click, and lets you move it to another drive. If the drive is nearly full, Clip Farming stops taking new videos until there is room. (`CLIPKONTRAST_DATA` in `.env` takes priority.)

---

## Updating

Clip Farming checks GitHub once a minute while it runs. When a newer version is out, the dashboard shows a notice within a minute or two (no restart needed). To update:

```
git pull && pip install -r requirements.txt
```

Then restart the server. With Docker:

```
git pull && docker compose up -d --build
```

Your `.env`, keys, and clips are not touched. Set `CLIPKONTRAST_UPDATE_CHECK=0` to turn the check off.

---

## Deploy

`DEPLOY.md` walks through a single server with Docker: the app, PostgreSQL, and Caddy for HTTPS.

```
docker compose up -d --build
```

---

## How it behaves under load

- The page polls the server with small requests every few seconds; unchanged answers come straight from memory.
- Each person's videos wait in their own queue and the queues take turns, so one person cannot hold everyone up.
- The server measures its own CPU, memory, and disk every second. Extra videos start only while there is room, wait briefly when nearly full, and continue the moment it frees up.
- No limits on upload size, video length, recordings, creators, or storage unless you set them in `.env`. Five videos can be sent at once. Request sizes are always capped.

---

## Tests

```
python tests/run.py
```

Starts a copy of the app on a spare port with an empty temporary data folder, runs the permission, abuse, and queue tests against it, then removes it. No keys needed; never touches real data.

---

## Security

- With sign-in off, Clip Farming listens on `127.0.0.1` only, refuses changes sent by other websites, and only answers to its own address. Do not expose it to the internet that way — turn accounts on.
- Passwords are stored only as salted scrypt hashes. Sessions are random tokens stored hashed; cookies are HTTP-only.
- Every route identifies who is asking from the session, never from the request, so users only reach their own data.
- Only known video sites are fetched, and text from videos is treated as data when shown to the AI.

Found a problem? Please report it privately through the repository's security advisories instead of opening a public issue.

---

## Using it responsibly

Clip videos you made, or have permission to use. You are responsible for the rights to what you download, clip, and post, and for following the terms of the sites you fetch from and post to.

---

## Licence

MIT. Caption fonts in `studio/fonts/` (Anton, Archivo Black, Poppins) are under the SIL Open Font License; the licence texts are in the same folder.
