"""The author's own manuscript: parsed PDF -> anchored chunks -> per-concern evidence, anchor table and claim checks.

Input is MinerU output (structured_content.json from `mineru-kit parse --format zip`), or, when MinerU is not available
(the CPU Space), plain text from pypdf, in which case headings come from numbered lines only and tables have no cells.
Retrieval inside one paper uses off-the-shelf BM25 (bm25s) and, when an encoder is passed in, BGE-M3 fused by RRF,
the same methods as the precedent retriever.
"""
import io, json, re, zipfile, collections, threading
import numpy as np

TOK = re.compile(r"[a-z0-9]+")
STOP = set("the a an of to and in for is are be on with that this it as by at or from we our not no have has can may which their these those more than also but if such into".split())
def toks(s): return [t for t in TOK.findall(s.lower()) if t not in STOP]

SKIP = {"page_number", "header", "footer", "aside_text", "ref_text", "page_footnote", "index"}
HEAD = re.compile(r"^\s*(?:(Appendix)\s+)?([A-Z](?:\.\d+)*|\d+(?:\.\d+)*)\.?\s+\S")
CAP = re.compile(r"^\s*(Table|Figure|Fig\.|Algorithm)\s*([A-Z]?\d+)", re.I)
MAXC = 1200   # characters per text chunk

# anchors cited in free text (draft replies, coach output)
ANCH = re.compile(r"(?<![A-Za-z])(?:(Sec(?:tion)?s?\.?|§)\s*((?-i:[A-Z])?\d+(?:\.\d+)*)|(Tab(?:le)?s?\.?)\s*([A-Z]?\d+)|(Fig(?:ure)?s?\.?)\s*([A-Z]?\d+)"
                  r"|(App\.|Appendix|Appendices)\s*((?-i:[A-Z])(?:\.\d+)*)(?![A-Za-z])|(Eq(?:uation)?s?\.?)\s*\(?(\d+)\)?|(Lemma|Theorem|Proposition|Corollary|Algorithm)\s*([A-Z]?\d+(?:\.\d+)*))", re.I)   # "table 3", "§4.2" too
KIND = {"sec": "section", "§": "section", "tab": "table", "fig": "figure", "app": "section", "equ": "equation", "eq": "equation",
        "lem": "theorem", "the": "theorem", "pro": "theorem", "cor": "theorem", "alg": "algorithm"}
REVISED = re.compile(r"\b(revised|revision|added|adding|updated|now|new(?:ly)?|we will|will (?:add|include|be)|camera[- ]ready|modified)\b", re.I)

def cited(text):
    """[(kind, label, span)] for every manuscript location named in a piece of text."""
    out = []
    for m in ANCH.finditer(text or ""):
        g = [x for x in m.groups() if x]
        k = g[0].lower().rstrip("s.")[:3]
        out.append((KIND.get(k, KIND.get(g[0][:3].lower(), "section")), g[1], m.span()))
    return out


