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
# reviews are often edited after the rebuttal: drop every sentence that looks back at the discussion, and everything after an update heading
LOOKBACK = re.compile(r"\b(rebuttal|author(s|s')? (response|reply|replies|answer)|the (response|responses|reply|replies)\b|response to (my|the|our)|"
                      r"(have|has) (been )?(addressed|resolved|clarified)|(addressed|resolved) my|my concerns? (is|are|was|were|have|has)|"
                      r"thank (the|you|to the) authors?|thanks to the authors|after (reading|the discussion|discussion)|discussion phase|"
                      r"camera[- ]ready|revised (version|paper|manuscript))", re.I)
UPDATE_HEAD = re.compile(r"^\W*(\**\s*)?(update|edit|post[- ]?rebuttal|after (the )?rebuttal|after discussion|final (comment|remark|update))\b", re.I)
NEG = re.compile(r"\b(cannot|can't|can not|not|won't|will not|would|could|might|consider|considering|if|unless|maintain|keep|remain)\b", re.I)
RAISE_STMT = re.compile(r"(?P<pre>[^.!?\n]{0,30})\b(rais|increas|updat|upgrad|bump|chang|adjust)\w*\s+(my|the)\s+(overall\s+)?(score|rating|recommendation|review)", re.I)
HEDGE = re.compile(r"\b(cannot|can't|can not|not|won't|will not|would|could|might|may|consider\w*|if|unless|maintain\w*|keep)\b", re.I)
def raise_confirmed(ev):
    """True when the reviewer's last statement about a score change is an unhedged raise ("I have raised my score", "decided to increase")."""
    m = list(RAISE_STMT.finditer(ev or ""))
    return bool(m) and not HEDGE.search(m[-1].group("pre"))

def val(v): return v.get("value") if isinstance(v, dict) else v

def clean_review(c):
    parts = []
    for k in FIELDS:
        v = val(c.get(k))
        if not isinstance(v, str) or not v.strip(): continue
        keep = []
        for line in v.split("\n"):
            if UPDATE_HEAD.match(line): break
            keep.append(" ".join(s for s in re.split(r"(?<=[.!?])\s+", line) if not LEAK.search(s) and not LOOKBACK.search(s)))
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
        if ok[pid].get("version_date", "") >= "2026-03-24": st["after_cutoff"] += 1; continue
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
            m = (sc.get(rv["id"]) or {}).get("score_change_mention"); ev = (sc.get(rv["id"]) or {}).get("score_change_evidence") or ""
            if m == "raised":   # keep only an unhedged statement of a raise ("I have raised my score"); negated or conditional ones are left out
                if not raise_confirmed(ev):
                    st["raise_dropped_hedged"] += 1; m = None
            elif m not in ("kept",): m = None
            out.append(dict(cid=f"{pid}:{ar['reviewer']}", paper=pid, title=acks[pid]["title"], reviewer=ar["reviewer"], review=review, reply=reply,
                            gold=ar["ack"], raise_gold={"raised": 1, "kept": 0}.get(m), rating=ar.get("rating")))
            st["cases"] += 1; st["gold_" + ar["ack"]] += 1; st["raise_" + str(m)] += 1
            if re.search(r"\brebuttal\b", review, re.I): st["review_still_mentions_rebuttal"] += 1
            st["author_posts_%s" % ("1" if len(posts) == 1 else "2+")] += 1   # multi-round discussions (for a later multi-round eval)
        st["papers"] += 1
    rng = random.Random(0)
    for r in out:   # persuasion control: the reply written for a review of a different paper
        o = rng.choice([x for x in out if x["paper"] != r["paper"]]) if len(set(x["paper"] for x in out)) > 1 else None
        r["other_reply"] = o["reply"] if o else ""
    with open(os.path.join(D, "cases.jsonl"), "w") as fo:
        for r in out: fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(dict(st), open(os.path.join(D, "build_stats.json"), "w"), indent=1); print(json.dumps(dict(st), indent=1))

# ---------------- shared pieces ----------------
import threading
_ms, _txt, _load = {}, {}, threading.Lock()
def ms_of(pid):
    with _load:
        if pid not in _ms: _ms[pid] = Manuscript.from_json(json.load(open(os.path.join(D, "ms", pid + ".json"), encoding="utf-8")))
        return _ms[pid]
def txt_of(pid):
    with _load:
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

