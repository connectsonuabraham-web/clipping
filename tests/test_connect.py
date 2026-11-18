"""Connecting YouTube and Instagram through Zernio, and posting a clip. Zernio is replaced by a stand-in answering the
way its documentation says, so nothing leaves this machine and no real key is needed."""
import json, os, sys, tempfile, time
from urllib.parse import parse_qs, urlparse
os.environ["CLIPKONTRAST_DATA"] = tempfile.mkdtemp(prefix="pc-connect-")
os.environ.update(DATABASE_URL="", CLIPKONTRAST_ACCOUNTS="1", CLIPKONTRAST_PUBLIC_URL="https://clips.example.com", CLIPKONTRAST_VERIFY_EMAIL="0",
                  ZERNIO_API_KEY="", ZERNIO_API_KEY_FILE="", ZERNIO_PROFILE_ID="")
sys.path.insert(0, ".")
from pathlib import Path
from fastapi.testclient import TestClient
from studio import accounts, auth, config, ctx, db, jobs, posting, server, zernio
db.init()
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

BASE = "https://clips.example.com"
FAKE_KEY = "sk_test_dummy_key_for_tests"
def person(email):
    u, _ = auth._create(email, email.split("@")[0], password_hash="x")
    cl = TestClient(server.app, base_url=BASE, follow_redirects=False)
    cl.cookies.set(auth.COOKIE, auth.start_session(u.id))
    return u, cl
a_user, a = person("one@example.com")
b_user, b = person("two@example.com")

# ---- no key yet: the page says so, and Connect comes back with a reason
check("without a key Zernio is not ready", b.get("/api/status").json()["zernio"], {"ready": False, "platforms": ["youtube", "instagram"]})
r = b.get("/oauth/youtube/start")
check("Connect without a key explains what to add", (r.status_code, "ZERNIO_API_KEY" in r.headers.get("location", "")), (303, True))
os.environ["ZERNIO_API_KEY"] = FAKE_KEY
config._kept.clear()
check("with a key Zernio is ready", b.get("/api/status").json()["zernio"]["ready"], True)

# ---- Zernio, as a stand-in
class R:
    def __init__(self, code, data=None):
        self.status_code, self._d, self.text = code, data, json.dumps(data)
    def json(self):
        if self._d is None:
            raise ValueError
        return self._d
Z = {"profiles": {}, "accounts": {}, "calls": [], "puts": [], "posts": {}, "post_mode": "published", "n": 0}
def request(method, url, params=None, json=None, headers=None, timeout=None):
    path = url.replace(zernio.BASE, "")
    Z["calls"].append((method, path, params, json, headers or {}))
    if (headers or {}).get("Authorization") != f"Bearer {FAKE_KEY}":
        return R(401, {"error": "Invalid API key"})
    if method == "GET" and path == "/profiles":
        return R(200, {"profiles": [{"_id": v, "externalId": k} for k, v in Z["profiles"].items() if k == params.get("externalId")]})
    if method == "POST" and path == "/profiles":
        if json["externalId"] in Z["profiles"]:
            return R(409, {"error": "exists", "details": {"existingProfileId": Z["profiles"][json["externalId"]]}})
        Z["profiles"][json["externalId"]] = "prof_" + str(len(Z["profiles"]) + 1)
        return R(201, {"profile": {"_id": Z["profiles"][json["externalId"]], "name": json["name"]}})
    if method == "GET" and path.startswith("/connect/"):
        return R(200, {"authUrl": "https://zernio.com/oauth/start?p=" + path.split("/")[-1], "state": "zs"})
    if method == "GET" and path == "/accounts":
        return R(200, {"accounts": [x for x in Z["accounts"].values() if x["profileId"] == params["profileId"]]})
    if method == "DELETE" and path.startswith("/accounts/"):
        return R(200, {"ok": True}) if Z["accounts"].pop(path.split("/")[-1], None) else R(404, {"error": "no"})
    if method == "POST" and path == "/media/presign":
        return R(200, {"uploadUrl": "https://storage.example/up?sig=1", "publicUrl": "https://cdn.example/clip01.mp4", "key": "k", "expiresIn": 3600})
    if method == "POST" and path == "/posts":
        Z["n"] += 1
        pid = f"post_{Z['n']}"
        e = json["platforms"][0]
        ok = Z["post_mode"] == "published"
        Z["posts"][pid] = {"_id": pid, "status": "published" if ok else "failed", "platforms": [{
            "platform": e["platform"], "accountId": {"_id": e["accountId"]}, "status": "published" if ok else "failed",
            "platformPostUrl": "https://www.youtube.com/shorts/abc" if ok else "", "errorMessage": "" if ok else "Video too long"}]}
        return R(201 if ok else 207, {"post": Z["posts"][pid]})
    if method == "GET" and path.startswith("/posts/"):
        return R(200, {"post": Z["posts"][path.split("/")[-1]]})
    if method == "GET" and path == "/analytics":
        return R(200, {"analytics": {"views": 42}})
    return R(404, {"error": "unknown"})
