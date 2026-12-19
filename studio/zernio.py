"""Zernio (zernio.com): the service that holds each person's YouTube and Instagram connections and does the posting.

Clip Farming never sees a platform password or token. Whoever runs the server puts one Zernio key in .env
(ZERNIO_API_KEY). Each Clip Farming user gets their own "profile" at Zernio, and only the accounts in that profile
are shown to, posted to or removed by that user. With sign-in switched off (one owner) there is just one profile.

Everything here is plain web calls with the httpx library. The key is only sent to Zernio and is never written
to a log, an error message or a file."""
import re
import time
from pathlib import Path

import httpx

from . import accounts, config, ctx

BASE = "https://zernio.com/api/v1"
PLATFORMS = tuple(accounts.PLATFORM_NAMES)

# What Zernio sends back when connecting fails, in words a person can act on.
CONNECT_ERRORS = {
    "oauth_denied": "you cancelled on the sign-in page.",
    "missing_google_permissions": "not every box was ticked. Connect again and allow everything it asks for.",
    "no_youtube_channel": "that Google account has no YouTube channel. Create one on YouTube, then connect again.",
    "personal_account_not_supported": "Instagram needs a Business or Creator account. Switch it in the Instagram app (Settings, Account type), then connect again.",
    "account_limit_exceeded": "your Zernio plan has no room for another account. Upgrade at zernio.com or disconnect one.",
    "profile_limit_exceeded": "your Zernio plan has no room for another profile. Upgrade at zernio.com.",
    "payment_required": "your Zernio plan needs a payment. Check your account at zernio.com.",
    "invalid_state": "this sign-in has expired. Press Connect again.",
}


class ZernioError(RuntimeError):
    """Something went wrong talking to Zernio. str() is a message fit to show on the page."""

    def __init__(self, message, status=0, code="", details=None):
        super().__init__(message)
        self.status, self.code, self.details = status, code, details or {}


def key() -> str:
    return config.zernio_key()


def ready() -> bool:
    return bool(key())


def _call(method, path, *, params=None, json=None, headers=None, timeout=30) -> dict:
    """One call to Zernio. Anything but success becomes a ZernioError with a plain-language message."""
    k = key()
    if not k:
        raise ZernioError("Posting isn't set up on this server yet. The owner needs to add ZERNIO_API_KEY to the .env file.")
    h = {"Authorization": f"Bearer {k}", **(headers or {})}
    try:
        r = httpx.request(method, BASE + path, params=params, json=json, headers=h, timeout=timeout)
    except httpx.HTTPError:
        raise ZernioError("Could not reach Zernio. Check the internet connection and try again.") from None
    try:
        body = r.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if r.status_code >= 400:
        err = body.get("error")
        err = err.get("message") if isinstance(err, dict) else err
        code = str(body.get("code") or (body.get("details") or {}).get("code") or "")
        if r.status_code == 401:
            msg = "Zernio refused the key. Check ZERNIO_API_KEY in the .env file."
        elif r.status_code == 429:
            msg = "Zernio is busy. Try again in a minute."
        elif r.status_code == 413:
            msg = "The clip is too large for Zernio."
        elif r.status_code == 403:
            msg = f"Zernio said no: {str(err or 'your plan does not allow this')[:200]}"
        else:
            msg = f"Zernio could not do that ({r.status_code}): {str(err or 'no reason given')[:200]}"
        raise ZernioError(msg, r.status_code, code, body.get("details") if isinstance(body.get("details"), dict) else {})
    return body


# ------------------------------------------------------------------ profiles
def profile_id() -> str:
    """This person's Zernio profile id. Found in the saved copy, else at Zernio, else created."""
    if config.zernio_profile_override():
        return config.zernio_profile_override()
    uid = ctx.uid()
    saved = accounts._read("zernio.json", {})
    if saved.get("profile_id") and saved.get("user") == uid:
        return saved["profile_id"]
    found = _call("GET", "/profiles", params={"externalId": uid}).get("profiles") or []
    pid = next((p["_id"] for p in found if p.get("externalId") == uid), "")
    if not pid:
        try:
            made = _call("POST", "/profiles", json={"name": "Clip Farming " + uid[:8], "externalId": uid})
            pid = (made.get("profile") or made).get("_id", "")
        except ZernioError as e:
            if e.status != 409 or not e.details.get("existingProfileId"):
                raise
            pid = e.details["existingProfileId"]
    if not pid:
        raise ZernioError("Zernio did not return a profile. Try again in a moment.")
    accounts._write("zernio.json", {"profile_id": pid, "user": uid})
    return pid


