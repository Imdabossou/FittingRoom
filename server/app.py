"""FittingRoom server: your clothes, your photos, try-on on your own GPU. Nothing leaves the machine."""
import hashlib
import hmac
import io
import json
import re
import os
import random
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
from gpu import JobError, Worker, image_part

ROOT = Path(__file__).resolve().parent
VERSION = "0.2.1"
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
create table if not exists previews(file text primary key, created real);
""")
for tbl, col, decl in (("items", "sleeves", "text default 'long'"), ("items", "legs", "text default 'full'"),
                       ("looks", "combo", "text")):
    if col not in [r[1] for r in db.execute(f"pragma table_info({tbl})")]:
        db.execute(f"alter table {tbl} add column {col} {decl}")
db.execute("create index if not exists looks_combo on looks(combo, id)")
db.commit()


def stop_id_reuse(db):
    """SQLite hands a deleted row's id to the next new row unless the table says autoincrement. Renders
    are looked up by photo and item ids, so a new top could show up as the deleted one. Rebuilds
    older databases, and forgets the renders that already point at a different item."""
    todo = [t for t in ("photos", "items") if "autoincrement" not in
            db.execute("select sql from sqlite_master where type='table' and name=?", (t,)).fetchone()[0].lower()]
    if not todo:
        return
    looks = [(r[0], r[1], json.loads(r[2] or "[]"), r[3]) for r in db.execute("select id, photo_id, items, created from looks")]
    db.commit()
    db.execute("begin immediate")
    try:
        if "items" in todo:
            made = {r[0]: r[1] or 0 for r in db.execute("select id, created from items")}
            for lid, _, ids, when in looks:
                right = [i for i in ids if made.get(i, 0) <= (when or 0)]
                if right != ids:
                    db.execute("update looks set key=null, combo=null, items=? where id=?", (json.dumps(right), lid))
        for t in todo:
            sql = db.execute("select sql from sqlite_master where type='table' and name=?", (t,)).fetchone()[0]
            top = db.execute(f"select coalesce(max(id), 0) from {t}").fetchone()[0]
            top = max([top] + [i for _, pid, ids, _ in looks for i in (ids if t == "items" else [pid or 0])])
            db.execute(f"alter table {t} rename to {t}_old")
            db.execute(re.sub(r"\bid integer primary key\b", "id integer primary key autoincrement", sql, count=1))
            db.execute(f"insert into {t} select * from {t}_old")
            db.execute(f"drop table {t}_old")
            db.execute("delete from sqlite_sequence where name=?", (t,))
            db.execute("insert into sqlite_sequence(name, seq) values(?,?)", (t, top))
        db.commit()
    except BaseException:
        db.rollback()
        raise


stop_id_reuse(db)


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


def drop_files(names):
    for n in names:
        if n:
            (DATA / "img" / n).unlink(missing_ok=True)


def open_img(name, what="That picture"):
    """An image a queued job needs; it may have been deleted while the job waited."""
    try:
        return Image.open(DATA / "img" / name).convert("RGB")
    except FileNotFoundError:
        raise JobError(f"{what} was deleted.")


Image.MAX_IMAGE_PIXELS = 110_000_000  # Pillow refuses twice this, so 200 MP phone photos still open


def load_upload(f: UploadFile, max_side=2400):
    try:
        img = Image.open(io.BytesIO(f.file.read()))
        img.draft("RGB", (max_side, max_side))  # big JPEGs decode faster at a reduced size
        img = ImageOps.exif_transpose(img)
        if img.has_transparency_data:
            img = img.convert("RGBA")
            img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
        img = img.convert("RGB")
    except Exception:
        raise HTTPException(400, "That file isn't an image this server can read.")
    if min(img.size) < 64:
        raise HTTPException(400, "That picture is too small.")
    img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img


# ---- sign-in: one household passcode --------------------------------------------------------
PASS_FILE = DATA / "passcode.txt"
if not PASS_FILE.exists() or not PASS_FILE.read_text().strip():  # never run with an empty passcode
    PASS_FILE.write_text(f"{secrets.randbelow(10**6):06d}\n")
    os.chmod(PASS_FILE, 0o600)
PASSCODE = PASS_FILE.read_text().strip()
KEY_FILE = DATA / "key.bin"
if not KEY_FILE.exists():
    KEY_FILE.write_bytes(secrets.token_bytes(32))
    os.chmod(KEY_FILE, 0o600)
# tokens are signed with the passcode mixed in, so changing the passcode signs every device out
KEY = hmac.new(KEY_FILE.read_bytes(), PASSCODE.encode(), hashlib.sha256).digest()
fails = {}
fails_lock = threading.Lock()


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


MAX_UPLOAD = 64 * 1024 * 1024


@app.middleware("http")
async def guard(request: Request, call_next):
    p = request.url.path
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > (10_000 if p == "/api/login" else MAX_UPLOAD):
        return JSONResponse({"error": "That file is too big."}, 413)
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
        resp.headers["Cache-Control"] = ("private, max-age=31536000, immutable" if p.startswith("/img/") and resp.status_code in (200, 206, 304)
                                         else "private, no-store")
    return resp


@app.post("/api/login")
def login(request: Request, passcode: str = Form(...)):
    ip = request.client.host if request.client else "?"
    with fails_lock:  # or a burst of parallel guesses would all count as the first one
        n, t = fails.get(ip, (0, 0))
        if n >= 5 and time.time() - t < 300:
            raise HTTPException(429, "Too many tries. Wait five minutes.")
        if not hmac.compare_digest(passcode.strip().encode(), PASSCODE.encode()):
            fails[ip] = (n + 1, time.time())
            raise HTTPException(401, "Wrong passcode.")
        fails.pop(ip, None)
    # the phone app keeps the token itself (sent as a Bearer header); the browser gets a cookie
    r = JSONResponse({"ok": True, "token": token(365)})
    r.set_cookie("wt", token(), max_age=90 * 86400, httponly=True, samesite="strict",
                 secure=request.url.scheme == "https")
    return r


async def json_body(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected a JSON object.")
    return body


def number(v, what):
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(400, f"Bad {what}.")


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
    try:
        found = p.is_file()
    except (OSError, ValueError):  # a name no file can have, such as one that's too long
        found = False
    if not found:
        raise HTTPException(404)
    return FileResponse(p)


# ---- jobs -----------------------------------------------------------------------------------
@app.get("/api/jobs/{jid}")
def job(jid: str):
    j = worker.job(jid)
    if not j:
        raise HTTPException(404, "That job has gone.")
    return j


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
    with db_lock:  # one step, so a render finishing right now can't slip a look in between
        files = [r["file"] for sql in ("select file from looks where photo_id=?", "select file from photos where id=?")
                 for r in db.execute(sql, (pid,))]
        db.execute("delete from looks where photo_id=?", (pid,))
        db.execute("delete from photos where id=?", (pid,))
        db.commit()
    drop_files(files)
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
    "colours": {"type": "array", "items": {"type": "string", "maxLength": 20}, "minItems": 1, "maxItems": 3},
    "pattern": {"enum": ["plain", "striped", "checked", "floral", "graphic", "logo", "textured", "other"]},
    "formality": {"enum": ["lounge", "casual", "smart casual", "smart", "formal", "sport"]},
    "warmth": {"enum": ["light", "medium", "warm"]},
    "seasons": {"type": "array", "items": {"enum": ["spring", "summer", "autumn", "winter"]}, "maxItems": 4},
    "sleeves": {"enum": SLEEVES}, "legs": {"enum": LEGS}},
    "required": ["name", "slot", "type", "colours", "pattern", "formality", "warmth", "seasons", "sleeves", "legs"]}


def tag_job(iid, hint):
    """Has the language model name and describe an item. items.tagged: 0 waiting, 1 done, 2 failed."""
    r = rows("select name, file_white from items where id=?", iid)[0]

    def run(w, j):
        white = open_img(r["file_white"], "That item")
        t = w.chat([image_part(white), {"type": "text", "text":
            "Describe this clothing item for a wardrobe catalogue. name: a short plain name such as "
            "'Grey striped cardigan', no brand names. slot: upper = tops, shirts, knitwear; outer = coats and "
            "jackets; lower = trousers, jeans, shorts, skirts; dress = dresses and jumpsuits. colours: the main "
            f"colours in plain words, most prominent first. sleeves: none for vests, tank tops and strappy "
            "dresses; short ends above the elbow; three-quarter ends between elbow and wrist; long reaches the "
            "wrist. Use none for trousers, shorts and skirts. legs: how far down the leg it reaches, for "
            "bottoms and dresses: short = above mid-thigh (shorts, mini skirts), knee, calf (midi), full = ankle. "
            f"Use short for tops. The owner said it is: {hint}."}], TAG_SCHEMA)
        cur = rows("select name, slot from items where id=?", iid)
        if not cur:
            return t
        if cur[0]["name"] != r["name"] or not t["name"].strip():  # keep a name typed while this was waiting
            t["name"] = cur[0]["name"]
        q("update items set name=?, slot=?, type=?, colours=?, pattern=?, formality=?, warmth=?, seasons=?, "
          "sleeves=?, legs=?, tagged=1 where id=?",
          t["name"].strip()[:40], cur[0]["slot"] or t["slot"], t["type"], json.dumps(t["colours"][:3]), t["pattern"],
          t["formality"], t["warmth"], json.dumps(sorted(set(t["seasons"]))), t["sleeves"], t["legs"], iid)
        return t
    return worker.submit("tag", run, priority=6,
                         failed=lambda: q("update items set tagged=2 where id=? and tagged=0", iid))


KIND_SLOT = {"top": "upper", "jacket": "outer", "trousers": "lower", "shorts": "lower", "skirt": "lower",
             "dress": "dress", "shoes": "shoes", "other": "accessory"}


def hint_for(r):
    """What to tell the model an item is: its type if known, else the kind picked when it was added."""
    return r["type"] if r["type"] not in (None, "other") else next(k for k, s in KIND_SLOT.items() if s == r["slot"])


def resume():
    """At start-up: name the clothes that were still waiting when the server last stopped."""
    clear_previews()
    for r in rows("select * from items where tagged=0"):
        tag_job(r["id"], hint_for(r))


PREVIEW_KEEP = 86400


def clear_previews():
    """Delete cut-outs nobody added to the closet (retakes, cancelled ones) after a day."""
    with db_lock:  # taken in one step, so nothing being added right now is deleted
        old = [r["file"] for r in db.execute("delete from previews where created < ? returning file",
                                             (time.time() - PREVIEW_KEEP,)).fetchall()]
        db.commit()
    drop_files(old)


def save_item_imgs(orig, cut, white):
    """Saved as previews: add_item claims them, clear_previews deletes them otherwise."""
    cut = cut.copy()
    cut.thumbnail((1024, 1024), Image.LANCZOS)  # only ever shown on a phone; try-on uses the white one
    names = save_img(orig, "orig"), save_img(cut, "cut", "PNG"), save_img(white, "item")
    for n in names:
        q("insert into previews(file, created) values(?,?)", n, time.time())
    return names


@app.post("/api/items/preview")
def item_preview(file: UploadFile = File(...), guide: str = Form("")):
    """Cut the item out and say if the photo is good enough. Nothing is saved yet."""
    im = load_upload(file, 3000)
    g = None
    if guide:
        try:
            g = tuple(float(v) for v in guide.split(","))
            if len(g) != 4 or not (0 <= g[0] < g[2] <= 1 and 0 <= g[1] < g[3] <= 1):
                raise ValueError
        except ValueError:
            raise HTTPException(400, "Bad outline box.")
    cut, white, rep = extract(im, g)
    if cut is None:
        return {"ok": False, "problem": rep.get("problem")}
    clear_previews()
    o, c, wt = save_item_imgs(im, cut, white)
    return {"ok": rep["ok"], "problem": rep.get("problem"), "orig": o, "cut": c, "white": wt}


@app.post("/api/items")
def add_item(kind: str = Form(...), orig: str = Form(...), cut: str = Form(...), white: str = Form(...)):
    names = (orig, cut, white)
    with db_lock:  # claim the previews, so the same photo can't be added twice
        got = db.execute("delete from previews where file in (?,?,?)", names).rowcount
        if got != 3:
            db.rollback()
            raise HTTPException(400, "That photo was already added, or is too old. Take it again.")
        db.commit()
    slot = KIND_SLOT.get(kind, "accessory")
    iid = q("insert into items(name, slot, type, colours, seasons, file_cut, file_white, file_orig, created) "
            "values(?,?,?,?,?,?,?,?,?)", f"New {kind}", slot, kind if kind in TYPES else "other", "[]", "[]",
            cut, white, orig, time.time()).lastrowid
    jid = tag_job(iid, kind)
    return {"id": iid, "job": jid}


@app.post("/api/items/catalogue")
def add_catalogue_item(kind: str = Form(...), file: UploadFile = File(...)):
    """A shop's product photo (plain background) can skip the floor photo."""
    im = load_upload(file)
    cut, white, rep = extract(im, None)
    if cut is None:
        white = im
        cut = im.convert("RGBA")
    o, c, wt = save_item_imgs(im, cut, white)
    return add_item(kind, o, c, wt)


