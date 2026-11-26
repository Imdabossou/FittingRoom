"""FittingRoom server: your clothes, your photos, try-on on your own GPU. Nothing leaves the machine."""
import hashlib
import hmac
import io
import json
import re
import os
import secrets
import sqlite3
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

from engine.garment import extract
from gpu import Worker, image_part

ROOT = Path(__file__).resolve().parent
VERSION = "0.1.1"
DATA = Path(os.environ.get("FITTINGROOM_DATA", ROOT.parent / "data"))
MODELS = os.environ.get("FITTINGROOM_MODELS", str(ROOT.parent / "models"))
WEB = os.environ.get("FITTINGROOM_WEB") == "1"  # the browser UI is for quick testing; the phone app is the UI
(DATA / "img").mkdir(parents=True, exist_ok=True)

SLOTS = ["upper", "outer", "lower", "dress", "shoes", "accessory"]
TRYABLE = {"upper": "upper", "outer": "outer", "lower": "lower", "dress": "dress"}
TYPES = ["t-shirt", "shirt", "blouse", "polo", "vest top", "jumper", "cardigan", "hoodie", "sweatshirt",
         "jacket", "coat", "blazer", "jeans", "trousers", "shorts", "skirt", "leggings", "dress", "jumpsuit",
         "shoes", "boots", "trainers", "bag", "hat", "scarf", "belt", "other"]