# ------------------------------------------------------------------ connecting
def connect_url(platform: str) -> str:
    """Where the Connect button sends the browser: Zernio's own page for signing in to the platform."""
    if platform not in PLATFORMS:
        raise ValueError("Unknown platform.")
    pid = profile_id()
    state = accounts._new_state(platform)
    back = f"{config.PUBLIC_URL}/oauth/{platform}/callback?s={state}"
    got = _call("GET", f"/connect/{platform}", params={"profileId": pid, "redirect_url": back})
    url = str(got.get("authUrl") or "")
    if not url.startswith("https://"):
        raise ZernioError("Zernio did not give a sign-in address. Try again in a moment.")
    return url


def connect_finish(platform: str, state: str, params: dict) -> dict:
    """The person is back from Zernio. Check the one-time value, then read the account list from Zernio itself
    (the account id in the address is not trusted)."""
    accounts._take_state(state, platform)
    name = accounts.PLATFORM_NAMES[platform]
    err = str(params.get("error") or "")
    if err and err != "code_already_redeemed":
        why = CONNECT_ERRORS.get(err) or str(params.get("error_message") or "something went wrong on the sign-in page.")
        raise ValueError(f"{name} was not connected: {why[:240]}")
    before = {a["id"] for a in accounts.list_accounts()}
    mine = sync_accounts()
    same = [a for a in mine if a["platform"] == platform]
    want = "zn_" + str(params.get("accountId") or "")
    pick = next((a for a in same if a["id"] == want), None) or next((a for a in same if a["id"] not in before), None) or (same[-1] if same else None)
    if not pick:
        raise ValueError(f"{name} was not connected: Zernio shows no {name} account yet. Press Connect again.")
    return pick


def sync_accounts() -> list:
    """Copy this person's accounts from Zernio into the local list, and return it."""
    pid = profile_id()
    got = _call("GET", "/accounts", params={"profileId": pid}).get("accounts") or []
    old = {a["id"]: a for a in accounts._read("accounts.json", []) if a.get("zernio_id")}
    fresh = []
    for a in got:
        plat = a.get("platform")
        if plat not in PLATFORMS or a.get("isActive") is False or not a.get("_id"):
            continue
        aid = "zn_" + str(a["_id"])
        who = str(a.get("username") or "")
        label = ("@" + who.lstrip("@")) if plat == "instagram" and who else str(a.get("displayName") or who or accounts.PLATFORM_NAMES[plat])
        pic = str(a.get("profilePicture") or a.get("avatarUrl") or "")
        fresh.append({"id": aid, "zernio_id": str(a["_id"]), "platform": plat, "name": _clean(label, 100),
                      "detail": _clean(who if plat == "youtube" and who and who != label else "", 100),
                      "avatar": pic if pic.startswith("https://") else "", "profile_id": pid,
                      "added": (old.get(aid) or {}).get("added") or time.time()})
    accounts.put_all(fresh)
    return accounts.list_accounts()


def disconnect(local_id: str):
    """Remove one of this person's accounts at Zernio, then from the local list."""
    acc = accounts.get(local_id)
    if not acc:
        raise ValueError("That account is not connected.")
    try:
        _call("DELETE", f"/accounts/{acc['zernio_id']}")
    except ZernioError as e:
        if e.status != 404:
            raise
    accounts.remove(local_id)


