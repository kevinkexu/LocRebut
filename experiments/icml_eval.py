"""End-to-end evaluation on ICML 2026 (outside the precedent library, which holds 2023-2025): manuscript + review + real rebuttal in,
step 2 (did the rebuttal resolve the review?) and step 3 (will the reviewer raise the score?) out.

Gold, entered by the reviewers themselves on OpenReview:
  step 2  Rebuttal_Acknowledgement, a mandatory field of ICML 2026: fully_resolved / partially_resolved / partially_resolved_or_unresolved.
  step 3  raised vs kept, from the reviewer's own words ("I am raising my score from 3 to 4"), regex over the thread (index field
          score_change_mention); reviews without such a statement are left out of step 3.
Inputs: the pre-review arXiv version of the paper (latest version dated before 2026-03-24, the review release), the review without its
post-rebuttal `final_justification` and without sentences about score changes, and the authors' posts under that review written before the
reviewer's acknowledgement.

Systems are pluggable: SYSTEMS[name](backend, case) -> dict(res=<3-class>, prob=<P(raise)>). Each published review-simulation method is
one entry; see the registry at the bottom.
  python icml_eval.py build                       -> <D>/cases.jsonl
  python icml_eval.py run --systems a,b --backends gpt,deepseek [--limit N]
  python icml_eval.py report                      -> <D>/report.json
"""
import os, sys, re, json, argparse, collections, random
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "dojo")); sys.path.insert(0, HERE)
from llm import chat, parse_json, REVIEW_MAX, REPLY_MAX
from manuscript import Manuscript
import diagnose, pipeline
from agents import reviewer_messages, ac_messages, PERSONAS, prob as panel_prob

D = os.environ.get("ICML_DATA", os.path.expanduser("~/claude-main/claude-output/experiments/rebuttal-dojo/icml26"))
RES3 = ("fully_resolved", "partially_resolved", "partially_resolved_or_unresolved")
ORD = {r: i for i, r in enumerate(RES3[::-1])}   # 0 = unresolved, 1 = partially, 2 = fully
FIELDS = ("summary", "strengths_and_weaknesses", "key_questions_for_authors", "limitations")
LEAK = re.compile(r"(post[- ]?rebuttal|after (the |your |this )?(author[s' ]*)?(rebuttal|response|discussion|revision|clarification)|"
                  r"\[?\b(edit|update)d?\b\]?\s*[:\-]|\b(raise|raised|raising|increase|increased|increasing|upgrade|upgraded|lower|lowered|"
                  r"keep|kept|maintain|maintained|adjust|adjusted|change|changed|update|updated|improve|improved)\b[^.\n]{0,25}\b(score|rating|recommendation)\b|"
                  r"\b(score|rating)\b[^.\n]{0,20}\b(from|to)\s*\d)", re.I)
PAPER_MAX = 120000

def val(v): return v.get("value") if isinstance(v, dict) else v

def clean_review(c):
    parts = []
    for k in FIELDS:
        v = val(c.get(k))
        if not isinstance(v, str) or not v.strip(): continue
        keep = [" ".join(s for s in re.split(r"(?<=[.!?])\s+", line) if not LEAK.search(s)) for line in v.split("\n")]
        parts.append(f"[{k}]\n" + "\n".join(keep).strip())
    return "\n\n".join(parts)

def build(a):
    from common import hf, load_index
    ok = {}
    for fn in os.listdir(os.path.join(D, "fetch")):
        if fn.startswith("index_"):
            for l in open(os.path.join(D, "fetch", fn)):
                r = json.loads(l)
                if r["status"] == "ok": ok[r["paper"]] = r
    idx = {d["id"]: d for d in load_index("icml", 2026)}
    acks = {json.loads(l)["paper"]: json.loads(l) for l in open(os.path.join(D, "icml26_ack.jsonl"))}
    st = collections.Counter(); out = []
    for pid in sorted(ok):
        if not os.path.exists(os.path.join(D, "ms", pid + ".json")): st["no_parse"] += 1; continue
        if not os.path.exists(os.path.join(D, "txt", pid + ".txt")): st["no_txt"] += 1; continue
        f = json.load(open(hf("icml", f"icml/2026/{pid}/forum.json"))); notes = f["notes"]
        by = {n["id"]: n for n in notes}; kind = lambda n: n["invitations"][0].split("/")[-1]
        def under(n, rid):
            while n is not None:
                if n["id"] == rid: return True
                n = by.get(n.get("replyto"))
            return False
        sc = {r["id"]: r for r in idx[pid]["reviews"]}
        for ar in acks[pid]["reviews"]:
            rv = by[ar["review"]]
            posts = sorted([n for n in notes if n["signatures"][0].endswith("Authors") and n["cdate"] < ar["ack_cdate"] and n is not rv and under(n, rv["id"])],
                           key=lambda n: n["cdate"])
            reply = "\n\n".join(str(val(n["content"].get(k)) or "") for n in posts for k in ("rebuttal", "comment") if val(n["content"].get(k)))
            review = clean_review(rv["content"])
            if len(review) < 200 or len(reply) < 50: st["skip_short"] += 1; continue
            m = (sc.get(rv["id"]) or {}).get("score_change_mention")
            out.append(dict(cid=f"{pid}:{ar['reviewer']}", paper=pid, title=acks[pid]["title"], reviewer=ar["reviewer"], review=review, reply=reply,
                            gold=ar["ack"], raise_gold={"raised": 1, "kept": 0}.get(m), rating=ar.get("rating")))
            st["cases"] += 1; st["gold_" + ar["ack"]] += 1; st["raise_" + str(m)] += 1
        st["papers"] += 1
    with open(os.path.join(D, "cases.jsonl"), "w") as fo:
        for r in out: fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(dict(st), open(os.path.join(D, "build_stats.json"), "w"), indent=1); print(json.dumps(dict(st), indent=1))