# ---- storage --------------------------------------------------------------------------------
db_lock = threading.Lock()
db = sqlite3.connect(DATA / "wardrobe.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
create table if not exists photos(id integer primary key, file text, created real, tips text);
create table if not exists items(id integer primary key, name text, slot text, type text, colours text,
  pattern text, formality text, warmth text, seasons text, file_cut text, file_white text, file_orig text,
  created real, tagged integer default 0, worn integer default 0, last_worn real);
create table if not exists looks(id integer primary key, key text unique, photo_id integer, items text,
  file text, created real, saved integer default 0, seed integer);
""")
for tbl, col, decl in (("items", "sleeves", "text default 'long'"), ("items", "legs", "text default 'full'"),
                       ("looks", "combo", "text")):
    if col not in [r[1] for r in db.execute(f"pragma table_info({tbl})")]:
        db.execute(f"alter table {tbl} add column {col} {decl}")
db.execute("create index if not exists looks_combo on looks(combo, id)")
db.commit()


def q(sql, *args):
    with db_lock:
        cur = db.execute(sql, args)
        db.commit()
        return cur


def rows(sql, *args):
    with db_lock:
        return [dict(r) for r in db.execute(sql, args).fetchall()]


def save_img(img: Image.Image, kind, fmt="JPEG"):
    name = f"{kind}-{int(time.time() * 1000)}-{secrets.token_hex(4)}.{'png' if fmt == 'PNG' else 'jpg'}"
    if fmt == "PNG":
        img.save(DATA / "img" / name, "PNG", optimize=True)
    else:
        img.convert("RGB").save(DATA / "img" / name, "JPEG", quality=90)
    return name


def load_upload(f: UploadFile, max_side=2400):
    try:
        img = Image.open(io.BytesIO(f.file.read()))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise HTTPException(400, "That file isn't an image this server can read.")
    img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img


# ---- sign-in: one household passcode --------------------------------------------------------
PASS_FILE = DATA / "passcode.txt"
if not PASS_FILE.exists():
    PASS_FILE.write_text(f"{secrets.randbelow(10**6):06d}\n")
    os.chmod(PASS_FILE, 0o600)
PASSCODE = PASS_FILE.read_text().strip()
KEY_FILE = DATA / "key.bin"
if not KEY_FILE.exists():
    KEY_FILE.write_bytes(secrets.token_bytes(32))
    os.chmod(KEY_FILE, 0o600)
KEY = KEY_FILE.read_bytes()
fails = {}


def token(days=90):
    exp = str(int(time.time()) + days * 86400)
    return exp + "." + hmac.new(KEY, exp.encode(), hashlib.sha256).hexdigest()


def valid(tok):
    try:
        exp, sig = tok.split(".")
        return int(exp) > time.time() and hmac.compare_digest(sig, hmac.new(KEY, exp.encode(), hashlib.sha256).hexdigest())
    except Exception:
        return False


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
worker = Worker(MODELS)


@app.middleware("http")
async def guard(request: Request, call_next):
    p = request.url.path
    open_paths = p in ("/api/login", "/api/info", "/") or p.startswith("/static/") or p in ("/manifest.webmanifest", "/sw.js")
    auth = request.headers.get("authorization", "")
    tok = auth[7:] if auth.lower().startswith("bearer ") else request.cookies.get("wt", "")
    if p.startswith(("/api/", "/img/")) and not open_paths and not valid(tok):
        return JSONResponse({"error": "Sign in first."}, 401)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; "
                                               "style-src 'self'; script-src 'self'; frame-ancestors 'none'")
    if p.startswith(("/api/", "/img/")):
        resp.headers["Cache-Control"] = "private, no-store" if p.startswith("/api/") else "private, max-age=31536000, immutable"
    return resp


@app.post("/api/login")
def login(request: Request, passcode: str = Form(...)):
    ip = request.client.host if request.client else "?"
    n, t = fails.get(ip, (0, 0))
    if n >= 5 and time.time() - t < 300:
        raise HTTPException(429, "Too many tries. Wait five minutes.")
    if not hmac.compare_digest(passcode.strip(), PASSCODE):
        fails[ip] = (n + 1, time.time())
        raise HTTPException(401, "Wrong passcode.")
    fails.pop(ip, None)
    # the phone app keeps the token itself (sent as a Bearer header); the browser gets a cookie
    r = JSONResponse({"ok": True, "token": token(365)})
    r.set_cookie("wt", token(), max_age=90 * 86400, httponly=True, samesite="strict",
                 secure=request.url.scheme == "https")
    return r


@app.get("/api/info")
def info():
    return {"name": "FittingRoom", "version": VERSION}


@app.post("/api/logout")
def logout():
    r = JSONResponse({"ok": True})
    r.delete_cookie("wt")
    return r


@app.get("/api/me")
def me():
    return {"ok": True, "gpu": worker.resident, "slots": SLOTS, "types": TYPES}


@app.get("/img/{name}")
def img(name: str):
    if "/" in name or ".." in name:
        raise HTTPException(404)
    p = DATA / "img" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ---- jobs -----------------------------------------------------------------------------------
@app.get("/api/jobs/{jid}")
def job(jid: str):
    j = worker.job(jid)
    if not j:
        raise HTTPException(404, "That job has gone.")
    return {k: v for k, v in j.items()}


# ---- body photos ----------------------------------------------------------------------------
@app.get("/api/photos")
def photos():
    return rows("select * from photos order by id desc")


@app.post("/api/photos")
def add_photo(file: UploadFile = File(...)):
    im = load_upload(file)
    name = save_img(im, "me")
    pid = q("insert into photos(file, created, tips) values(?,?,?)", name, time.time(), "[]").lastrowid

    def run(w, j):
        rep = w.tryon.check_person(im)
        q("update photos set tips=? where id=?", json.dumps(rep["tips"]), pid)
        return rep
    return {"id": pid, "file": name, "job": worker.submit("check", run, priority=2)}


@app.delete("/api/photos/{pid}")
def del_photo(pid: int):
    for r in rows("select file from looks where photo_id=?", pid) + rows("select file from photos where id=?", pid):
        (DATA / "img" / r["file"]).unlink(missing_ok=True)
    q("delete from looks where photo_id=?", pid)
    q("delete from photos where id=?", pid)
    return {"ok": True}


# ---- clothes --------------------------------------------------------------------------------
def item_out(r):
    r = dict(r)
    for k in ("colours", "seasons"):
        r[k] = json.loads(r[k] or "[]")
    r["tryable"] = r["slot"] in TRYABLE
    return r


@app.get("/api/items")
def items():
    return [item_out(r) for r in rows("select * from items order by id desc")]


SLEEVES = ["none", "short", "three-quarter", "long"]
LEGS = ["short", "knee", "calf", "full"]
TAG_SCHEMA = {"type": "object", "properties": {
    "name": {"type": "string", "maxLength": 40},
    "slot": {"enum": SLOTS}, "type": {"enum": TYPES},
    "colours": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
    "pattern": {"enum": ["plain", "striped", "checked", "floral", "graphic", "logo", "textured", "other"]},
    "formality": {"enum": ["lounge", "casual", "smart casual", "smart", "formal", "sport"]},
    "warmth": {"enum": ["light", "medium", "warm"]},
    "seasons": {"type": "array", "items": {"enum": ["spring", "summer", "autumn", "winter"]}},
    "sleeves": {"enum": SLEEVES}, "legs": {"enum": LEGS}},
    "required": ["name", "slot", "type", "colours", "pattern", "formality", "warmth", "seasons", "sleeves", "legs"]}


def tag_job(iid, white: Image.Image, hint):
    def run(w, j):
        t = w.chat([image_part(white), {"type": "text", "text":
            "Describe this clothing item for a wardrobe catalogue. name: a short plain name such as "
            "'Grey striped cardigan', no brand names. slot: upper = tops, shirts, knitwear; outer = coats and "
            "jackets; lower = trousers, jeans, shorts, skirts; dress = dresses and jumpsuits. colours: the main "
            f"colours in plain words, most prominent first. sleeves: none for vests, tank tops and strappy "
            "dresses; short ends above the elbow; three-quarter ends between elbow and wrist; long reaches the "
            "wrist. Use none for trousers, shorts and skirts. legs: how far down the leg it reaches, for "
            "bottoms and dresses: short = above mid-thigh (shorts, mini skirts), knee, calf (midi), full = ankle. "
            f"Use short for tops. The owner said it is: {hint}."}], TAG_SCHEMA)
        cur = rows("select slot from items where id=?", iid)
        if not cur:
            return t
        q("update items set name=?, slot=?, type=?, colours=?, pattern=?, formality=?, warmth=?, seasons=?, "
          "sleeves=?, legs=?, tagged=1 where id=?",
          t["name"][:40], cur[0]["slot"] or t["slot"], t["type"], json.dumps(t["colours"][:3]), t["pattern"],
          t["formality"], t["warmth"], json.dumps(sorted(set(t["seasons"]))), t["sleeves"], t["legs"], iid)
        return t
    return worker.submit("tag", run, priority=6)


KIND_SLOT = {"top": "upper", "jacket": "outer", "trousers": "lower", "shorts": "lower", "skirt": "lower",
             "dress": "dress", "shoes": "shoes", "other": "accessory"}


@app.post("/api/items/preview")
def item_preview(file: UploadFile = File(...), guide: str = Form("")):
    """Cut the item out and say if the photo is good enough. Nothing is saved yet."""
    im = load_upload(file, 3000)
    g = None
    if guide:
        try:
            g = tuple(float(v) for v in guide.split(","))
            assert len(g) == 4 and all(0 <= v <= 1 for v in g)
        except Exception:
            raise HTTPException(400, "Bad outline box.")
    cut, white, rep = extract(im, g)
    if cut is None:
        return {"ok": False, "problem": rep.get("problem")}
    o, c, wt = save_img(im, "orig"), save_img(cut, "cut", "PNG"), save_img(white, "item")
    return {"ok": rep["ok"], "problem": rep.get("problem"), "orig": o, "cut": c, "white": wt}


@app.post("/api/items")
def add_item(kind: str = Form(...), orig: str = Form(...), cut: str = Form(...), white: str = Form(...)):
    for n in (orig, cut, white):
        if "/" in n or ".." in n or not (DATA / "img" / n).exists():
            raise HTTPException(400, "Unknown image.")
    slot = KIND_SLOT.get(kind, "accessory")
    iid = q("insert into items(name, slot, type, colours, seasons, file_cut, file_white, file_orig, created) "
            "values(?,?,?,?,?,?,?,?,?)", f"New {kind}", slot, kind if kind in TYPES else "other", "[]", "[]",
            cut, white, orig, time.time()).lastrowid
    jid = tag_job(iid, Image.open(DATA / "img" / white).copy(), kind)
    return {"id": iid, "job": jid}


@app.post("/api/items/catalogue")
def add_catalogue_item(kind: str = Form(...), file: UploadFile = File(...)):
    """A shop's product photo (plain background) can skip the floor photo."""
    im = load_upload(file)
    cut, white, rep = extract(im, None)
    if cut is None:
        white = im
        cut = im.convert("RGBA")
    o, c, wt = save_img(im, "orig"), save_img(cut, "cut", "PNG"), save_img(white, "item")
    return add_item(kind, o, c, wt)


@app.patch("/api/items/{iid}")
async def edit_item(iid: int, request: Request):
    body = await request.json()
    sets, args = [], []
    for k in ("name", "slot", "type", "pattern", "formality", "warmth", "sleeves", "legs"):
        if k in body:
            if k == "slot" and body[k] not in SLOTS:
                raise HTTPException(400, "Unknown slot.")
            if k == "sleeves" and body[k] not in SLEEVES or k == "legs" and body[k] not in LEGS:
                raise HTTPException(400, f"Unknown {k}.")
            sets.append(f"{k}=?"); args.append(str(body[k])[:60])
    for k in ("colours", "seasons"):
        if k in body and isinstance(body[k], list):
            sets.append(f"{k}=?"); args.append(json.dumps([str(v)[:20] for v in body[k]][:4]))
    if body.get("worn"):
        sets.append("worn=worn+1"); sets.append("last_worn=?"); args.append(time.time())
    if sets:
        q(f"update items set {', '.join(sets)} where id=?", *args, iid)
    r = rows("select * from items where id=?", iid)
    if not r:
        raise HTTPException(404)
    return item_out(r[0])


@app.delete("/api/items/{iid}")
def del_item(iid: int):
    r = rows("select * from items where id=?", iid)
    if r:
        for k in ("file_cut", "file_white", "file_orig"):
            if r[0][k]:
                (DATA / "img" / r[0][k]).unlink(missing_ok=True)
        q("delete from items where id=?", iid)
    return {"ok": True}


@app.post("/api/items/{iid}/retag")
def retag(iid: int):
    r = rows("select * from items where id=?", iid)
    if not r:
        raise HTTPException(404)
    return {"job": tag_job(iid, Image.open(DATA / "img" / r[0]["file_white"]).copy(), r[0]["type"])}


# ---- try-on ---------------------------------------------------------------------------------
ORDER = {"lower": 0, "dress": 0, "upper": 1, "outer": 2}


RENDER = "v6"  # bump when masking or the model changes, so old renders are not served as current


def combo(pid, its):
    """Identifies a photo + garments as rendered."""
    return f"{pid}|" + ",".join(str(i["id"]) for i in its) + f"|{RENDER}"


def latest(c):
    r = rows("select * from looks where combo=? order by id desc limit 1", c)
    return r[0] if r else None


def outfit(pid, item_ids):
    ph = rows("select * from photos where id=?", pid)
    if not ph:
        raise HTTPException(404, "Pick a photo of yourself first.")
    ids = [int(i) for i in item_ids][:6]
    its = [item_out(r) for r in rows(f"select * from items where id in ({','.join('?' * len(ids))})", *ids)] if ids else []
    its = [i for i in its if i["tryable"]]
    if not its:
        raise HTTPException(400, "Pick at least one top, bottom or dress.")
    if any(i["slot"] == "dress" for i in its) and len(its) > 1:
        its = [i for i in its if i["slot"] in ("dress", "outer")]
    its.sort(key=lambda i: (ORDER[i["slot"]], i["id"]))
    return ph[0], its


@app.get("/api/looks/latest")
def latest_look(photo_id: int, items: str):
    """The newest render of this outfit, if there is one, so it shows without rendering again."""
    try:
        ph, its = outfit(photo_id, [v for v in items.split(",") if v])
    except HTTPException:
        return {"look": None}
    return {"look": latest(combo(photo_id, its))}


@app.post("/api/tryon")
async def tryon(request: Request):
    """Without a seed: show the newest render of this outfit, or make one. With a seed: a new version."""
    body = await request.json()
    pid = int(body["photo_id"])
    ph, its = outfit(pid, body.get("items") or [])
    steps = max(10, min(50, int(body.get("steps", 50))))
    c = combo(pid, its)
    if body.get("seed") is None:
        have = latest(c)
        if have:
            return {"look": have}
        seed = 42
    else:
        seed = int(body["seed"])
        have = rows("select * from looks where key=?", f"{c}|{seed}|{steps}")
        if have:
            return {"look": have[0]}

    def run(w, j):
        # reuse the newest render of the longest finished part: changing only the top re-renders only the top
        start, cur = 0, Image.open(DATA / "img" / ph["file"]).convert("RGB")
        for k in range(len(its) - 1, 0, -1):
            pre = latest(combo(pid, its[:k]))
            if pre:
                start, cur = k, Image.open(DATA / "img" / pre["file"]).convert("RGB")
                break
        todo = its[start:]
        for n, it in enumerate(todo):
            j["stage"] = f"Putting on {it['name']}" + (f" ({n + 1} of {len(todo)})" if len(todo) > 1 else "")
            garment = Image.open(DATA / "img" / it["file_white"]).convert("RGB")
            cur = w.tryon.apply(cur, garment, TRYABLE[it["slot"]], steps=steps, seed=seed,
                                progress=lambda f, n=n: j.__setitem__("progress", (n + f) / len(todo)))
            part = its[:start + n + 1]
            pc = combo(pid, part)
            name = save_img(cur, "look")
            with db_lock:
                db.execute("insert or replace into looks(key, combo, photo_id, items, file, created, seed) values(?,?,?,?,?,?,?)",
                           (f"{pc}|{seed}|{steps}", pc, pid, json.dumps([i["id"] for i in part]), name, time.time(), seed))
                db.commit()
        return latest(c)
    return {"job": worker.submit("tryon", run, priority=3)}


@app.get("/api/looks")
def looks(saved: int = 0):
    return rows("select * from looks where (? = 0 or saved = 1) order by id desc limit 200", saved)


@app.patch("/api/looks/{lid}")
async def save_look(lid: int, request: Request):
    body = await request.json()
    q("update looks set saved=? where id=?", 1 if body.get("saved") else 0, lid)
    return {"ok": True}


@app.delete("/api/looks/{lid}")
def del_look(lid: int):
    r = rows("select file from looks where id=?", lid)
    if r:
        (DATA / "img" / r[0]["file"]).unlink(missing_ok=True)
        q("delete from looks where id=?", lid)
    return {"ok": True}


# ---- suggestions ----------------------------------------------------------------------------
@app.post("/api/suggest")
async def suggest(request: Request):
    body = await request.json()
    occasion = str(body.get("occasion", ""))[:200]
    weather = str(body.get("weather", ""))[:100]
    its = [item_out(r) for r in rows("select * from items")]
    its = [i for i in its if i["tryable"]]
    if len(its) < 2:
        raise HTTPException(400, "Add a few clothes first.")
    by_slot = lambda s: [i["id"] for i in its if i["slot"] == s]

    def desc(i):
        return (f"#{i['id']} {i['name']} ({i['type']}; {', '.join(i['colours'])}; {i['pattern'] or ''}; "
                f"{i['formality'] or ''}; {i['warmth'] or ''}; worn {i['worn']} times)")
    # Two outfit shapes, so the model can't pair a dress with a top (the reason would then talk
    # about a top that isn't in the outfit). outer is optional in both.
    outer = {"enum": by_slot("outer") + [0]}
    why = {"type": "string", "maxLength": 400}
    shapes = []
    if by_slot("dress"):
        shapes.append({"type": "object", "properties": {"why": why, "dress": {"enum": by_slot("dress")}, "outer": outer},
                       "required": ["why", "dress", "outer"], "additionalProperties": False})
    if by_slot("upper") and by_slot("lower"):
        shapes.append({"type": "object", "properties": {"why": why, "upper": {"enum": by_slot("upper")},
                                                        "lower": {"enum": by_slot("lower")}, "outer": outer},
                       "required": ["why", "upper", "lower", "outer"], "additionalProperties": False})
    if not shapes:
        raise HTTPException(400, "Add a dress, or a top and some bottoms, first.")
    want = min(3, len(by_slot("dress")) + len(by_slot("upper")) * len(by_slot("lower")))
    schema = {"type": "object", "properties": {
        "outfits": {"type": "array", "minItems": want, "maxItems": 3, "items": {"anyOf": shapes}}},
        "required": ["outfits"], "additionalProperties": False}
    prompt = ("You are a friendly stylist choosing outfits only from this wardrobe. An outfit is either a dress, or "
              "an upper with a lower; outer (a coat or jacket) is optional, 0 for none. Write each reason as one or two "
              "short, complete sentences in plain British English, written before you pick that outfit's items, then pick exactly the items the reason describes. Mention only the items in that outfit, and never "
              "suggest adding or layering anything else. Give up to three different outfits that suit the occasion "
              "and weather, match colours well, and favour things worn less.\n"
              f"Occasion: {occasion or 'everyday'}\nWeather: {weather or 'unknown'}\nWardrobe:\n" +
              "\n".join(desc(i) for i in its))
    known = {i["id"]: i for i in its}

    def nouns(i):
        """Words a reason would use for this item: its type and the last word of its name ('cardigan')."""
        return {i["type"], i["name"].split()[-1].lower()} - {"other"}

    def mentions_others(why, ids):
        mine = set().union(*(nouns(known[i]) for i in ids))
        why = why.lower()
        return any(re.search(rf"\b{re.escape(n)}s?\b", why)
                   for k, i in known.items() if k not in ids for n in nouns(i) - mine)

    def run(w, j):
        out, seen = [], set()
        for attempt in range(3):  # the model sometimes writes about clothes it didn't pick; ask again
            r = w.chat([{"type": "text", "text": prompt}], schema, temperature=0.6)
            for o in r["outfits"]:
                if o.get("dress"):
                    ids = [o["dress"]]
                elif o.get("upper") and o.get("lower"):
                    ids = [o["lower"], o["upper"]]
                else:
                    continue
                if o.get("outer"):
                    ids.append(o["outer"])
                why = o.get("why", "")
                key = frozenset(ids)
                # never show a reason that talks about clothes that aren't in the outfit
                if key in seen or any(i not in known for i in ids):
                    continue
                if mentions_others(why, ids):
                    print(f"suggest: dropped {ids}, reason names other clothes: {why!r}", file=sys.stderr, flush=True)
                    continue
                seen.add(key)
                out.append({"items": ids, "why": why})
            if len(out) >= want:
                break
        return out[:3]
    return {"job": worker.submit("suggest", run, priority=4)}


# ---- the browser UI (optional, for testing) --------------------------------------------------
if WEB:
    STATIC = ROOT / "static"
    app.mount("/static", StaticFiles(directory=STATIC), name="static")


    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")


    @app.get("/manifest.webmanifest")
    def manifest():
        return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


    @app.get("/sw.js")
    def sw():
        return Response((STATIC / "sw.js").read_text(), media_type="text/javascript",
                        headers={"Service-Worker-Allowed": "/"})
