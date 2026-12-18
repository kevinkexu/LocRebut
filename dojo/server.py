"""LocRebut web demo: static page plus JSON endpoints.  python server.py --port 8501
env: RD_RETR_URL (retrieval service), DOJO_ENV (API keys for the built-in presets), RD_PRESETS (presets.json),
     RD_TOKEN (if set, the page needs ?k=<token> once; a cookie keeps the browser in), RD_BASE_URL / RD_API_KEY (one OpenAI-compatible endpoint whose /models fill the picker), RD_ALLOW_CUSTOM=0 (disable custom endpoints),
     RD_PUBLIC=1 (anyone may open the page and runs on their own API key; only a visitor with the link's key uses the server's keys), RD_CUSTOM_HOSTS (hosts a custom endpoint may use)"""
import os, sys, json, argparse, traceback, hashlib, hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(__file__))
import pipeline as P
import models as M
import budget
import simulate as S
from examples import EXAMPLES

REG = M.Registry()
_DIST = os.path.join(os.path.dirname(__file__), "..", "web", "dist")
WEB = os.environ.get("RD_WEB") or _DIST   # the built front end, committed in web/dist
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".woff2": "font/woff2", ".ico": "image/x-icon"}

TOKEN = os.environ.get("RD_TOKEN", "")
TOKEN_SHA = os.environ.get("RD_TOKEN_SHA256", "")   # a deployment can hold only the hash of the link's key
NO_KEY = "<!doctype html><meta charset=utf-8><title>LocRebut</title><p style='font:16px system-ui;margin:3rem'>Please open the full link you were given, including the part after ?k=.</p>".encode()

def _ok(v):
    if not v: return False
    if TOKEN and hmac.compare_digest(v.encode(), TOKEN.encode()): return True
    return bool(TOKEN_SHA) and hmac.compare_digest(hashlib.sha256(v.encode()).hexdigest(), TOKEN_SHA)

PUBLIC = os.environ.get("RD_PUBLIC") == "1"
MAX_BODY = 2_000_000
MAX_PDF = 20_000_000          # bytes
MAX_PAGES = 60
PARSE_TIMEOUT = 90            # seconds for the pypdf fallback (MinerU has its own)
UP_WINDOW, UP_MAX = 600, 12   # uploads per client per 10 minutes
_UP, _UP_LOCK = {}, __import__("threading").Lock()
_PARSE_SLOTS = __import__("threading").BoundedSemaphore(2)

class Reject(ValueError): pass

def check_pdf(data):
    """Only well-formed, unencrypted PDFs of at most MAX_PAGES pages. Raises Reject with a message for the page."""
    if data[:5] != b"%PDF-": raise Reject("This file is not a PDF. Upload the paper as a PDF file.")
    if b"%%EOF" not in data[-2048:]: raise Reject("This PDF looks truncated or damaged. Export it again and retry.")
    import io
    from pypdf import PdfReader
    try: r = PdfReader(io.BytesIO(data), strict=False)
    except Exception: raise Reject("This PDF could not be read. Export it again and retry.")
    if r.is_encrypted: raise Reject("This PDF is password-protected. Upload an unprotected copy.")
    try: n = len(r.pages)
    except Exception: raise Reject("This PDF could not be read. Export it again and retry.")
    if n == 0: raise Reject("This PDF has no pages.")
    if n > MAX_PAGES: raise Reject(f"This PDF has {n} pages. The limit is {MAX_PAGES}; upload the paper without long supplementary material.")

def rate_ok(client):
    import time
    now = time.time()
    with _UP_LOCK:
        q = [t for t in _UP.get(client, []) if now - t < UP_WINDOW]
        if len(q) >= UP_MAX: _UP[client] = q; return False
        q.append(now); _UP[client] = q
        if len(_UP) > 5000: _UP.clear()
    return True

def parse_limited(data):
    """parse_pdf with at most two parses at a time and a time limit."""
    import concurrent.futures as cf
    if not _PARSE_SLOTS.acquire(timeout=30): raise Reject("The server is busy reading other papers. Retry in a minute.")
    ex = cf.ThreadPoolExecutor(1)
    try: return ex.submit(parse_pdf, data).result(timeout=PARSE_TIMEOUT if not MINERU else 1900)
    except cf.TimeoutError: raise Reject("Reading this PDF took too long. Try a smaller file.")
    finally: ex.shutdown(wait=False); _PARSE_SLOTS.release()
MINERU = os.environ.get("RD_MINERU", "")   # path of `mineru-kit`; set on the local full version, empty on the CPU Space (pypdf fallback)
_MS, _MS_LOCK = {}, __import__("threading").Lock()   # manuscript_id -> Manuscript, parsed once per upload, kept in memory only
PDF_DIR = os.environ.get("RD_SAMPLES_PDF", os.path.join(os.path.dirname(__file__), "..", "assets", "samples_pdf"))   # original PDFs of the built-in examples
MS_DIR = os.environ.get("RD_SAMPLES_MS", os.path.join(os.path.dirname(__file__), "..", "assets", "samples_ms"))   # pre-parsed MinerU samples