# ---------------- shared pieces ----------------
_ms, _txt = {}, {}
def ms_of(pid):
    if pid not in _ms: _ms[pid] = Manuscript.from_json(json.load(open(os.path.join(D, "ms", pid + ".json"), encoding="utf-8")))
    return _ms[pid]
def txt_of(pid):
    if pid not in _txt: _txt[pid] = open(os.path.join(D, "txt", pid + ".txt"), encoding="utf-8", errors="ignore").read()
    return _txt[pid]

DIRECT_SYS = ("You read a peer review of an ICML paper and the authors' rebuttal to it{paper}. Predict how the reviewer will respond after reading the rebuttal. "
              "`resolution`: fully_resolved (the rebuttal resolves the reviewer's concerns), partially_resolved (some concerns remain), or "
              "partially_resolved_or_unresolved (the main concerns remain). `prob_raised`: the probability, 0-100, that the reviewer raises the overall score. "
              "Reply with JSON only: {{\"resolution\": \"...\", \"prob_raised\": <integer>}}.")

def _direct(be, case, with_paper):
    u = ""
    if with_paper: u += f"=== Paper (text extracted from the PDF) ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n"
    u += f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\nReturn the JSON now."
    d = parse_json(chat(be, [{"role": "system", "content": DIRECT_SYS.format(paper=", together with the paper itself" if with_paper else "")},
                             {"role": "user", "content": u}], max_tokens=200)) or {}
    res = d.get("resolution") if d.get("resolution") in RES3 else None
    try: p = min(100.0, max(0.0, float(d["prob_raised"]))) / 100
    except Exception: p = None
    return dict(res=res, prob=p)

def res_from_checks(checks):
    """Review-level class from the per-concern verdicts of step 2 (rule fixed before any result was seen):
    every concern answered -> fully; at least half of the concern weight answered (answered 1, partly 0.5) -> partially; else unresolved."""
    if not checks: return None
    if all(c["status"] == "resolved" for c in checks): return "fully_resolved"
    return "partially_resolved" if diagnose.coverage(checks) >= 0.5 else "partially_resolved_or_unresolved"

def _dojo(be, case, with_precs=True, k=3, sim="personas_ac", with_check=True):
    """Rebuttal Dojo: concerns -> precedents (concern text only) -> per-concern check against the paper -> review simulation.
    The review-level class is the simulation's own output (the AC's `resolution`); res_rule keeps the rule over the checks for reference."""
    concerns = pipeline.parse_concerns(be, case["review"])
    precs = [pipeline.retrieve(c["query"], k=k, method="hybrid")[0] for c in concerns] if with_precs else [[] for _ in concerns]
    ms = ms_of(case["paper"]); evs = pipeline.ms_evidence(ms, concerns)
    checks = diagnose.check(be, case["review"], case["reply"], concerns, evidence=[t for t, _ in evs], precs=precs if with_precs else None) if with_check else None
    extra = pipeline.sim_extra(concerns, [t for t, _ in evs], checks)
    flat = pipeline._selector_rr(precs, concerns) if with_precs else []
    out = SIMULATORS[sim](be, case, flat, extra)
    return dict(res=out["res"], prob=out["prob"], res_rule=res_from_checks(checks) if checks else None, n_concerns=len(concerns),
                checks=[c["status"] for c in checks] if checks else None)

# ---------------- step-3 simulators (pluggable; published methods are added here) ----------------
def sim_personas_ac(be, case, flat, extra):
    """Three persona reviewers + an area chair (the Rebuttal Dojo default)."""
    row = dict(review_text=case["review"], author_response=case["reply"])
    pan = pipeline._panel_personas(be, row, "B", flat, extra=extra)
    ac = pipeline._chair_llm(be, row, "B", flat, pan, extra=extra)
    return dict(prob=ac["prob"], res=ac.get("resolution"))