def _dojo(be, case, with_precs=True, k=3, sim="personas_ac", with_check=True, with_extract=True):
    """Rebuttal Dojo: concerns -> precedents (concern text only) -> per-concern check against the paper -> review simulation.
    The review-level class is the simulation's own output (the AC's `resolution`); res_rule keeps the rule over the checks for reference.
    Ablations: with_check=False gives the simulation the concern list without verdicts; with_extract=False (implies no check) treats the
    whole review as one query, as the `whole_review` analyst does; with_precs=False drops the precedents."""
    ms = ms_of(case["paper"])   # load before any paid call
    if with_extract: concerns = pipeline.parse_concerns(be, case["review"])
    else: concerns, with_check = [dict(span="", type="other", query=case["review"][:600])], False
    precs = [pipeline.retrieve(c["query"], k=k, method="hybrid")[0] for c in concerns] if with_precs else [[] for _ in concerns]
    evs = pipeline.ms_evidence(ms, concerns, k=3 if with_extract else 6, draft=case["reply"])
    checks = diagnose.check(be, case["review"], case["reply"], concerns, evidence=[t for t, _ in evs], precs=precs if with_precs else None) if with_check else None
    extra = pipeline.sim_extra(concerns, [t for t, _ in evs], checks) if with_extract else \
        "=== Passages of the paper ===\n" + evs[0][0][:2000]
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

# Published implementations, adapted: each keeps its own prompt and only gains (i) the reply as input and (ii) an output section with the
# two quantities we score. Both read the same Dojo inputs as ours (concerns, verdicts, paper passages, precedents in `extra`).
ADAPT_OUT = ("\n\n## Added output section (for this evaluation)\nAfter the review, add exactly these two lines:\n"
             "Resolution: <fully_resolved | partially_resolved | partially_resolved_or_unresolved>  # did the authors' response resolve your concerns\n"
             "Raise probability: <integer 0-100>  # probability that you raise your overall score after the response")

def _parse_adapted(t):
    m = re.search(r"Resolution:\s*\**\s*(fully_resolved|partially_resolved_or_unresolved|partially_resolved)", t or "")
    q = re.search(r"Raise probability:\s*\**\s*(\d{1,3})", t or "")
    return dict(res=m.group(1) if m else None, prob=min(100, int(q.group(1))) / 100 if q else None)

# AgentReview (Jin et al., EMNLP 2024), Phase III reviewer update, prompt text from Ahren09/AgentReview agentreview/role_descriptions.py
# (reviewer_ac_discussion phase, no persona attributes) and the AC message from paper_review_player.py.
AR_EXPL = ("Note: Do not mention that the authors did not update the manuscripts and do not penalize them for not revising their papers. "
           "They cannot do it now. Just assume they have revised their manuscripts according to their rebuttals.")
AR_REVIEWER = ("You are a reviewer. You write peer review of academic papers by evaluating their technical quality, originality, and clarity. "
               "## Review Guidelines\nBased on the authors' responses, write an updated paper review in the reviewer-AC discussion."
               "Decrease your score if the authors fail to address your or other reviewers' concerns, or provide very vague responses. "
               "Increase your score only if the authors have addressed all your and other reviewers' concerns, and have comprehensively described "
               "how they plan to update the manuscript. Keep the score unchanged otherwise. " + AR_EXPL +
               "\n\n## Format for the updated review\n\n```\nOverall rating: ... # Provide an updated overall rating using an integer from 1 to 10. "
               "Do not penalize the authors for not updating their manuscripts. They cannot revise their manuscripts now."
               "Summary: ... <EOS> # Provide a justification on your updated score. Comment on whether the author has addressed your questions and "
               "concerns. Note that authors cannot revise their manuscripts now.\n```\n\n")
AR_AC_MSG = "Dear reviewers, please update your reviews based on the author's rebuttals."

def sim_agentreview(be, case, flat, extra):
    """AgentReview Phase III (adapted): the reviewer agent sees the paper, its own review, the real rebuttal and the AC's request."""
    u = (f"=== Paper ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n=== Your review (Reviewer 1) ===\n{case['review'][:REVIEW_MAX]}\n\n"
         f"=== Author (to Reviewer 1) ===\n{case['reply'][:REPLY_MAX]}\n\n" + (extra + "\n\n" if extra else "") + f"=== AC ===\n{AR_AC_MSG}")
    return _parse_adapted(chat(be, [{"role": "system", "content": AR_REVIEWER + ADAPT_OUT}, {"role": "user", "content": u}], max_tokens=900))