class Manuscript:
    def __init__(self, chunks, title="", source="mineru"):
        self.chunks = chunks; self.title = title; self.source = source
        self.anchors = collections.OrderedDict()   # (kind, label) -> chunk index of the anchor's first chunk
        for i, c in enumerate(chunks):
            c["anchors"] = [tuple(a) for a in c["anchors"]]   # JSON turns the (kind, label) tuples into lists
            for a in c["anchors"]: self.anchors.setdefault(a, i)
        self._bm = None; self._enc = None; self._E = None; self._lock = threading.Lock()

    # ---- loading ----
    @classmethod
    def from_mineru(cls, path_or_bytes):
        z = zipfile.ZipFile(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes)
        name = next(n for n in z.namelist() if n.endswith("structured_content.json"))
        return cls.from_structured(json.loads(z.read(name)))

    @classmethod
    def from_structured(cls, d):
        chunks, title, sec, sec_label = [], "", "", None
        def add(text, page, kind, anchors):
            text = text.strip()
            if not text: return
            if kind == "text" and chunks and chunks[-1]["kind"] == "text" and chunks[-1]["section"] == sec and chunks[-1]["page"] == page + 1 \
                    and len(chunks[-1]["text"]) + len(text) < MAXC:
                chunks[-1]["text"] += "\n" + text; chunks[-1]["anchors"] += [a for a in anchors if a not in chunks[-1]["anchors"]]; return
            chunks.append(dict(text=text, page=page + 1, kind=kind, section=sec, anchors=list(anchors)))
        in_refs = False
        for p in d.get("pages", []):
            pg = p.get("page_idx", 0)
            for b in p.get("blocks", []):
                t = b.get("type"); c = (b.get("content") or "").strip()
                if t == "doc_title" and not title: title = c; continue
                if t in SKIP: continue
                if t == "paragraph_title":
                    in_refs = bool(re.match(r"^\s*(\d+\.?\s*)?references\b|^\s*bibliography\b", c, re.I))
                    if re.match(r"^\s*(appendix|appendices|supplementary)", c, re.I) and not HEAD.match(c): in_refs = False
                    sec = c; m = HEAD.match(c)
                    sec_label = m.group(2) if m else None
                    add(c, pg, "heading", [("section", sec_label)] if sec_label else [])
                    continue
                if in_refs: continue
                caps = " ".join(x.get("content", "") for x in (b.get("captions") or []) if isinstance(x, dict))
                an = []
                for m in CAP.finditer(caps):
                    k = m.group(1).lower(); an.append(("table" if k.startswith("tab") else "algorithm" if k.startswith("alg") else "figure", m.group(2)))
                if t == "table":
                    add((caps + "\n" + _html_table(c)).strip(), pg, "table", an)
                elif t in ("image", "chart"):
                    add(caps, pg, "figure", an)
                elif t == "equation":
                    m = re.search(r"\\tag\{(\d+)\}", c)
                    add(c, pg, "equation", [("equation", m.group(1))] if m else [])
                elif t == "code":
                    m = re.match(r"\s*Algorithm\s*(\d+)", c)
                    add(c, pg, "algorithm", [("algorithm", m.group(1))] if m else an)
                else:
                    for k, v in re.findall(r"\b(Theorem|Lemma|Proposition|Corollary)\s+([A-Z]?\d+(?:\.\d+)*)\s*[.(:]", c[:80]):
                        an.append(("theorem", v))
                    add(c, pg, "text", an)
        return cls(chunks, title, "mineru")

    @classmethod
    def from_pdf_text(cls, pdf_bytes):
        """Fallback without MinerU: pypdf text, headings from numbered lines, captions from 'Table N' / 'Figure N' lines."""
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(pdf_bytes)); chunks, sec = [], ""
        for pg, page in enumerate(r.pages):
            for para in re.split(r"\n\s*\n|(?<=\.)\n(?=[A-Z0-9])", page.extract_text() or ""):
                para = para.strip()
                if not para: continue
                first = para.split("\n")[0]
                m = HEAD.match(first); an = []
                if m and len(first) < 90 and not first.rstrip().endswith("."): sec = first; an.append(("section", m.group(2)))
                for c in CAP.finditer(para):
                    k = c.group(1).lower(); an.append(("table" if k.startswith("tab") else "figure", c.group(2)))
                chunks.append(dict(text=para[:MAXC], page=pg + 1, kind="text", section=sec, anchors=an))
        return cls(chunks, "", "pypdf")

    # ---- retrieval inside the paper ----
    def _index(self, encoder=None):
        with self._lock:   # threads share one Manuscript: publish the index only when it is complete
            self._index_locked(encoder)

    def _index_locked(self, encoder=None):
        if self._bm is None:
            import bm25s
            bm = bm25s.BM25(k1=1.2, b=0.75)
            bm.index([toks(c["section"] + " " + c["text"]) for c in self.chunks], show_progress=False)
            self._bm = bm
        if encoder is not None and self._E is None:
            self._enc = encoder
            self._E = encoder.encode([(c["section"] + "\n" + c["text"])[:2000] for c in self.chunks], normalize_embeddings=True,
                                     batch_size=64, show_progress_bar=False, convert_to_numpy=True)

    def search(self, query, k=3, method="hybrid", encoder=None, pool=50):
        """Top-k chunk indices for a query (a reviewer concern). method: bm25 | dense | hybrid (RRF)."""
        if not self.chunks: return []
        self._index(encoder if method != "bm25" else None)
        n = len(self.chunks)
        t = toks(query)
        sb = self._bm.get_scores(t) if t else np.zeros(n)
        if method == "bm25" or self._E is None: return [int(i) for i in np.argsort(-sb)[:k]]
        e = self._enc.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        sd = self._E @ e
        if method == "dense": return [int(i) for i in np.argsort(-sd)[:k]]
        rrf = collections.defaultdict(float)
        for r, i in enumerate(np.argsort(-sb)[:pool]): rrf[int(i)] += 1 / (61 + r)
        for r, i in enumerate(np.argsort(-sd)[:pool]): rrf[int(i)] += 1 / (61 + r)
        return sorted(rrf, key=lambda i: -rrf[i])[:k]

    def evidence(self, concern, k=3, encoder=None, method="hybrid", max_chars=900):
        out = []
        for i in self.search(concern, k, method, encoder):
            c = self.chunks[i]
            out.append(dict(idx=i, page=c["page"], section=c["section"], anchors=[f"{a} {b}" for a, b in c["anchors"]],
                            kind=c["kind"], text=c["text"][:max_chars]))
        return out

    # ---- anchors and claims ----
    def has_anchor(self, kind, label):
        if (kind, label) in self.anchors: return True
        if kind == "section":   # "Section 4" exists if any 4.x heading exists; appendix letters likewise
            return any(k == "section" and (l == label or l.startswith(label + ".")) for k, l in self.anchors)
        return False

    def anchor_text(self, kind, label, max_chars=1500):
        i = self.anchors.get((kind, label))
        if i is None and kind == "section":
            i = next((j for (k, l), j in self.anchors.items() if k == "section" and l.startswith(label + ".")), None)
        if i is None: return ""
        txt, j = [], i
        while j < len(self.chunks) and sum(len(x) for x in txt) < max_chars:
            if j > i and self.chunks[j]["kind"] == "heading" and kind == "section": break
            txt.append(self.chunks[j]["text"]); j += 1
            if kind != "section": break
        return "\n".join(txt)[:max_chars]

    def check_pointers(self, text):
        """Every location cited in `text` -> exists in the manuscript or not (program check, no model)."""
        return [dict(kind=k, label=l, exists=self.has_anchor(k, l)) for k, l, _ in cited(text)]

    def outline(self, max_items=80):
        """Short anchor table for prompts: 'section 3.2: Title', 'table 2: caption…'."""
        rows = []
        for (k, l), i in self.anchors.items():
            c = self.chunks[i]
            head = c["text"].split("\n")[0][:90]
            rows.append(f"{k} {l} (p.{c['page']}): {head}")
        return rows[:max_items]

    def to_json(self): return dict(title=self.title, source=self.source, chunks=self.chunks)
    @classmethod
    def from_json(cls, d): return cls(d["chunks"], d.get("title", ""), d.get("source", "mineru"))


def _html_table(h):
    """MinerU tables are HTML; keep a compact pipe-separated text form for prompts and number matching."""
    rows = re.findall(r"<tr>(.*?)</tr>", h or "", re.S)
    out = []
    for r in rows:
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
        out.append(" | ".join(cells))
    return "\n".join(out) if out else re.sub(r"<[^>]+>", " ", h or "")