def put(url, content=None, headers=None, timeout=None):
    Z["puts"].append((url, b"".join(content), headers or {}))
    return R(200, {})
zernio.httpx.request, zernio.httpx.put = request, put
zernio.time.sleep = lambda s: None
def add_account(profile, aid, platform, username, name=""):
    Z["accounts"][aid] = {"_id": aid, "platform": platform, "profileId": profile, "username": username, "displayName": name, "isActive": True}
def mark(u):
    return u.id

# ---- connecting
r = a.get("/oauth/youtube/start")
check("Connect goes to the address Zernio gave", (r.status_code, r.headers["location"]), (303, "https://zernio.com/oauth/start?p=youtube"))
check("a profile was made for this person, named by their id", Z["profiles"], {a_user.id: "prof_1"})
conn = next(c for c in Z["calls"] if c[1] == "/connect/youtube")
back = parse_qs(urlparse(conn[2]["redirect_url"]).query)
check("Zernio is told to return to our callback, with a one-time value", (conn[2]["redirect_url"].startswith(BASE + "/oauth/youtube/callback?s="), conn[2]["profileId"]), (True, "prof_1"))
state = back["s"][0]
add_account("prof_1", "acc_yt", "youtube", "mychannel", "My Channel")
add_account("prof_1", "acc_ig", "instagram", "clipper")
r = a.get("/oauth/youtube/callback", params={"s": state, "connected": "youtube", "accountId": "acc_yt", "profileId": "prof_other"})
check("coming back adds the account and lands on Connected apps", (r.status_code, r.headers["location"].startswith("/app/settings/apps?connected=youtube")), (303, True))
accs = {x["platform"]: x for x in a.get("/api/accounts").json()}
check("both accounts are listed with their names", (accs["youtube"]["name"], accs["instagram"]["name"]), ("My Channel", "@clipper"))
check("the key never reaches the page", FAKE_KEY in a.get("/api/accounts").text + a.get("/api/status").text, False)
check("the other person sees none of them", b.get("/api/accounts").json(), [])
r = a.get("/oauth/youtube/callback", params={"s": state, "connected": "youtube"})
check("a used one-time value is refused", "connect_error" in r.headers["location"])
r = b.get("/oauth/youtube/callback", params={"s": "made-up"})
check("a made-up one is refused", "connect_error" in r.headers["location"])
other = parse_qs(urlparse(a.get("/oauth/youtube/start").headers["location"]).query)
state2 = parse_qs(urlparse([c for c in Z["calls"] if c[1] == "/connect/youtube"][-1][2]["redirect_url"]).query)["s"][0]
r = b.get("/oauth/youtube/callback", params={"s": state2})
check("one person's sign-in cannot be finished by another", "connect_error" in r.headers["location"])
for code, words in (("no_youtube_channel", "no YouTube channel"), ("personal_account_not_supported", "Business or Creator"), ("oauth_denied", "cancelled")):
    st = parse_qs(urlparse(b.get("/oauth/instagram/start").headers["location"] and [c for c in Z["calls"] if c[1] == "/connect/instagram"][-1][2]["redirect_url"]).query)["s"][0]
    r = b.get("/oauth/instagram/callback", params={"s": st, "error": code})
    check(f"{code} is explained", words in r.headers["location"].replace("+", " "))