@app.patch("/api/items/{iid}")
async def edit_item(iid: int, request: Request):
    body = await json_body(request)
    sets, args = [], []
    for k in ("name", "slot", "type", "pattern", "formality", "warmth", "sleeves", "legs"):
        if k in body:
            v = body[k].strip() if isinstance(body[k], str) else ""
            if not v or v not in {"slot": SLOTS, "type": TYPES, "sleeves": SLEEVES, "legs": LEGS}.get(k, [v]):
                raise HTTPException(400, f"Unknown {k}." if v else f"Bad {k}.")
            sets.append(f"{k}=?"); args.append(v[:60])
    for k in ("colours", "seasons"):
        if k in body and isinstance(body[k], list):
            sets.append(f"{k}=?"); args.append(json.dumps([str(v)[:20] for v in body[k]][:4]))
    if body.get("worn"):
        sets.append("worn=worn+1"); sets.append("last_worn=?"); args.append(time.time())
    was = rows("select slot from items where id=?", iid)
    if not was:
        raise HTTPException(404, "That item was deleted.")
    if sets:
        q(f"update items set {', '.join(sets)} where id=?", *args, iid)
    if body.get("slot", was[0]["slot"]).strip() != was[0]["slot"]:
        forget_renders(iid)  # it goes on differently from now on
    return item_out(rows("select * from items where id=?", iid)[0])