# ------------------------------------------------------------------ posting
def _clean(v, limit) -> str:
    """Text on its way to Zernio or the page: one line, no control characters, no angle brackets."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f<>]", " ", str(v or ""))).strip()[:limit]


def upload(path: Path) -> str:
    """Send the clip file to Zernio's storage and return the address Zernio gives it."""
    size = path.stat().st_size
    box = _call("POST", "/media/presign", json={"filename": path.name, "contentType": "video/mp4", "size": size})
    if not box.get("uploadUrl") or not box.get("publicUrl"):
        raise ZernioError("Zernio did not accept the clip upload. Try again in a moment.")

    def chunks():
        with path.open("rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    return
                yield b
    try:     # the address is already signed: no key goes with this one
        r = httpx.put(box["uploadUrl"], content=chunks(), headers={"Content-Type": "video/mp4", "Content-Length": str(size)}, timeout=900)
    except httpx.HTTPError:
        raise ZernioError("The clip upload to Zernio was interrupted. Try again.") from None
    if r.status_code >= 300:
        raise ZernioError(f"Zernio's storage refused the clip ({r.status_code}).")
    return str(box["publicUrl"])


def _entry(post: dict, zernio_id: str) -> dict:
    for e in post.get("platforms") or []:
        a = e.get("accountId")
        if (a.get("_id") if isinstance(a, dict) else a) == zernio_id:
            return e
    return {}


def publish(acc: dict, path: Path, title: str, caption: str, tags: list, privacy: str, key: str, earlier: str = "", remember=None):
    """Upload the clip and publish it now on one account. Returns (Zernio post id, link to the post).
    `earlier` is the Zernio post of a previous try: if it is still in progress or already published, it is
    followed instead of creating a second post. `remember` is called with the post id as soon as it exists."""
    post = {}
    if earlier:
        try:
            post = _call("GET", f"/posts/{earlier}").get("post") or {}
        except ZernioError:
            raise
        e = _entry(post, acc["zernio_id"])
        if e.get("status") == "failed" or post.get("status") == "failed" or not post:
            post, earlier = {}, ""      # the earlier try failed for good: make a new post
    if earlier:
        return _wait(post, earlier, acc)
    media = upload(path)
    title = _clean(title, 100) or "Clip"
    cap = re.sub(r"[\x00-\x09\x0b-\x1f\x7f<>]", " ", str(caption or "")).strip()[:4900]   # line breaks stay
    body = {"publishNow": True, "mediaItems": [{"type": "video", "url": media}], "title": title}
    if acc["platform"] == "youtube":
        total, kept = 0, []
        for t in tags or []:
            t = _clean(str(t).lstrip("#"), 100).replace(" ", "")
            if t and total + len(t) <= 500 and len(kept) < 15:
                kept.append(t)
                total += len(t)
        vis = privacy if privacy in ("public", "unlisted", "private") else "public"
        body.update(content=cap + "\n\n#Shorts", tags=kept,
                    platforms=[{"platform": "youtube", "accountId": acc["zernio_id"],
                                "platformSpecificData": {"title": title, "visibility": vis, "madeForKids": False, "categoryId": "20"}}])
    else:
        body.update(content=(title + "\n\n" + cap)[:2200],
                    platforms=[{"platform": "instagram", "accountId": acc["zernio_id"], "platformSpecificData": {"shareToFeed": True}}])
    post = _call("POST", "/posts", json=body, headers={"Idempotency-Key": key}, timeout=300).get("post") or {}
    pid = str(post.get("_id") or "")
    if pid and remember:
        remember(pid)
    return _wait(post, pid, acc)


def _wait(post: dict, pid: str, acc: dict):
    """Follow a post until the platform has published it or refused it."""
    for n in range(40):         # normally answered at once; otherwise wait up to about three minutes
        e = _entry(post, acc["zernio_id"])
        if e.get("status") == "published" or (not e and post.get("status") == "published"):
            return pid, str(e.get("platformPostUrl") or "")
        if e.get("status") == "failed" or post.get("status") == "failed":
            raise RuntimeError(f"{accounts.PLATFORM_NAMES[acc['platform']]} did not accept the clip: {_clean(e.get('errorMessage') or 'no reason given', 240)}")
        if not pid:
            raise ZernioError("Zernio did not say what happened to the post.")
        time.sleep(5)
        post = _call("GET", f"/posts/{pid}").get("post") or post
    raise RuntimeError("The platform is still processing the clip. It will be tried again.")


def post_link(zernio_post: str, zernio_account: str) -> str:
    """The link of an already published post (empty when there is none yet)."""
    post = _call("GET", f"/posts/{zernio_post}").get("post") or {}
    return str(_entry(post, zernio_account).get("platformPostUrl") or "")


def views(zernio_post: str):
    """Views of a post, or None when Zernio cannot say (yet). Only a "busy" answer is raised."""
    try:
        got = _call("GET", "/analytics", params={"postId": zernio_post})
    except ZernioError as e:
        if e.status == 429:
            raise
        return None
    v = (got.get("analytics") or got).get("views")
    return int(v) if isinstance(v, (int, float)) else None