check("two people get two profiles", Z["profiles"], {a_user.id: "prof_1", b_user.id: "prof_2"})
check("an unknown platform does not exist", b.get("/oauth/myspace/start").status_code, 404)

# ---- disconnecting
n = len([c for c in Z["calls"] if c[0] == "DELETE"])
r = b.delete("/api/accounts/" + accs["youtube"]["id"], headers={"Origin": BASE})
check("another person cannot remove my account", (r.status_code, len([c for c in Z["calls"] if c[0] == "DELETE"]) - n), (404, 0))
r = a.delete("/api/accounts/" + accs["instagram"]["id"], headers={"Origin": BASE})
check("disconnect removes it at Zernio and here", (r.status_code, "acc_ig" in Z["accounts"], [x["platform"] for x in a.get("/api/accounts").json()]), (200, False, ["youtube"]))
add_account("prof_1", "acc_ig", "instagram", "clipper")
check("refresh brings accounts back from Zernio", sorted(x["platform"] for x in a.post("/api/accounts/refresh", headers={"Origin": BASE}).json()), ["instagram", "youtube"])

# ---- older entries are hidden but never dropped
with ctx.as_user(a_user.id):
    accounts._write("accounts.json", accounts._read("accounts.json", []) + [{"id": "yt_old", "platform": "youtube", "name": "Old", "added": 1, "refresh_token": "x"}])
    check("an old entry is not shown", [x["id"] for x in accounts.list_accounts() if x["id"] == "yt_old"], [])
    zernio.sync_accounts()
    check("...but is still in the file after a refresh", any(x["id"] == "yt_old" for x in accounts._read("accounts.json", [])))

# ---- posting
with ctx.as_user(a_user.id):
    jd = config.user_dir(a_user.id) / "jobs" / "job-12345678" / "clips"
jd.mkdir(parents=True)
clip = {"id": "c1", "status": "done", "file": "clip01.mp4", "title": "A <b>great</b> moment", "hook": "h", "description": "Look at this", "hashtags": ["#fun", "game"], "score": 9}
(jd.parent / "job.json").write_text(json.dumps({"id": "job-12345678", "user": a_user.id, "dir": str(jd.parent), "clips": [clip], "status": "done",
                                                "creator": None, "created": time.time(), "options": {}, "source": {"type": "file"}}), encoding="utf-8")
(jd / "clip01.mp4").write_bytes(b"\x00" * 6_000)
jobs.load_user(a_user.id)
yt, ig = accs["youtube"]["id"], next(x["id"] for x in a.get("/api/accounts").json() if x["platform"] == "instagram")
with ctx.as_user(a_user.id):
    Z["calls"].clear(); Z["puts"].clear()
    rid, url = zernio.publish(accounts.get(yt), jd / "clip01.mp4", "A <b>great</b> moment", "Look at this", ["#fun", "game"], "unlisted", "k1")
    check("YouTube: published, with its link", (rid, url), ("post_1", "https://www.youtube.com/shorts/abc"))
    check("the file went to the presigned address, without the key", (Z["puts"][0][0], len(Z["puts"][0][1]), "Authorization" in Z["puts"][0][2]), ("https://storage.example/up?sig=1", 6000, False))
    sent = next(c for c in Z["calls"] if c[1] == "/posts")
    pf = sent[3]["platforms"][0]
    check("the post names the clip, title, visibility and the account", (sent[3]["mediaItems"][0]["url"], pf["accountId"], pf["platformSpecificData"]["visibility"], pf["platformSpecificData"]["title"]),
          ("https://cdn.example/clip01.mp4", "acc_yt", "unlisted", "A b great /b moment"))
    check("tags lose the # and the post goes out now", (sent[3]["tags"], sent[3]["publishNow"], sent[3]["content"].endswith("#Shorts")), (["fun", "game"], True, True))
    check("an Idempotency-Key is sent", sent[4].get("Idempotency-Key"), "k1")
    zernio.publish(accounts.get(ig), jd / "clip01.mp4", "Title", "Caption", [], "public", "k2")
    sent = [c for c in Z["calls"] if c[1] == "/posts"][-1]
    check("Instagram: a Reel shared to the feed", (sent[3]["platforms"][0]["platform"], sent[3]["platforms"][0]["platformSpecificData"]), ("instagram", {"shareToFeed": True}))
    Z["post_mode"] = "failed"
    try:
        zernio.publish(accounts.get(yt), jd / "clip01.mp4", "T", "C", [], "public", "k3"); msg = ""
    except RuntimeError as e:
        msg = str(e)
    check("a platform that refuses gives its reason", "Video too long" in msg)
    Z["post_mode"] = "published"