def forget_renders(iid):
    """Keep the looks, but stop offering them as this item's current render."""
    with db_lock:
        for r in db.execute("select id, items from looks where combo is not null").fetchall():
            if iid in json.loads(r["items"] or "[]"):
                db.execute("update looks set key=null, combo=null where id=?", (r["id"],))
        db.commit()


@app.delete("/api/items/{iid}")
def del_item(iid: int):
    r = rows("select * from items where id=?", iid)
    if r:
        q("delete from items where id=?", iid)
        drop_files(r[0][k] for k in ("file_cut", "file_white", "file_orig"))
        forget_renders(iid)
    return {"ok": True}


@app.post("/api/items/{iid}/retag")
def retag(iid: int):
    r = rows("select * from items where id=?", iid)
    if not r:
        raise HTTPException(404, "That item was deleted.")
    q("update items set tagged=0 where id=?", iid)
    return {"job": tag_job(iid, hint_for(r[0]))}


# ---- try-on ---------------------------------------------------------------------------------
ORDER = {"lower": 0, "dress": 0, "upper": 1, "outer": 2}


RENDER = "v7"  # bump when masking or the model changes, so old renders are not served as current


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
    if not isinstance(item_ids, list):
        raise HTTPException(400, "Bad items.")
    ids = [number(i, "item") for i in item_ids][:6]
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


