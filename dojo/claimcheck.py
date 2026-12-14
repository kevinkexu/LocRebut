"""Claim check: does a sentence of the reply that cites the manuscript say what the manuscript says?

The reply says "Table 3 shows 84.1% accuracy" or "as shown in Section 4.2, the gap closes at 7B". Two steps:
  1. program  every cited location must exist in the parsed manuscript (Manuscript.check_pointers); a missing one is reported without a model call.
  2. model    the cited elements (table cells, figure caption, section text) plus the passages of the paper closest to the sentence are shown
              to the model, which says whether they support the sentence, and copies the cell or passage it rests on.
The same function serves the demo (every anchored sentence of a draft) and the evaluation (experiments/ms_claims.py).
"""
import os, sys, re
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, parse_json
from manuscript import cited, REVISED
from quotes import found

LABELS = ("supported", "misrepresents")
SYS = ("You check one sentence that authors wrote in a rebuttal about their own paper. You are given passages of the paper: first the "
       "locations the sentence cites (tables with their cells, figure captions, section text), then other passages close to the sentence. "
       "Decide whether the paper supports what the sentence says about it. `supported`: the cited location exists and contains the numbers "
       "and facts the sentence attributes to it. `misrepresents`: a number differs from the paper, or the cited location does not contain what "
       "the sentence attributes to it (for example the number is in a different table). Judge only facts about the paper; ignore the authors' "
       "opinions and plans. Reply with JSON only: {\"evidence\": \"the cell or passage copied word for word, or an empty string\", "
       "\"label\": \"supported\" or \"misrepresents\"}.")
NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?")

def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if len(s.strip()) > 20]

def checkable(s):
    """A sentence that cites a location and states a number, and is not about a revision still to come."""
    return bool(cited(s)) and bool(NUM.search(re.sub(r"\b(?:Table|Tab\.|Figure|Fig\.|Section|Sec\.|Appendix|App\.|Eq\.|Equation|Lemma|Theorem)\s*\(?[A-Z]?\d+(?:\.\d+)*\)?", "", s))) \
        and not REVISED.search(s)

def context(ms, sentence, k=3, max_chars=2400, encoder=None):
    parts, seen = [], set()
    for kind, label, _ in cited(sentence):
        t = ms.anchor_text(kind, label, max_chars=max_chars)
        if t and (kind, label) not in seen:
            seen.add((kind, label)); parts.append(f"[{kind} {label}]\n{t}")
    for e in ms.evidence(sentence, k=k, encoder=encoder, method="hybrid" if encoder else "bm25", max_chars=900):
        if any(e["text"][:200] in p for p in parts): continue
        parts.append(f"[p.{e['page']} {e['section'][:60]}]\n{e['text']}")
    return "\n\n".join(parts)

def check_sentence(backend, ms, sentence, encoder=None, sample=0):
    ptr = ms.check_pointers(sentence)
    missing = [f"{p['kind']} {p['label']}" for p in ptr if not p["exists"]]
    if missing:
        return dict(label="misrepresents", by="program", missing=missing, evidence="")
    ctx = context(ms, sentence, encoder=encoder)
    u = f"=== Paper: {ms.title} ===\n{ctx}\n\n=== Sentence from the rebuttal ===\n{sentence}"
    d = parse_json(chat(backend, [{"role": "system", "content": SYS}, {"role": "user", "content": u}], max_tokens=600, sample=sample)) or {}
    lab = d.get("label") if d.get("label") in LABELS else "supported"
    ev = str(d.get("evidence") or "").strip()
    return dict(label=lab, by="model", missing=[], evidence=ev if found(ev, ctx, share=0.8) else "")

def check_draft(backend, ms, draft, encoder=None, max_sents=40):
    """Demo: every checkable sentence of a draft -> label with evidence."""
    out = []
    for s in [x for x in sentences(draft) if checkable(x)][:max_sents]:
        r = check_sentence(backend, ms, s, encoder=encoder); r["sentence"] = s; out.append(r)
    return out