r = a.post("/api/posts", json={"job": "job-12345678", "clip": "c1", "accounts": [yt, "zn_someone_elses"], "now": True}, headers={"Origin": BASE})
check("posting queues only my own accounts", (r.status_code, r.json()), (200, {"queued": 1}))
r = b.post("/api/posts", json={"job": "job-12345678", "clip": "c1", "accounts": [yt], "now": True}, headers={"Origin": BASE})
check("another person cannot post my clip", r.status_code, 404)
r = a.post("/api/posts", json={"job": "job-12345678", "clip": "c1", "accounts": [ig], "at": "soon"}, headers={"Origin": BASE})
check("a bad time is refused", r.status_code, 400)
r = a.post("/api/posts", json={"job": "job-12345678", "clip": "c1", "accounts": [ig], "at": time.time() + 7200}, headers={"Origin": BASE})
check("a chosen time is kept", r.status_code, 200)
with ctx.as_user(a_user.id):
    mine = posting._mine()
    check("the scheduled one waits for its time", sorted(p["status"] for p in mine), ["scheduled", "scheduled"])
    first = next(p for p in mine if p["account"] == yt)
    Z["calls"].clear()
    posting._post(first)
    check("the background post ends as posted, with link and Zernio id", (first["status"], first["url"], first["remote_id"]), ("posted", "https://www.youtube.com/shorts/abc", "post_4"))
    check("the clip card shows it", jobs.get("job-12345678")["clips"][0]["posts"][first["id"]]["status"], "posted")
    posting._stats_for([first])
    check("views come from Zernio", first["views"], 42)
    Z["post_mode"] = "failed"; Z["calls"].clear()
    sec = next(p for p in mine if p["account"] == ig)
    sec["due_at"] = 0
    posting._post(sec)
    k1 = next(c for c in Z["calls"] if c[1] == "/posts")[4]["Idempotency-Key"]
    check("a failed try goes back to waiting, with the reason", (sec["status"], "Video too long" in sec["error"]), ("scheduled", True))
    Z["calls"].clear()
    posting._post(sec)
    k2 = next(c for c in Z["calls"] if c[1] == "/posts")[4]["Idempotency-Key"]
    check("a retry uses a new Idempotency-Key", k1 != k2)
g = a.get(f"/api/posts/{first['id']}")
check("the post can be looked up by its owner", (g.status_code, g.json().get("status"), "user" in g.json()), (200, "posted", False))
check("...and not by anyone else", b.get(f"/api/posts/{first['id']}").status_code, 404)
bad = zernio.ZernioError
try:
    os.environ["ZERNIO_API_KEY"] = "sk_wrong_key_for_tests_xx"; config._kept.clear()
    with ctx.as_user(a_user.id):
        zernio.sync_accounts(); msg = ""
except zernio.ZernioError as e:
    msg = str(e)
check("a refused key gives a plain message that never shows the key", ("refused" in msg, "sk_wrong" in msg), (True, False))

print("ALL PASSED" if not fails else f"{len(fails)} failed")
import shutil; db.engine.dispose(); shutil.rmtree(os.environ["CLIPKONTRAST_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