def add_look(pid, part, img, seed, steps):
    """Store a finished render. Things may have changed while it was made: a deleted photo must leave
    nothing behind, and a deleted or moved item's render must not count as current."""
    name, c = save_img(img, "look"), combo(pid, part)
    ids = [i["id"] for i in part]
    with db_lock:
        gone = not db.execute("select 1 from photos where id=?", (pid,)).fetchone()
        if not gone:
            slots = dict(db.execute(f"select id, slot from items where id in ({','.join('?' * len(ids))})", ids).fetchall())
            current = all(slots.get(i["id"]) == i["slot"] for i in part)
            key = f"{c}|{seed}|{steps}" if current else None
            old = db.execute("select * from looks where key=?", (key,)).fetchone()
            if not old:
                lid = db.execute("insert into looks(key, combo, photo_id, items, file, created, seed) values(?,?,?,?,?,?,?)",
                                 (key, c if current else None, pid, json.dumps(ids), name, time.time(), seed)).lastrowid
                db.commit()
                return dict(db.execute("select * from looks where id=?", (lid,)).fetchone())
    drop_files([name])
    if gone:
        raise JobError("That photo was deleted.")
    return dict(old)


@app.post("/api/tryon")
async def tryon(request: Request):
    """Without a seed: show the newest render of this outfit, or make one. With a seed: a new version."""
    body = await json_body(request)
    pid = number(body.get("photo_id"), "photo")
    ph, its = outfit(pid, body.get("items") or [])
    steps = max(10, min(50, number(body.get("steps", 50), "steps")))
    c = combo(pid, its)
    if body.get("seed") is None:
        have = latest(c)
        if have:
            return {"look": have}
        seed = 42
    else:
        seed = number(body["seed"], "seed") % 2**32
        have = rows("select * from looks where key=?", f"{c}|{seed}|{steps}")
        if have:
            return {"look": have[0]}

    def run(w, j):
        if body.get("seed") is None:
            have = latest(c)  # someone else may have asked for the same outfit while this waited
            if have:
                return have
        # reuse the newest render of the longest finished part: changing only the top re-renders only the top
        start, base = 0, ph["file"]
        for k in range(len(its) - 1, 0, -1):
            pre = latest(combo(pid, its[:k]))
            if pre:
                start, base = k, pre["file"]
                break
        cur = open_img(base, "That photo")
        todo = its[start:]
        for n, it in enumerate(todo):
            j["stage"] = f"Putting on {it['name']}" + (f" ({n + 1} of {len(todo)})" if len(todo) > 1 else "")
            garment = open_img(it["file_white"], it["name"])
            cur = w.tryon.apply(cur, garment, TRYABLE[it["slot"]], steps=steps, seed=seed,
                                progress=lambda f, n=n: j.__setitem__("progress", (n + f) / len(todo)))
            look = add_look(pid, its[:start + n + 1], cur, seed, steps)
        return look
    return {"job": worker.submit("tryon", run, priority=3)}


