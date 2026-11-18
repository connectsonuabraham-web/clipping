# Putting Clip Farming on a server

Clip Farming runs as three containers on one Linux server: the app, PostgreSQL, and Caddy (which handles HTTPS).

## What you need

- A Linux server with Docker. Clipping is CPU work: plan on **8+ CPU cores, 16 GB RAM and 200+ GB of disk** if
  several people will use it. Transcription runs at roughly 10x real time per video on 4 cores.
- A domain name pointing at the server (an `A` record).
- An AI key (see "Choose your AI" in the README). Optional: a Google "Web application" OAuth client, and an SMTP
  service for emails.

## Steps

1. Copy this folder to the server (or `git clone` it there).
2. `cp .env.example .env` and fill it in: the AI lines, `CLIPKONTRAST_DOMAIN`, `POSTGRES_PASSWORD`, and
   `COMPOSE_PROFILES=own-https` if the server is Clip Farming's alone. Put key files, if you use files, in `./secrets/`.
3. `docker compose up -d --build`
   The first start downloads the speech model (about 480 MB) and creates the database tables.
4. Open `https://your-domain` and sign up. With Docker, accounts are on (`CLIPKONTRAST_ACCOUNTS=1`), so everyone signs in.
   Every new account is a normal user.
5. Make yourself an admin, on the server: `docker compose exec app python -m studio.admin grant you@example.com`
   The admin dashboard is then at `https://your-domain/admin`. It answers "not found" for everyone who is not an
   admin, and no page or web request can make someone an admin: only that command can.
6. Sign in as that admin, open **Settings, AI**, and add your AI key there (or put it in `.env`).

## Posting through Zernio
People connect YouTube and Instagram in **Settings, Connected apps**: they press Connect, sign in on Zernio's page,
and come back. Zernio holds the connections and does the posting, so no Google, Meta or TikTok developer app is needed.
1. Make an account at [zernio.com](https://zernio.com) and create an API key.
2. Put it in `.env` as `ZERNIO_API_KEY=...` (or keep it in a file and set `ZERNIO_API_KEY_FILE`). Restart Clip Farming.
3. Set `CLIPKONTRAST_PUBLIC_URL` to the address people open in their browser (the default, `http://127.0.0.1:8765`,
   is right on your own computer). Zernio sends people back to it after they connect.

Each Clip Farming user gets their own Zernio profile, so nobody sees or posts to anyone else's accounts. With sign-in
off there is one owner and one profile (set `ZERNIO_PROFILE_ID` to use an existing one). Zernio's free plan covers the
first two connected accounts; more need a paid plan, and a plan limit is shown as a plain message when connecting.
Instagram needs a Business or Creator account. Clips are uploaded to Zernio when you post them. Accounts connected
with older versions (direct Google, Instagram or TikTok apps) stop working and must be connected again through
Zernio; the old data is left on disk, unused.
## Google setup (sign-in only)
Only needed for Sign in with Google. In Google Cloud, create an OAuth client of type **Web application** with this
redirect URI: `https://your-domain/auth/google/callback`.
## Email

Set the `CLIPKONTRAST_SMTP_*` lines and `CLIPKONTRAST_MAIL_FROM` to send password-reset and confirmation emails through any
SMTP service. On a public site also set `CLIPKONTRAST_VERIFY_EMAIL=1`, so people confirm their address before clipping.
Without SMTP on an HTTPS site, no reset emails can be sent.

## Good to know

- **Data**: everything lives in two Docker volumes, `pgdata` (accounts, AI usage) and `data` (videos, clips).
  Back both up. `docker compose exec db pg_dump -U clipkontrast clipkontrast > backup.sql` dumps the database.
- **Capacity**: `CLIPKONTRAST_JOB_WORKERS` is how many videos are processed at once; `CLIPKONTRAST_MAX_LIVE` is how many live
  streams are recorded at once. Raise them only as far as the CPU allows.
- **One server only**: jobs and live recordings run inside the app process. Do not start a second copy of the app
  against the same data.
- **YouTube downloads from data centres** are sometimes refused by YouTube ("confirm you're not a bot"). If links
  fail on the server but work at home, the server's address is the cause. Clip Farming then pauses YouTube links for a
  few minutes and says so; uploads and Twitch or Kick links keep working.
- **Updates**: `git pull && docker compose up -d --build`. A restart pauses videos in progress (they pick up
  where they stopped) and live recordings (clips already found are finished from the saved stream).
- **Open sign-up**: anyone who can reach the site can make an account and use your AI key. On a public address,
  keep the limits in `.env` sensible, or put the site behind your own access control.

## A server that already runs other sites

Leave `COMPOSE_PROFILES=own-https` out of `.env`. Clip Farming then listens only on `127.0.0.1:8765` and the web
server that is already there forwards the domain to it: see `deploy/nginx-clipkontrast.conf`, or
`deploy/docker-compose.traefik.yml` for Traefik.

## Cloudflare CDN in front

With the record proxied (orange cloud):

- Set `CLIPKONTRAST_CLIENT_IP_HEADER=CF-Connecting-IP` in `.env`, so rate limits see each visitor, not Cloudflare. The
  header is only believed for connections that really come from Cloudflare's address ranges.
- Images, videos and scripts under `/brand/` and `/assets/` are cached by Cloudflare automatically. Signed-in
  pages, clips and the API send `private` or `no-store` and are never cached by Cloudflare.
- Use SSL/TLS mode Full (strict) with a Cloudflare origin certificate in `secrets/` and
  `CLIPKONTRAST_CADDYFILE=Caddyfile.origin`.
- Cloudflare's standard plans refuse requests over 100 MB. Clip Farming sends big uploads in pieces
  (`CLIPKONTRAST_UPLOAD_PART_MB`, 40 by default), so large files still work.

## Speech to text on a graphics card

Optional. A second machine with an NVIDIA card can do most of the transcription much faster:
`deploy/gpu/docker-compose.yml` runs it, and `CLIPKONTRAST_ASR_URL` plus `CLIPKONTRAST_ASR_TOKEN` on the main server point
at it. Keep its port closed to the internet. If it is unreachable, the main server carries on with its own
processor.
