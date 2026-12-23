"""Server tests that need no GPU, model weights or llama.cpp: the two models are faked.

    cd server && python -m unittest discover -s tests
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVER))
_tmp = tempfile.TemporaryDirectory()
os.environ["FITTINGROOM_DATA"] = _tmp.name

import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import app as srv  # noqa: E402
import gpu  # noqa: E402
from engine.garment import extract  # noqa: E402

TAG = {"name": "Red top", "slot": "upper", "type": "t-shirt", "colours": ["red"], "pattern": "plain",
       "formality": "casual", "warmth": "light", "seasons": ["summer"], "sleeves": "short", "legs": "short"}


class FakeTryOn:
    def __init__(self):
        self.calls = []
        self.during = None  # called in the middle of a render

    def check_person(self, img):
        return {"ok": True, "tips": []}

    def apply(self, person, garment, slot, steps=50, seed=42, progress=None):
        self.calls.append((slot, seed))
        if self.during:
            self.during()
        progress(1.0)
        return person


def fake_load(which):
    srv.worker.resident = which
    srv.worker.tryon = srv.worker.fake if which == "vton" else None


def png(colour=(200, 30, 30), size=(300, 400), mode="RGB"):
    b = io.BytesIO()
    Image.new(mode, size, colour).save(b, "PNG")
    return b.getvalue()


def flat_lay(size=(600, 800)):
    """A red garment on a pale sheet."""
    a = np.full((size[1], size[0], 3), 225, np.uint8)
    a[200:600, 150:450] = (190, 30, 40)
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG")
    return b.getvalue()


class ServerTest(unittest.TestCase):
    def setUp(self):
        w = srv.worker
        w.fake = FakeTryOn()
        w.resident = None
        w._load = fake_load
        w.chat = lambda *a, **k: dict(TAG)
        for t in ("photos", "items", "looks"):
            srv.q(f"delete from {t}")
        srv.fails.clear()
        self.c = TestClient(srv.app, raise_server_exceptions=False)
        tok = self.c.post("/api/login", data={"passcode": srv.PASSCODE}).json()["token"]
        self.c.cookies.clear()
        self.c.headers["Authorization"] = "Bearer " + tok

    # ---- helpers
    def wait(self, jid):
        for _ in range(500):
            j = self.c.get(f"/api/jobs/{jid}").json()
            if j["state"] in ("done", "error"):
                return j
            time.sleep(0.01)
        self.fail("job never ended")

    def photo(self):
        r = self.c.post("/api/photos", files={"file": ("me.png", png())}).json()
        self.wait(r["job"])
        return r["id"]

    def item(self, kind="top", wait=True):
        p = self.c.post("/api/items/preview", files={"file": ("i.png", flat_lay())}).json()
        self.assertTrue(p["ok"], p)
        r = self.c.post("/api/items", data={"kind": kind, "orig": p["orig"], "cut": p["cut"], "white": p["white"]}).json()
        if wait:
            self.wait(r["job"])
        return r["id"]

    def dress(self, pid, items, **kw):
        r = self.c.post("/api/tryon", json={"photo_id": pid, "items": items, **kw}).json()
        return r.get("look") or self.wait(r["job"])

    def latest(self, pid, items):
        return self.c.get(f"/api/looks/latest?photo_id={pid}&items={','.join(map(str, items))}").json()["look"]

    def files(self, prefix=""):
        return {p.name for p in (srv.DATA / "img").iterdir() if p.name.startswith(prefix)}

    # ---- sign-in
    def test_needs_sign_in(self):
        c = TestClient(srv.app)
        self.assertEqual(c.get("/api/items").status_code, 401)
        self.assertEqual(c.get("/img/x.jpg").status_code, 401)
        self.assertEqual(c.get("/api/info").status_code, 200)

    def test_passcode_with_odd_characters_is_just_wrong(self):
        self.assertEqual(self.c.post("/api/login", data={"passcode": "１２３é"}).status_code, 401)

    def test_parallel_guesses_are_limited(self):
        codes = []
        go = threading.Barrier(20)

        def guess():
            go.wait()
            codes.append(TestClient(srv.app).post("/api/login", data={"passcode": "nope"}).status_code)
        ts = [threading.Thread(target=guess) for _ in range(20)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(codes.count(401), 5)

    def test_missing_image_is_not_cached(self):
        r = self.c.get("/img/nothing.jpg")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("immutable", r.headers["cache-control"])

    def test_odd_image_names_are_not_found(self):
        (srv.DATA / "img" / "real.jpg").write_bytes(png())
        self.assertEqual(self.c.get("/img/real.jpg").status_code, 200)
        for name in ("%2e", "%2e%2e", "%2e%2e%2fkey.bin", "real.jpg%00", "x" * 300):
            with self.subTest(name[:20]):
                self.assertEqual(self.c.get("/img/" + name).status_code, 404)

    # ---- bad input gets an answer, not a crash
    def test_bad_bodies(self):
        for path, body in (("/api/tryon", "[]"), ("/api/tryon", "{}"), ("/api/tryon", "nope"),
                           ("/api/tryon", '{"photo_id": 1, "items": ["x"]}'), ("/api/suggest", "[]")):
            r = self.c.post(path, content=body)
            self.assertIn(r.status_code, (400, 404), (path, body))
        iid = self.item()
        for body in ({"name": " "}, {"name": None}, {"slot": "hat"}, {"type": "spaceship"}):
            self.assertEqual(self.c.patch(f"/api/items/{iid}", json=body).status_code, 400, body)

    def test_blank_photo_is_a_problem_not_an_error(self):
        r = self.c.post("/api/items/preview", files={"file": ("i.png", png((230, 230, 230)))})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["ok"])

    def test_tiny_speck_is_a_problem_not_an_error(self):
        a = np.full((900, 700, 3), 230, np.uint8)
        a[450:452, 300:302] = 0
        cut, _, rep = extract(Image.fromarray(a))
        self.assertIsNone(cut)
        self.assertIn("problem", rep)

    def test_transparent_picture_goes_on_white(self):
        f = srv.UploadFile(io.BytesIO(png((0, 0, 0, 0), mode="RGBA")))
        self.assertEqual(srv.load_upload(f).getpixel((5, 5)), (255, 255, 255))

    # ---- clothes
    def test_deleted_item_id_is_not_reused(self):
        pid, a = self.photo(), self.item()
        self.assertEqual(self.dress(pid, [a])["state"], "done")
        self.c.delete(f"/api/items/{a}")
        b = self.item()
        self.assertNotEqual(a, b)
        self.assertIsNone(self.latest(pid, [b]), "a new item shows the deleted item's render")

    def test_moving_an_item_to_another_rail_forgets_its_renders(self):
        pid, a = self.photo(), self.item("jacket")
        self.dress(pid, [a])
        self.assertIsNotNone(self.latest(pid, [a]))
        self.c.patch(f"/api/items/{a}", json={"name": "Same rail", "slot": "outer"})
        self.assertIsNotNone(self.latest(pid, [a]))
        self.c.patch(f"/api/items/{a}", json={"slot": "upper"})
        self.assertIsNone(self.latest(pid, [a]))

    def test_naming_keeps_a_name_typed_meanwhile(self):
        go = threading.Event()
        srv.worker.chat = lambda *a, **k: (go.wait(5), dict(TAG))[1]
        iid = self.item(wait=False)
        self.c.patch(f"/api/items/{iid}", json={"name": "Lucky shirt"})
        go.set()
        for _ in range(500):
            it = self.c.get("/api/items").json()[0]
            if it["tagged"]:
                break
            time.sleep(0.01)
        self.assertEqual((it["name"], it["type"]), ("Lucky shirt", "t-shirt"))

    def test_failed_naming_is_marked_and_can_be_retried(self):
        def broken(*a, **k):
            raise OSError("/secret/path")
        srv.worker.chat = broken
        p = self.c.post("/api/items/preview", files={"file": ("i.png", flat_lay())}).json()
        r = self.c.post("/api/items", data={"kind": "top", "orig": p["orig"], "cut": p["cut"], "white": p["white"]}).json()
        j = self.wait(r["job"])
        self.assertEqual(j["state"], "error")
        self.assertNotIn("/secret", j["error"])
        self.assertEqual(self.c.get("/api/items").json()[0]["tagged"], 2)
        srv.worker.chat = lambda *a, **k: dict(TAG)
        self.wait(self.c.post(f"/api/items/{r['id']}/retag").json()["job"])
        self.assertEqual(self.c.get("/api/items").json()[0]["name"], "Red top")

    def test_missing_language_model_does_not_leave_it_naming_forever(self):
        def load(which):
            raise gpu.JobError("No model.")
        srv.worker._load = load
        self.item()
        self.assertEqual(self.c.get("/api/items").json()[0]["tagged"], 2)

    def test_naming_resumes_after_a_restart(self):
        iid = self.item()
        srv.q("update items set tagged=0, name='New top' where id=?", iid)
        srv.resume()
        for _ in range(500):
            it = self.c.get("/api/items").json()[0]
            if it["tagged"]:
                break
            time.sleep(0.01)
        self.assertEqual(it["name"], "Red top")

    def test_same_preview_cannot_be_added_twice(self):
        p = self.c.post("/api/items/preview", files={"file": ("i.png", flat_lay())}).json()
        d = {"kind": "top", "orig": p["orig"], "cut": p["cut"], "white": p["white"]}
        self.assertEqual(self.c.post("/api/items", data=d).status_code, 200)
        self.assertEqual(self.c.post("/api/items", data=d).status_code, 400)

    def test_unused_previews_are_cleared_but_nothing_else(self):
        self.item()
        self.photo()
        keep = self.files()
        self.c.post("/api/items/preview", files={"file": ("i.png", flat_lay())})
        self.assertEqual(len(self.files() - keep), 3)
        srv.q("update previews set created=created-90000")
        srv.clear_previews()
        self.assertEqual(self.files(), keep)

    # ---- try-on
    def test_render_reuses_the_bottoms(self):
        pid, top, legs = self.photo(), self.item("top"), self.item("trousers")
        self.dress(pid, [legs])
        self.dress(pid, [top, legs])
        self.assertEqual([c[0] for c in srv.worker.fake.calls], ["lower", "upper"])
        self.assertIn("id", self.dress(pid, [top, legs]))  # already rendered: no job

    def test_asking_twice_renders_once(self):
        pid, top = self.photo(), self.item()
        go = threading.Event()
        srv.worker.fake.during = lambda: go.wait(5)
        jobs = [self.c.post("/api/tryon", json={"photo_id": pid, "items": [top]}).json()["job"] for _ in range(2)]
        go.set()
        done = [self.wait(j)["result"]["id"] for j in jobs]
        self.assertEqual(done[0], done[1])
        self.assertEqual(len(srv.worker.fake.calls), 1)

    def test_deleting_a_photo_mid_render_leaves_nothing(self):
        pid, top = self.photo(), self.item()
        srv.worker.fake.during = lambda: self.c.delete(f"/api/photos/{pid}")
        before = self.files("look-")
        j = self.dress(pid, [top])
        self.assertEqual(j["state"], "error")
        self.assertNotIn(_tmp.name, j["error"])
        self.assertEqual(self.c.get("/api/looks").json(), [])
        self.assertEqual(self.files("look-"), before)

    def test_new_version_returns_the_new_one(self):
        pid, top = self.photo(), self.item()
        a = self.dress(pid, [top])["result"]
        b = self.dress(pid, [top], seed=7)["result"]
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(self.latest(pid, [top])["id"], b["id"])

    # ---- suggestions
    def test_big_closet_fits_the_model(self):
        for n in range(200):
            srv.q("insert into items(name, slot, type, colours, seasons, created, worn) values(?,?,?,?,?,?,?)",
                  f"Top {n}" if n else "", "upper" if n % 2 else "lower", "other", "[]", "[]", 0, n)
        seen = {}

        def chat(content, schema, **k):
            seen["prompt"] = content[0]["text"]
            s = schema["properties"]["outfits"]["items"]["anyOf"][0]["properties"]
            return {"outfits": [{"why": "Nice.", "upper": s["upper"]["enum"][0], "lower": s["lower"]["enum"][i], "outer": 0}
                                for i in range(3)]}
        srv.worker.chat = chat
        j = self.wait(self.c.post("/api/suggest", json={}).json()["job"])
        self.assertEqual(len(j["result"]), 3, j)
        self.assertLessEqual(seen["prompt"].count("\n#"), 100)


class FrameTest(unittest.TestCase):
    """engine/tryon.py imports torch and detectron2, so take just the function."""

    @classmethod
    def setUpClass(cls):
        src = (SERVER / "engine" / "tryon.py").read_text()
        ns = {"np": np}
        exec(src[src.index("def frame("):src.index("def crop_padded(")], ns)
        cls.frame = staticmethod(ns["frame"])

    def seg(self, w, h, x0, y0, x1, y1):
        s = np.zeros((h // 4, w // 4), np.uint8)
        s[y0 // 4:y1 // 4, x0 // 4:x1 // 4] = 1
        return s

    def test_three_by_four_is_used_whole(self):
        self.assertEqual(self.frame(900, 1200), (0, 0, 900, 1200))

    def test_tall_photo_keeps_head_and_feet(self):
        x0, y0, x1, y1 = self.frame(900, 1600, self.seg(900, 1600, 200, 60, 700, 1560))
        self.assertLessEqual(y0, 60)
        self.assertGreaterEqual(y1, 1560)
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), 0.75, places=2)

    def test_tall_photo_with_a_small_person_is_cropped_to_them(self):
        x0, y0, x1, y1 = self.frame(900, 1600, self.seg(900, 1600, 300, 700, 600, 1500))
        self.assertEqual((x0, x1, y1 - y0), (0, 900, 1200))
        self.assertTrue(y0 <= 700 and y1 >= 1500)

    def test_wide_photo_follows_the_person(self):
        x0, y0, x1, y1 = self.frame(1600, 1200, self.seg(1600, 1200, 1200, 100, 1560, 1100))
        self.assertTrue(x0 <= 1200 and x1 >= 1560 and x1 <= 1600)
        self.assertEqual((x1 - x0, y0, y1), (900, 0, 1200))

    def test_a_stray_speck_does_not_move_the_box(self):
        s = self.seg(1600, 1200, 1200, 100, 1560, 1100)
        s[10:14, 0:4] = 1
        self.assertGreaterEqual(self.frame(1600, 1200, s)[2], 1560)

    def test_nobody_found(self):
        self.assertEqual(self.frame(1600, 1200, np.zeros((30, 40))), (350, 0, 1250, 1200))


class MigrationTest(unittest.TestCase):
    def test_old_database_keeps_its_rows_and_drops_stale_renders(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.executescript("""
        create table photos(id integer primary key, file text, created real, tips text);
        create table items(id integer primary key, name text, created real);
        create table looks(id integer primary key, key text unique, photo_id integer, items text, file text,
          created real, saved integer default 0, seed integer, combo text);
        insert into photos values(1,'me.jpg',1,'[]');
        insert into items values(1,'jeans',10),(3,'new top',50);
        insert into looks values(1,'k1',1,'[1]','a.jpg',20,1,42,'c1'),(2,'k2',1,'[1, 3]','b.jpg',20,1,42,'c2'),
          (3,'k3',1,'[7]','c.jpg',20,0,42,'c3');
        """)
        for _ in range(2):  # and running it again changes nothing
            srv.stop_id_reuse(db)
        self.assertEqual(db.execute("select id, name from items").fetchall(), [(1, "jeans"), (3, "new top")])
        # look 2 was made with an earlier item 3
        self.assertEqual(db.execute("select combo, items, saved from looks where id=2").fetchone(), (None, "[1]", 1))
        self.assertEqual(db.execute("select combo from looks where id=1").fetchone(), ("c1",))
        self.assertEqual(db.execute("insert into items(name) values('x')").lastrowid, 8)


class WorkerTest(unittest.TestCase):
    def test_dead_language_model_is_started_again(self):
        w = gpu.Worker("none")
        loads = []

        class Proc:
            def __init__(self): self.code = None
            def poll(self): return self.code
            def wait(self, *a): return 0
            def terminate(self): self.code = 0

        def load(which):
            loads.append(which)
            w.llm, w.resident = Proc(), which
        w._load = load

        def run():
            jid = w.submit("tag", lambda w, j: 1)
            while w.job(jid)["state"] not in ("done", "error"):
                time.sleep(0.01)
        run()
        run()
        self.assertEqual(loads, ["llm"])
        w.llm.code = -9
        run()
        self.assertEqual(loads, ["llm", "llm"])

    def test_worker_survives_a_failing_clean_up(self):
        w = gpu.Worker("none")
        w._load = lambda which: setattr(w, "resident", which)
        w.submit("tag", lambda w, j: 1 / 0, failed=lambda: 1 / 0)
        jid = w.submit("check", lambda w, j: 1)
        for _ in range(300):
            if w.job(jid)["state"] == "done":
                return
            time.sleep(0.01)
        self.fail("worker died")

    def test_queue_position_counts_only_jobs_that_run_first(self):
        w = gpu.Worker("none")
        w._load = lambda which: setattr(w, "resident", which)
        go = threading.Event()
        first = w.submit("tryon", lambda w, j: go.wait(5), priority=3)
        while w.job(first)["state"] != "running":
            time.sleep(0.01)
        slow = w.submit("tag", lambda w, j: 1, priority=6)
        fast = w.submit("check", lambda w, j: 1, priority=2)
        self.assertEqual((w.job(fast)["ahead"], w.job(slow)["ahead"]), (1, 2))
        go.set()


if __name__ == "__main__":
    unittest.main()