@app.get("/api/looks")
def looks(saved: int = 0):
    return rows("select * from looks where (? = 0 or saved = 1) order by id desc limit 200", saved)


@app.patch("/api/looks/{lid}")
async def save_look(lid: int, request: Request):
    body = await json_body(request)
    q("update looks set saved=? where id=?", 1 if body.get("saved") else 0, lid)
    return {"ok": True}


@app.delete("/api/looks/{lid}")
def del_look(lid: int):
    r = rows("select file from looks where id=?", lid)
    if r:
        q("delete from looks where id=?", lid)
        drop_files([r[0]["file"]])
    return {"ok": True}


# ---- suggestions ----------------------------------------------------------------------------
@app.post("/api/suggest")
async def suggest(request: Request):
    body = await json_body(request)
    occasion = str(body.get("occasion", ""))[:200]
    weather = str(body.get("weather", ""))[:100]
    its = [item_out(r) for r in rows("select * from items")]
    its = [i for i in its if i["tryable"]]
    if len(its) < 2:
        raise HTTPException(400, "Add a few clothes first.")
    # the model reads the whole list, and only so much fits: from a big closet, offer the 25 least
    # worn of each kind, mixing up ties so the same ones aren't left out every time
    random.shuffle(its)
    its.sort(key=lambda i: i["worn"])
    its = [i for s in TRYABLE for i in [i for i in its if i["slot"] == s][:25]]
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
        return {i["type"] or "", (i["name"] or "").lower().split(" ")[-1]} - {"other", ""}

    def mentions_others(why, ids):
        mine = set().union(*(nouns(known[i]) for i in ids))
        why = why.lower()
        return any(re.search(rf"\b{re.escape(n)}s?\b", why)
                   for k, i in known.items() if k not in ids for n in nouns(i) - mine)

    def run(w, j):
        out, seen = [], set()
        for attempt in range(3):  # the model sometimes writes about clothes it didn't pick; ask again
            r = w.chat([{"type": "text", "text": prompt}], schema, temperature=0.6, max_tokens=1500)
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