# Single-LLM reviewer (Liang et al., NEJM AI 2024), prompt from Weixin-Liang/LLM-scientific-feedback main.py; paper truncated to
# 6,500 tokens as in the original (about 26k characters here).
def sim_liang(be, case, flat, extra):
    u = (f'Your task now is to draft a high-quality review outline for a top-tier Machine Learning (ML) conference for a submission titled '
         f'"{case["title"]}":\n\n{txt_of(case["paper"])[:26000]}\n\n======\n'
         f"A reviewer wrote this review:\n{case['review'][:REVIEW_MAX]}\n\nThe authors replied:\n{case['reply'][:REPLY_MAX]}\n\n"
         + (extra + "\n\n" if extra else "") +
         "======\nYour task:\nCompose a high-quality peer review of an ML paper submitted to a top-tier ML conference on OpenReview, "
         "as this reviewer after reading the authors' reply.\n\nStart by \"Review outline:\".\nAnd then:\n\"1. Significance and novelty\"\n"
         "\"2. Potential reasons for acceptance\"\n\"3. Potential reasons for rejection\", List 4 key reasons. For each of 4 key reasons, use "
         "**>=2 sub bullet points** to further clarify and support your arguments in painstaking details.\n\"4. Suggestions for improvement\", "
         "List 4 key suggestions.\n\nBe thoughtful and constructive. Write Outlines only." + ADAPT_OUT)
    return _parse_adapted(chat(be, [{"role": "user", "content": u}], max_tokens=1400))

SIMULATORS = {"personas_ac": sim_personas_ac, "single": sim_single, "agentreview": sim_agentreview, "liang": sim_liang}

SYSTEMS = {
    "llm_review_reply": lambda be, c: _direct(be, c, False),
    "llm_whole_paper": lambda be, c: _direct(be, c, True),
    "dojo_no_precedents": lambda be, c: _dojo(be, c, with_precs=False),
    "dojo": lambda be, c: _dojo(be, c),
    "dojo_no_check": lambda be, c: _dojo(be, c, with_check=False),
    "dojo_no_extract": lambda be, c: _dojo(be, c, with_extract=False),
    "dojo_sim_agentreview": lambda be, c: _dojo(be, c, sim="agentreview"),
    "dojo_sim_liang": lambda be, c: _dojo(be, c, sim="liang"),
    "dojo_no_reply": lambda be, c: _dojo(be, dict(c, reply="(The authors did not respond.)")),
    "dojo_irrelevant_reply": lambda be, c: _dojo(be, dict(c, reply=c.get("other_reply") or "")),
}