def sim_single(be, case, flat, extra):
    """One simulated reviewer, no persona and no aggregation."""
    row = dict(review_text=case["review"], author_response=case["reply"])
    return dict(prob=panel_prob(chat(be, reviewer_messages(row, "B", flat, True, extra=extra), max_tokens=300)), res=None)

SIMULATORS = {"personas_ac": sim_personas_ac, "single": sim_single}

SYSTEMS = {
    "llm_review_reply": lambda be, c: _direct(be, c, False),
    "llm_whole_paper": lambda be, c: _direct(be, c, True),
    "dojo_no_precedents": lambda be, c: _dojo(be, c, with_precs=False),
    "dojo": lambda be, c: _dojo(be, c),
    "dojo_no_check": lambda be, c: _dojo(be, c, with_check=False),
    "dojo_single_sim": lambda be, c: _dojo(be, c, sim="single"),
}

def run(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    if a.limit: cases = cases[:a.limit]
    for be in a.backends.split(","):
        for name in a.systems.split(","):
            path = os.path.join(D, "pred", f"{name}__{be}.jsonl"); os.makedirs(os.path.dirname(path), exist_ok=True)
            done = {json.loads(l)["cid"] for l in open(path)} if os.path.exists(path) else set()
            todo = [c for c in cases if c["cid"] not in done]
            def one(c):
                try: r = SYSTEMS[name](be, c)
                except Exception as e: r = dict(res=None, prob=None, err=repr(e)[:200])
                return dict(cid=c["cid"], **r)
            with ThreadPoolExecutor(a.workers) as ex, open(path, "a") as f:
                for r in ex.map(one, todo): f.write(json.dumps(r) + "\n"); f.flush()
            print(name, be, metrics(cases, [json.loads(l) for l in open(path)]), flush=True)

# ---------------- metrics ----------------
def qwk(y, p, k=3):
    import numpy as np
    O = np.zeros((k, k))
    for a, b in zip(y, p): O[a, b] += 1
    W = np.array([[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)])
    E = np.outer(O.sum(1), O.sum(0)) / max(1, O.sum())
    return 1 - (W * O).sum() / max(1e-9, (W * E).sum())

def metrics(cases, preds):
    from sklearn.metrics import f1_score, roc_auc_score, balanced_accuracy_score, brier_score_loss
    P = {p["cid"]: p for p in preds}; out = dict(n=len(P))
    y, q = [], []
    for c in cases:
        p = P.get(c["cid"])
        if p is None: continue
        y.append(ORD[c["gold"]]); q.append(ORD.get(p.get("res"), ORD["partially_resolved"]))   # a failed prediction counts as the middle class
    if y:
        out.update(macro_f1=round(100 * f1_score(y, q, average="macro", labels=[0, 1, 2]), 1), qwk=round(100 * qwk(y, q), 1),
                   f1_per_class={RES3[::-1][i]: round(100 * v, 1) for i, v in enumerate(f1_score(y, q, average=None, labels=[0, 1, 2]))},
                   failed_res=sum(1 for c in cases if c["cid"] in P and P[c["cid"]].get("res") is None))
    y3, s3 = [], []
    for c in cases:
        p = P.get(c["cid"])
        if p is None or c["raise_gold"] is None or p.get("prob") is None: continue
        y3.append(c["raise_gold"]); s3.append(p["prob"])
    if len(set(y3)) == 2:
        out.update(n_raise=len(y3), auroc=round(100 * roc_auc_score(y3, s3), 1),
                   bal_acc=round(100 * balanced_accuracy_score(y3, [int(s >= 0.5) for s in s3]), 1), brier=round(brier_score_loss(y3, s3), 3))
    return out

def report(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    rep = {}
    # majority baseline: the most frequent class, and the base rate as P(raise)
    maj = collections.Counter(c["gold"] for c in cases).most_common(1)[0][0]
    br = sum(c["raise_gold"] for c in cases if c["raise_gold"] is not None) / max(1, sum(1 for c in cases if c["raise_gold"] is not None))
    rep["majority"] = metrics(cases, [dict(cid=c["cid"], res=maj, prob=br) for c in cases])
    for fn in sorted(os.listdir(os.path.join(D, "pred"))):
        rep[fn[:-6]] = metrics(cases, [json.loads(l) for l in open(os.path.join(D, "pred", fn))])
    json.dump(rep, open(os.path.join(D, "report.json"), "w"), indent=1); print(json.dumps(rep, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd")
    ap.add_argument("--systems", default="llm_review_reply,llm_whole_paper,dojo_no_precedents,dojo"); ap.add_argument("--backends", default="gpt")
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(); dict(build=build, run=run, report=report)[a.cmd](a)
