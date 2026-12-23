"""One GPU, one worker. The try-on model and the language model don't fit in 8 GB together,
so the worker keeps whichever the next job needs and swaps when it must."""
import atexit
import base64
import gc
import io
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.request

LLM_PORT = int(os.environ.get("FITTINGROOM_LLM_PORT", "38711"))


class JobError(Exception):
    """A job failure whose message is meant for the person using the app."""


def _die_with_parent():
    """Linux: have the kernel stop llama-server if this server dies, even on a hard kill, so the
    language model never stays loaded on the GPU after FittingRoom has stopped. SIGKILL, because
    llama-server catches SIGTERM for a graceful stop that doesn't always finish."""
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG


IDLE_UNLOAD = 600  # seconds before an idle model is let go, to free VRAM and power


class Worker:
    def __init__(self, models_dir, llama_device=os.environ.get("FITTINGROOM_LLM_DEVICE") or None):
        self.models = models_dir
        self.llama_device = llama_device
        self.q = queue.PriorityQueue()
        self.jobs = {}
        self.order = {}  # job id -> place in the queue, while it waits
        self.resident = None  # "vton" | "llm" | None
        self.tryon = None
        self.llm = None
        self.last_used = time.time()
        self._seq = 0
        self._lock = threading.Lock()
        atexit.register(self._stop_llm)
        threading.Thread(target=self._run, daemon=True).start()

    # ---- queue ------------------------------------------------------------------------------
    def submit(self, kind, fn, priority=5, failed=None):
        """failed() runs if the job doesn't finish, also when its model couldn't be loaded."""
        with self._lock:
            self._seq += 1
            jid = f"j{int(time.time())}{self._seq}"
            self.jobs[jid] = {"id": jid, "kind": kind, "state": "queued", "progress": 0.0, "stage": "Waiting"}
            self.order[jid] = (priority, self._seq)
            self.q.put((priority, self._seq, jid, kind, fn, failed))
        return jid

    def job(self, jid):
        """A copy of the job's state, with how many jobs run before it while it waits."""
        with self._lock:
            j = self.jobs.get(jid)
            if not j:
                return None
            j = dict(j)
            if j["state"] == "queued":
                j["ahead"] = (sum(1 for o in self.order.values() if o < self.order[jid])
                              + sum(1 for o in self.jobs.values() if o["state"] == "running"))
            return j

    def _run(self):
        while True:
            try:
                _, _, jid, kind, fn, failed = self.q.get(timeout=30)
            except queue.Empty:
                if (self.resident or self.llm or self.tryon) and time.time() - self.last_used > IDLE_UNLOAD:
                    self._unload()
                continue
            with self._lock:
                j = self.jobs[jid]
                self.order.pop(jid)
                j["state"] = "running"
            out_of_memory = False
            try:
                need = "llm" if kind in ("tag", "suggest") else "vton"
                if self.resident != need or need == "llm" and self.llm and self.llm.poll() is not None:
                    j["stage"] = "Loading the model"
                    self._load(need)
                j["stage"] = "Working"
                j["result"] = fn(self, j)
                j["progress"] = 1.0
                j["state"] = "done"
            except Exception as e:  # keep the worker alive whatever a job does
                traceback.print_exc()
                self._safely(failed)
                out_of_memory = type(e).__name__ == "OutOfMemoryError"
                j["error"] = (str(e) if isinstance(e, JobError) else
                              "The server's GPU ran out of memory. Close other programs using it and try again." if out_of_memory
                              else "Something went wrong on the server. Its log has the details.")
                j["state"] = "error"
            if out_of_memory:
                self._safely(self._unload)
            self.last_used = time.time()
            # forget old finished jobs
            with self._lock:
                if len(self.jobs) > 300:
                    for k in [k for k, v in self.jobs.items() if v["state"] in ("done", "error")][:100]:
                        self.jobs.pop(k, None)

    @staticmethod
    def _safely(fn):
        """Clean-up after a failed job: if that fails too, the worker thread must still go on."""
        try:
            if fn:
                fn()
        except Exception:
            traceback.print_exc()

    # ---- models -----------------------------------------------------------------------------
    def _stop_llm(self):
        if self.llm and self.llm.poll() is None:
            self.llm.terminate()
            try:
                self.llm.wait(15)
            except subprocess.TimeoutExpired:
                self.llm.kill()
                self.llm.wait()
        self.llm = None

    def _unload(self):
        self._stop_llm()
        self.tryon = None
        if "torch" in sys.modules:  # also clears up after a try-on model that failed halfway through loading
            gc.collect()
            sys.modules["torch"].cuda.empty_cache()
        self.resident = None

    def _load(self, which):
        self._unload()
        if which == "vton":
            from engine.tryon import TryOn
            self.tryon = TryOn(self.models)
        else:
            m = self.models
            if not shutil.which("llama-server"):
                raise JobError("The server can't find llama-server, so it can't name clothes or suggest outfits.")
            self.llm = subprocess.Popen(
                ["llama-server", "-m", f"{m}/qwen.gguf", "--mmproj", f"{m}/mmproj-Qwen3.5-9B-BF16.gguf",
                 *(["--device", self.llama_device] if self.llama_device else []), "-ngl", "99", "--fit", "off", "-c", "8192", "-np", "1",
                 "-fa", "on", "--jinja", "--no-webui", "--host", "127.0.0.1", "--port", str(LLM_PORT),
                 "--reasoning-budget", "0"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                preexec_fn=_die_with_parent if sys.platform.startswith("linux") else None)
            for _ in range(120):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{LLM_PORT}/health", timeout=1)
                    break
                except Exception:
                    if self.llm.poll() is not None:
                        raise JobError("The language model failed to start.")
                    time.sleep(0.5)
            else:
                raise JobError("The language model took too long to start.")
        self.resident = which

    def chat(self, content, schema, temperature=0.2, max_tokens=600):
        body = {"messages": [{"role": "user", "content": content}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
                "temperature": temperature, "max_tokens": max_tokens, "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(f"http://127.0.0.1:{LLM_PORT}/v1/chat/completions",
                                     json.dumps(body).encode(), {"Content-Type": "application/json"})
        r = json.load(urllib.request.urlopen(req, timeout=180))
        return json.loads(r["choices"][0]["message"]["content"])


def image_part(img, max_side=768):
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=88)
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}