def run(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    if a.limit: cases = cases[:a.limit]
    for be in a.backends.split(","):
        for name in a.systems.split(","):
            path = os.path.join(D, "pred", f"{name}__{be}.jsonl"); os.makedirs(os.path.dirname(path), exist_ok=True)
            done = set()
            if os.path.exists(path):   # an error record or a half-written last line is retried
                for l in open(path):
                    try: r = json.loads(l)
                    except Exception: continue
                    if not r.get("err"): done.add(r["cid"])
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
    den = (W * E).sum()
    return None if den == 0 else 1 - (W * O).sum() / den

def metrics(cases, preds):
    from sklearn.metrics import f1_score, roc_auc_score, balanced_accuracy_score, brier_score_loss
    P = {}
    for p in preds:
        if not p.get("err") or p["cid"] not in P: P[p["cid"]] = p   # a later success replaces an earlier error
    ids = {c["cid"] for c in cases}
    out = dict(eligible=len(cases), attempted=sum(1 for k in P if k in ids), errors=sum(1 for k, p in P.items() if k in ids and p.get("err")))
    y, q = [], []
    for c in cases:
        p = P.get(c["cid"])
        if p is None or p.get("res") not in ORD: continue   # failures are counted, not scored
        y.append(ORD[c["gold"]]); q.append(ORD[p["res"]])
    out["n_res"] = len(y)
    if y:
        k = qwk(y, q)
        out.update(macro_f1=round(100 * f1_score(y, q, average="macro", labels=[0, 1, 2]), 1), qwk=None if k is None else round(100 * k, 1),
                   f1_per_class={RES3[::-1][i]: round(100 * v, 1) for i, v in enumerate(f1_score(y, q, average=None, labels=[0, 1, 2]))})
    y3, s3 = [], []
    for c in cases:
        p = P.get(c["cid"])
        if p is None or c["raise_gold"] is None or p.get("prob") is None: continue
        y3.append(c["raise_gold"]); s3.append(p["prob"])
    if len(set(y3)) == 2:
        out.update(n_raise=len(y3), auroc=round(100 * roc_auc_score(y3, s3), 1),
                   bal_acc=round(100 * balanced_accuracy_score(y3, [int(s >= 0.5) for s in s3]), 1), brier=round(brier_score_loss(y3, s3), 3))
    return out

# Gao et al. (NAACL 2019) style classifier: logistic regression on surface features of the reply and the review. The paper's strongest
# feature, the reviewer's initial score, is hidden in ICML 2026 and is not used. Five folds grouped by paper.
POLITE = re.compile(r"\b(thank|thanks|appreciate|grateful|sorry|apolog|kindly|insightful|valuable|helpful)\w*", re.I)
SPECIFIC = re.compile(r"\d+(\.\d+)?%?|\b(table|figure|section|appendix|eq)\b", re.I)
NEWWORK = re.compile(r"\b(we (have )?(added|ran|conducted|include[d]?|performed|revised|updated)|new (experiment|result|baseline|ablation)s?|additional (experiment|result)s?)\b", re.I)
HEDGEW = re.compile(r"\b(might|may|could|possibly|perhaps|future work|beyond the scope|leave)\b", re.I)
def gao_features(c):
    import math
    from sklearn.feature_extraction.text import TfidfVectorizer
    rv, rp = c["review"], c["reply"]; n = max(1, len(rp.split()))
    try: sim = (lambda X: float((X[0] @ X[1].T).toarray()[0, 0]))(TfidfVectorizer().fit_transform([rv, rp]))
    except ValueError: sim = 0.0
    return [math.log1p(len(rp.split())), math.log1p(len(rv.split())), sim, len(POLITE.findall(rp)) / n * 100, len(SPECIFIC.findall(rp)) / n * 100,
            len(NEWWORK.findall(rp)) / n * 100, len(HEDGEW.findall(rp)) / n * 100, len(re.findall(r"\?", rv))]

def gao_run(cases):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    X = np.array([gao_features(c) for c in cases]); papers = sorted({c["paper"] for c in cases})
    fold = {p: i % 5 for i, p in enumerate(random.Random(0).sample(papers, len(papers)))}
    out = []
    for f in range(5):
        tr = [i for i, c in enumerate(cases) if fold[c["paper"]] != f]; te = [i for i, c in enumerate(cases) if fold[c["paper"]] == f]
        if not te: continue
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")).fit(X[tr], [cases[i]["gold"] for i in tr])
        tr3 = [i for i in tr if cases[i]["raise_gold"] is not None]
        m3 = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X[tr3], [cases[i]["raise_gold"] for i in tr3]) \
            if len({cases[i]["raise_gold"] for i in tr3}) == 2 else None
        for i in te:
            out.append(dict(cid=cases[i]["cid"], res=m.predict(X[i:i + 1])[0], prob=float(m3.predict_proba(X[i:i + 1])[0, 1]) if m3 else None))
    return out

def report(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    if a.limit: cases = cases[:a.limit]
    rep = {}
    # majority baseline: the most frequent class, and the base rate as P(raise)
    maj = collections.Counter(c["gold"] for c in cases).most_common(1)[0][0]
    br = sum(c["raise_gold"] for c in cases if c["raise_gold"] is not None) / max(1, sum(1 for c in cases if c["raise_gold"] is not None))
    rep["constant_majority_oracle"] = metrics(cases, [dict(cid=c["cid"], res=maj, prob=br) for c in cases])
    if len(cases) >= 50: rep["gao2019_lr_5fold"] = metrics(cases, gao_run(cases))
    for fn in sorted(os.listdir(os.path.join(D, "pred"))):
        rep[fn[:-6]] = metrics(cases, [json.loads(l) for l in open(os.path.join(D, "pred", fn))])
    json.dump(rep, open(os.path.join(D, "report.json"), "w"), indent=1); print(json.dumps(rep, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd")
    ap.add_argument("--systems", default="llm_review_reply,llm_whole_paper,dojo_no_precedents,dojo"); ap.add_argument("--backends", default="gpt")
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(); dict(build=build, run=run, report=report)[a.cmd](a)