def parse_pdf(data):
    """PDF bytes -> (Manuscript, parser). MinerU when RD_MINERU is set, else plain text from pypdf (the page says which)."""
    from manuscript import Manuscript
    if MINERU:
        import tempfile, subprocess, glob
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "in")); open(os.path.join(d, "in", "paper.pdf"), "wb").write(data)
            subprocess.run([MINERU, "parse", os.path.join(d, "in"), "-o", os.path.join(d, "out"), "--format", "zip"], check=True, timeout=1800,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            z = glob.glob(os.path.join(d, "out", "*.zip"))[0]
            return Manuscript.from_mineru(z), "mineru"
    return Manuscript.from_pdf_text(data), "pypdf"

def ms_summary(mid, ms):
    kinds = {}
    for (k, _l) in ms.anchors: kinds[k] = kinds.get(k, 0) + 1
    return dict(manuscript_id=mid, title=ms.title, parser=ms.source, chunks=len(ms.chunks), anchors=kinds, outline=ms.outline(30))

def sample_ms(mid):
    """Pre-parsed MinerU samples shipped with the demo: assets/samples_ms/<id>.json (Manuscript.to_json)."""
    from manuscript import Manuscript
    f = os.path.join(MS_DIR, os.path.basename(mid) + ".json")
    return Manuscript.from_json(json.load(open(f, encoding="utf-8"))) if os.path.isfile(f) else None

def get_ms(mid):
    with _MS_LOCK: ms = _MS.get(mid)
    if ms is None and mid and mid.startswith("sample:"): ms = sample_ms(mid[7:])
    return ms

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _authed(self):
        """Whether to serve the request. self.trusted: whether it may use the server's own keys."""
        self.trusted = False
        if not (TOKEN or TOKEN_SHA): self.trusted = not PUBLIC; return True
        if any(_ok(c.strip()[5:]) for c in (self.headers.get("Cookie") or "").split(";") if c.strip().startswith("rd_k=")): self.trusted = True; return True
        if self.command == "GET":
            k = next((q[2:] for q in (self.path.split("?", 1) + [""])[1].split("&") if q.startswith("k=")), "")
            if _ok(k):
                self.send_response(302); self.send_header("Set-Cookie", "rd_k=" + k + "; Path=/; Max-Age=2592000; SameSite=Lax; HttpOnly"); self.send_header("Location", "/"); self.end_headers(); return False
            if not PUBLIC and self.path.split("?")[0] == "/":   # a plain page, so the host still sees a healthy server
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(NO_KEY))); self.end_headers(); self.wfile.write(NO_KEY); return False
        if PUBLIC: return True
        self._json(403, {"error": "forbidden"}); return False
    def _model(self, spec):
        backend, label = REG.resolve(spec, own=not self.trusted)
        if backend == "deepseek": budget.check()   # the server's key; a visitor's own key is not counted
        return backend, label
    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        if not 0 <= n <= MAX_BODY: raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")
    def do_GET(self):
        if not self._authed(): return
        path = self.path.split("?")[0]
        if path == "/api/config": return self._json(200, dict(modes=S.modes(), examples=EXAMPLES, allow_custom=M.ALLOW_CUSTOM, parser="mineru" if MINERU else "pypdf"))
        if path.startswith("/api/sample_ms/"):
            ms = sample_ms(path.rsplit("/", 1)[1])
            return self._json(200, ms_summary("sample:" + path.rsplit("/", 1)[1], ms)) if ms else self._json(404, {"error": "no such sample"})
        if path.startswith("/api/sample_pdf/"):   # the original PDF of a built-in example, for the paper reader
            import urllib.parse
            f = os.path.join(PDF_DIR, os.path.basename(urllib.parse.unquote(path.split("/api/sample_pdf/", 1)[1])) + ".pdf")
            if not os.path.isfile(f): return self._json(404, {"error": "no such pdf"})
            b = open(f, "rb").read()
            self.send_response(200); self.send_header("Content-Type", "application/pdf"); self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "public, max-age=3600"); self.end_headers(); self.wfile.write(b); return
        if path.startswith("/api/ms_blocks/"):   # the parsed paper, block by block, for the paper reader
            import urllib.parse
            ms = get_ms(urllib.parse.unquote(path.split("/api/ms_blocks/", 1)[1]))
            if not ms: return self._json(404, {"error": "no such manuscript"})
            return self._json(200, dict(title=ms.title, parser=ms.source, blocks=[dict(i=i, kind=c["kind"], page=c["page"], section=c["section"], anchors=[list(a) for a in c["anchors"]], text=c["text"][:4000]) for i, c in enumerate(ms.chunks[:1500])]))
        if path == "/api/status": return self._json(200, dict(REG.status(own=not self.trusted), need_key=not self.trusted, hosts=M.HOSTS, budget=budget.status() if self.trusted else None))
        if path == "/api/modules":
            import registry; return self._json(200, dict(registry.describe(), simulators=dict(active=S.default(), available=S.describe(), modes=S.modes())))
        if path == "/api/thread":
            uid = (self.path.split("uid=", 1) + [""])[1].split("&")[0]
            try:
                import thread as T, urllib.parse
                return self._json(200, T.thread(urllib.parse.unquote(uid)))
            except Exception as e: return self._json(404, {"error": str(e)[:200]})
        f = os.path.join(WEB, "index.html" if path == "/" else path.lstrip("/"))
        if not os.path.abspath(f).startswith(os.path.abspath(WEB)) or not os.path.isfile(f): return self._json(404, {"error": "not found"})
        b = open(f, "rb").read(); self.send_response(200); self.send_header("Content-Type", MIME.get(os.path.splitext(f)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        if not self._authed(): return
        if self.path == "/api/manuscript":   # raw PDF bytes in the body; kept in memory only, never written under a user-given name
            try:
                try: n = int(self.headers.get("Content-Length") or 0)
                except ValueError: n = 0
                if n <= 0: raise Reject("The upload was empty.")
                if n > MAX_PDF: self.close_connection = True; raise Reject(f"This PDF is larger than {MAX_PDF // 1_000_000} MB.")   # not read at all
                data = self.rfile.read(n)   # at most MAX_PDF bytes, read before any answer so the client sees the message
                if len(data) != n: raise Reject("The upload was cut off. Retry.")
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype != "application/pdf": raise Reject("Only PDF files can be uploaded.")
                client = (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()
                if not rate_ok(client): raise Reject("Too many uploads in a short time. Wait a few minutes and retry.")
                check_pdf(data)
                mid = hashlib.sha256(data).hexdigest()[:24]
                with _MS_LOCK: ms = _MS.get(mid)
                if ms is None:
                    ms, _ = parse_limited(data)
                    if not ms.chunks: raise Reject("No text could be read from this PDF. Scanned PDFs without a text layer are not supported.")
                    with _MS_LOCK:
                        _MS[mid] = ms
                        while len(_MS) > 200: _MS.pop(next(iter(_MS)))
                return self._json(200, ms_summary(mid, ms))
            except Reject as e: return self._json(400, {"error": str(e)[:300]})
            except Exception: return self._json(400, {"error": "This PDF could not be read. Export it again and retry."})
        try: d = self._body()
        except Exception as e: return self._json(400, {"error": repr(e)})
        if self.path == "/api/models":      # list the models behind a custom endpoint
            try: return self._json(200, dict(models=M.probe(d)))
            except Exception as e: return self._json(200, dict(models=[], error=M.friendly(e)))
        if self.path == "/api/test":
            try:
                backend, label = self._model(d); return self._json(200, M.test(backend))
            except Exception as e: return self._json(200, dict(ok=False, error=M.friendly(e)))
        if self.path == "/api/title":       # sidebar name of a chat
            try:
                import title as TI
                backend, label = self._model(d.get("model") or {}); return self._json(200, dict(title=TI.title(backend, d["review"], d.get("lang") or "en")))
            except Exception as e: return self._json(200, dict(title="", error=M.friendly(e)))
        if self.path != "/api/run": return self._json(404, {"error": "not found"})
        try:
            review, draft = d["review"].strip(), (d.get("draft") or "")
            if not review: raise ValueError("empty review")
            if not draft.strip(): raise ValueError("Add your draft reply.")
            if len(review) > 30000 or len(draft) > 30000: raise ValueError("The review and the reply are limited to 30,000 characters each.")
            ms = get_ms(d.get("manuscript_id") or "")
            if ms is None: raise ValueError("Upload the paper PDF first.")
            backend, label = self._model(d.get("model") or {})
        except Exception as e: return self._json(400, {"error": M.friendly(e)})
        self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.send_header("Cache-Control", "no-store"); self.end_headers()
        try:
            mid = d.get("manuscript_id") or ""
            excl = next((e.get("exclude", []) for e in EXAMPLES if mid.startswith("sample:") and e.get("ms") == mid[7:]), None)
            try: rnd = max(1, min(99, int(d["round"]))) if d.get("round") else None
            except Exception: rnd = None
            sim = d.get("simulator") if isinstance(d.get("simulator"), str) and d.get("simulator") in S.SIMS else None
            hist = d.get("history") if isinstance(d.get("history"), list) else None
            reuse = d.get("reuse") if isinstance(d.get("reuse"), dict) else None
            for ev in P.stream(backend, label, review, draft, previous=(d.get("previous") or None), manuscript=ms, history=hist, reuse=reuse,
                               exclude_papers=excl, simulator=sim, this_round=rnd):
                self.wfile.write((json.dumps(ev, ensure_ascii=False) + "\n").encode()); self.wfile.flush()
        except BrokenPipeError: pass
        except Exception as e:
            try: self.wfile.write((json.dumps(dict(type="error", message=M.friendly(e))) + "\n").encode()); self.wfile.flush()
            except Exception: pass
            if PUBLIC: print("run failed:", type(e).__name__, flush=True)   # nothing a visitor sent goes to the log
            else: traceback.print_exc()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8501); ap.add_argument("--host", default="127.0.0.1"); a = ap.parse_args()
    print("serving", a.host, a.port, flush=True); ThreadingHTTPServer((a.host, a.port), H).serve_forever()
