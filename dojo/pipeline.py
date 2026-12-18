"""Demo pipeline: Concern Analyst -> Precedent Retriever (HTTP service) -> Reviewer Panel -> Area Chair -> Response Coach.
Same prompts and retrieval as the evaluated system (agents.py, retrieve.py); the Coach only lists gaps and never writes reply text.
"""
import os, sys, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX, check_offline
import rubric
import registry as R
from agents import reviewer_messages, ac_messages, prob, PERSONAS, prec_summary

TYPES = ["weak_or_unfair_baselines", "missing_baselines", "small_or_insignificant_gain", "missing_ablation", "insufficient_experiments_or_scale",
         "limited_benchmarks_or_generalization", "novelty_incremental", "theory_rigor_or_strong_assumptions", "narrow_scope_or_applicability",
         "efficiency_or_cost", "reproducibility_or_missing_details", "evaluation_protocol_or_metric", "data_contamination_or_leakage",
         "statistical_significance_or_variance", "llm_judge_or_human_eval_reliability", "missing_related_work", "clarity_or_writing",
         "unclear_motivation", "limitations_or_ethics", "other"]
LABEL = {"weak_or_unfair_baselines": "Weak baselines", "missing_baselines": "Missing baselines", "small_or_insignificant_gain": "Small gain",
         "missing_ablation": "Missing ablation", "insufficient_experiments_or_scale": "Limited experiments", "limited_benchmarks_or_generalization": "Generalization",
         "novelty_incremental": "Novelty", "theory_rigor_or_strong_assumptions": "Theory", "narrow_scope_or_applicability": "Narrow scope", "efficiency_or_cost": "Efficiency",
         "reproducibility_or_missing_details": "Reproducibility", "evaluation_protocol_or_metric": "Evaluation", "data_contamination_or_leakage": "Contamination",
         "statistical_significance_or_variance": "Significance", "llm_judge_or_human_eval_reliability": "Judge reliability", "missing_related_work": "Related work",
         "clarity_or_writing": "Clarity", "unclear_motivation": "Motivation", "limitations_or_ethics": "Limitations", "other": "Other"}
FAMILY = {"weak_or_unfair_baselines": 0, "missing_baselines": 0, "missing_ablation": 1, "insufficient_experiments_or_scale": 1,
          "small_or_insignificant_gain": 2, "statistical_significance_or_variance": 2, "novelty_incremental": 3, "missing_related_work": 3,
          "clarity_or_writing": 4, "unclear_motivation": 4, "theory_rigor_or_strong_assumptions": 5, "data_contamination_or_leakage": 5,
          "limited_benchmarks_or_generalization": 6, "evaluation_protocol_or_metric": 6, "llm_judge_or_human_eval_reliability": 6,
          "efficiency_or_cost": 7, "reproducibility_or_missing_details": 7, "limitations_or_ethics": 7, "narrow_scope_or_applicability": 7, "other": 7}

RETR_URL = os.environ.get("RD_RETR_URL", "http://127.0.0.1:8765")

MAX_CONCERNS = int(os.environ.get("RD_MAX_CONCERNS", "12"))
PARSE_SYS = ("You read a peer review of an ML paper and list every distinct criticism the reviewer raises, in the order they appear in the review. "
             "Include weaknesses, questions that point at a missing piece, and requests for more evidence; leave out praise and neutral summary. "
             "The number of concerns is whatever the review contains: a review with one complaint gives one concern, a long review can give ten or more. "
             "Never pad the list and never merge two different issues into one concern (for example, missing implementation details and unclear licensing are two concerns), "
             "but a reason or consequence the reviewer gives for a criticism belongs to that same criticism, and several small presentation remarks (notation, unclear tables, wording) form one clarity concern. "
             "For each concern give: `span` = the shortest exact quote copied from the review that states it (verbatim, one or two sentences), "
             "`type` = exactly one of: " + ", ".join(TYPES) + ", and `query` = the concern restated in one self-contained sentence. "
             "Reply with JSON only: {\"concerns\": [{\"span\": \"...\", \"type\": \"...\", \"query\": \"...\"}]}.")

COACH_SYS = ("You are the Response Coach for authors preparing a rebuttal. You do NOT write any reply text. You compare the authors' draft reply with the reviewer's concerns "
             "and with how similar concerns were handled in past accepted papers (numbered precedents, with what happened to the reviewer's score). "
             "List up to 3 gaps (up to 5 when the review has more than four concerns): places where the draft does not yet address a concern, or addresses it in a way that precedents suggest rarely works. "
             "Each gap is one short sentence that says what is missing or weak, not how to word it, and cites the precedents it is based on. "
             "If no draft is given, list what a reply should cover. Reply with JSON only: "
             "{\"gaps\": [{\"concern\": <1-based concern number>, \"gap\": \"<one sentence>\", \"precedents\": [<precedent numbers within that concern>]}]}.")

# With a draft, the coach only works on the concerns that the draft check did not mark as answered, so the two never contradict each other.
COACH_OPEN_SYS = ("You are the Response Coach for authors preparing a rebuttal. You do NOT write any reply text. A check found that the authors' draft does not yet fully answer "
                  "the concerns below. For each of them, at most 5 and the most important first, say in one short sentence what the draft still lacks, not how to word it, and cite the precedents "
                  "it is based on (numbered precedents show how similar concerns were handled in past accepted papers, with what happened to the reviewer's score). Reply with JSON only: "
                  "{\"gaps\": [{\"concern\": <the concern number as given>, \"gap\": \"<one sentence>\", \"precedents\": [<precedent numbers within that concern>]}]}.")

def retrieve(query, k=5, method="hybrid_rerank", url=None, exclude_papers=None):
    """exclude_papers: OpenReview ids whose own concerns must not come back (a built-in example taken from the library)."""
    q = dict(query=query, method=method, k=k)
    if exclude_papers: q["exclude_papers"] = list(exclude_papers)
    body = json.dumps(q).encode()
    check_offline(url or RETR_URL)   # the query is a concern from the review: offline it stays on the local network
    r = urllib.request.Request((url or RETR_URL) + "/search", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        d = json.loads(resp.read().decode())
    if "error" in d: raise RuntimeError(d["error"])
    return d["results"], d.get("latency_ms", 0.0)

def parse_concerns(backend, review):
    out = parse_json(chat(backend, [{"role": "system", "content": PARSE_SYS}, {"role": "user", "content": review[:12000]}], max_tokens=3000))
    if not (out or {}).get("concerns"):   # one retry with a fresh sample before the whole-review fallback
        out = parse_json(chat(backend, [{"role": "system", "content": PARSE_SYS}, {"role": "user", "content": review[:12000]}], max_tokens=3000, sample=1))
    cs = []; seen = set()
    for c in (out or {}).get("concerns", [])[:MAX_CONCERNS]:
        t = c.get("type") if c.get("type") in TYPES else "other"
        q = (c.get("query") or c.get("span") or "").strip()
        if q and q.lower() not in seen: seen.add(q.lower()); cs.append(dict(span=(c.get("span") or "").strip(), type=t, query=q))
    if not cs: cs = [dict(span="", type="other", query=review[:600])]
    return cs

def locate(review, concerns):
    """Non-overlapping (start, end, concern index) spans for highlighting; spans the model quoted loosely are matched case-insensitively."""
    spans = []
    low = review.lower()
    for i, c in enumerate(concerns):
        s = c["span"]
        if not s: continue
        j = review.find(s)
        if j < 0: j = low.find(s.lower())
        if j < 0: continue
        spans.append((j, j + len(s), i))
    spans.sort(); out = []; last = 0
    for a, b, i in spans:
        if a >= last: out.append((a, b, i)); last = b
    return out

def coach(backend, review, draft, concerns, precs, status=None):
    """status: the draft check's mark per concern (resolved / partial / unresolved), or None when there is no draft or no check."""
    todo = None if status is None else {i for i, s in enumerate(status) if s != "resolved"}
    if todo is not None and not todo: return []
    u = "=== Reviewer's review ===\n" + review[:REVIEW_MAX] + "\n\n=== Authors' draft reply ===\n" + (draft.strip()[:REPLY_MAX] or "(no draft yet)") + "\n"
    for i, (c, ps) in enumerate(zip(concerns, precs), 1):
        if todo is not None and i - 1 not in todo: continue
        mark = "" if todo is None else " (not answered yet)" if status[i - 1] == "unresolved" else " (answered only in part)"
        u += f"\n=== Concern {i} [{LABEL[c['type']]}]{mark}: {c['query']} ===\n"
        for j, p in enumerate(ps, 1):
            sc = {"raised": "reviewer raised the score", "unchanged": "reviewer kept the score", "lowered": "reviewer lowered the score"}.get(p.get("score_change"), "score change unknown")
            u += f"Precedent {j} ({p['conf'].upper()} {p['year']}; {sc}): reply = {p['response'][:260]} | strategies: {', '.join(p['strategies'])}\n"
    u += "\nReturn the JSON now."
    d = parse_json(chat(backend, [{"role": "system", "content": COACH_SYS if todo is None else COACH_OPEN_SYS}, {"role": "user", "content": u}], max_tokens=900)) or {}
    gaps = []
    for g in d.get("gaps", [])[:5]:
        ci = -1
        try:
            ci = int(g.get("concern", 0)) - 1
            refs = [(ci, int(x) - 1) for x in g.get("precedents", [])[:2] if 0 <= ci < len(precs) and 0 <= int(x) - 1 < len(precs[ci])]
        except Exception: refs = []
        gaps.append(dict(gap=str(g.get("gap", "")).strip(), refs=refs, concern=ci if 0 <= ci < len(concerns) else -1))
    return [g for g in gaps if g["gap"] and (todo is None or g["concern"] in todo)]

def run(backend, label, review, draft, k=5, log=lambda s: None):
    """Returns a dict with concerns, precs (per concern), panel, ac, gaps, timings."""
    import time
    t0 = time.time(); tm = {}
    log("Parsing concerns"); concerns = parse_concerns(backend, review); tm["parse"] = time.time() - t0
    log("Retrieving precedents"); t1 = time.time()
    with ThreadPoolExecutor(min(len(concerns), 6)) as ex: res = list(ex.map(lambda c: retrieve(c["query"], k), concerns))
    precs = [r[0] for r in res]; tm["retrieve"] = time.time() - t1
    flat, seen = [], set()   # panel sees the top precedents of each concern, without repeats
    for ps in precs:
        for p in ps[:2]:
            if p["uid"] not in seen: seen.add(p["uid"]); flat.append(p)
    flat = flat[:6]
    row = dict(review_text=review, author_response=draft.strip())
    setting = "B" if draft.strip() else "A"
    log("Simulating reviewer panel"); t2 = time.time()
    def one(p): return chat(backend, reviewer_messages(row, setting, flat, True, persona=p), max_tokens=300)
    def coach_job(): return coach(backend, review, draft, concerns, precs)
    with ThreadPoolExecutor(4) as ex:
        fc = ex.submit(coach_job); texts = list(ex.map(one, PERSONAS))
        panel = {}
        for p, tx in zip(PERSONAS, texts):
            d = parse_json(tx) or {}
            panel[p] = dict(prob=prob(tx), reaction=str(d.get("reaction", "")).strip())
        ok = all(v["prob"] is not None for v in panel.values())
        ac_text = chat(backend, ac_messages(row, dict(zip(PERSONAS, texts)), flat, True), max_tokens=400) if ok and setting == "B" else None
        gaps = fc.result()
    tm["panel_ac_coach"] = time.time() - t2
    ac = parse_json(ac_text) if ac_text else None
    if ac and ac.get("prob_raised") is not None: ac_prob = min(100.0, max(0.0, float(ac["prob_raised"]))) / 100
    else: ac_prob = (sum(v["prob"] for v in panel.values()) / 3) if ok else None
    tm["total"] = time.time() - t0
    return dict(concerns=concerns, precs=precs, panel=panel, ac=dict(prob=ac_prob, verdict=(ac or {}).get("verdict", "")), gaps=gaps, timings=tm, backend=label)


def _log_run(label, review, draft, concerns, cfg=None):
    """Keeps every web run (review, draft, parsed concerns, module configuration) next to the LLM cache, so a parse that looks off can be examined afterwards."""
    if os.environ.get("RD_LOG_RUNS") == "0": return
    try:
        import time
        root = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "web_runs.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(t=time.time(), model=label, review=review, draft=draft, concerns=concerns, pipeline=cfg), ensure_ascii=False) + "\n")
    except Exception: pass


# ---- default implementations of the seven slots (see registry.py for the contract of each) ----

@R.register("analyst", "llm_split", "One LLM call splits the review into concerns with a verbatim span, a type and a self-contained query.")
def _analyst_llm_split(backend, review, **p): return parse_concerns(backend, review)

@R.register("analyst", "whole_review", "No parsing: the whole review (first 600 characters) is one query. A baseline for the analyst.")
def _analyst_whole(backend, review, **p): return [dict(span="", type="other", query=review[:600])]

@R.register("retriever", "server", "HTTP retrieval service over the precedent library; params: method (random, bm25, dense, hybrid, hybrid_rerank), k, url.")
def _retriever_server(query, method="hybrid_rerank", k=5, url=None, exclude_papers=None, **p): return retrieve(query, k, method, url, exclude_papers)

@R.register("selector", "round_robin", "Best precedent of every concern first, then the second best, without repeats, at most max(6, min(10, n_concerns + 3)).")
def _selector_rr(precs, concerns, **p):
    flat, seen = [], set()
    for rank in (0, 1):
        for ps in precs:
            if rank < len(ps) and ps[rank]["uid"] not in seen: seen.add(ps[rank]["uid"]); flat.append(ps[rank])
    return flat[:max(6, min(10, len(concerns) + 3))]

@R.register("panel", "personas", "Three role-played reviewers (skeptic, pragmatist, big-picture), one LLM call each, shown the selected precedents.")
def _panel_personas(backend, row, setting, flat, personas=None, extra="", **p):
    names = list(personas or PERSONAS)
    with ThreadPoolExecutor(len(names)) as ex:
        texts = list(ex.map(lambda q: chat(backend, reviewer_messages(row, setting, flat, True, persona=q, extra=extra), max_tokens=300), names))
    panel = {}
    for q, tx in zip(names, texts):
        d = parse_json(tx) or {}
        panel[q] = dict(prob=prob(tx), reaction=str(d.get("reaction", "")).strip())
    return dict(panel=panel, texts=dict(zip(names, texts)))

@R.register("area_chair", "llm_chair", "One LLM call reads the panel and the precedents and gives a probability and a verdict; without a draft, the mean of the panel.")
def _chair_llm(backend, row, setting, flat, pan, extra="", **p):
    panel, texts = pan["panel"], pan["texts"]
    ok = bool(panel) and all(v["prob"] is not None for v in panel.values())
    ac_text = chat(backend, ac_messages(row, texts, flat, True, extra=extra), max_tokens=400) if ok and setting == "B" else None
    ac = parse_json(ac_text) if ac_text else None
    if ac and ac.get("prob_raised") is not None: pr = min(100.0, max(0.0, float(ac["prob_raised"]))) / 100
    else: pr = (sum(v["prob"] for v in panel.values()) / len(panel)) if ok else None
    res = (ac or {}).get("resolution")
    return dict(prob=pr, verdict=(ac or {}).get("verdict", ""), resolution=res if res in ("fully_resolved", "partially_resolved", "partially_resolved_or_unresolved") else None)

@R.register("coach", "llm_gaps", "One LLM call lists what the draft leaves open, with the precedents that closed it. Never writes reply text.")
def _coach_gaps(backend, review, draft, concerns, precs, status=None, **p): return coach(backend, review, draft, concerns, precs, status)

@R.register("outlook", "rubric_lr", "An LLM rates ten dimensions of review and draft, a logistic regression trained on 2025 papers maps them to P(raise). Only with a draft.")
def _outlook_rubric(backend, review, draft, concerns=None, precs=None, **p): return rubric.score(backend, review, draft)

@R.register("outlook", "none", "No score outlook.")
def _outlook_none(backend, review, draft, concerns=None, precs=None, **p): return None

@R.register("outlook", "diagnostic", "Three parts instead of one number: prior from the review alone, per-concern check of the draft with quotes, pairwise comparison of the draft with reference replies (diagnose.py).")
def _outlook_diag(backend, review, draft, concerns=None, precs=None, previous=None, **p):
    import diagnose; return diagnose.diagnostic(backend, review, draft, concerns or [], precs or [], previous)


STATUS_WORD = {"resolved": "answered", "partial": "partly answered", "unresolved": "not answered"}

def reply_anchors(ms, draft, max_n=6, max_chars=900):
    """The locations of the paper that the reply itself cites ("see Table 3"), with their content, so a pointer is checked against the
    cited element and not only against what concern-based retrieval happened to find."""
    from manuscript import cited
    out, seen = [], set()
    for kind, label, _ in cited(draft or ""):
        if (kind, label) in seen or len(out) >= max_n: continue
        seen.add((kind, label))
        t = ms.anchor_text(kind, label, max_chars=max_chars)
        if t: out.append(f"[{kind} {label} cited in the reply]\n{t}")
        else: out.append(f"[{kind} {label} cited in the reply: not found in the parsed paper, unverified]")
    return "\n\n".join(out)

def ms_evidence(ms, concerns, k=3, max_chars=700, draft=None):
    """Per concern: the k passages of the manuscript that match it best, as one text block each (with page and anchors), plus the
    locations the draft cites (same block for every concern)."""
    out, cited_block = [], (reply_anchors(ms, draft) if ms is not None and draft else "")
    for c in concerns:
        ev = ms.evidence(c["query"], k=k, max_chars=max_chars) if ms is not None else []
        t = "\n\n".join(f"[p.{e['page']}{' ' + ', '.join(e['anchors']) if e['anchors'] else ''} | {e['section'][:60]}]\n{e['text']}" for e in ev)
        out.append(((t + "\n\n" + cited_block).strip() if cited_block else t, ev))   # concern passages first: they get the simulation's budget
    return out

SEV_SYS = ("You read a peer review split into numbered concerns. Mark each concern major (it bears on the paper's soundness, novelty or main claims, "
           "and the reviewer's score depends on it) or minor (presentation, clarity, small additions, typos, suggestions). "
           "Reply with JSON only: {\"major\": [<numbers of the major concerns>]}.")

def tag_severity(backend, review, concerns):
    """Adds c["major"] (True / False) to every concern; one call per review. Major concerns get precedents and weigh in the verdict."""
    lst = "\n".join(f"{i + 1}. {c['query']}" for i, c in enumerate(concerns))
    d = parse_json(chat(backend, [{"role": "system", "content": SEV_SYS}, {"role": "user", "content": f"Review:\n{review[:12000]}\n\nConcerns:\n{lst}"}], max_tokens=200)) or {}
    try: major = {int(x) - 1 for x in d.get("major", [])}
    except Exception: major = set()
    if not major: major = set(range(len(concerns)))   # unparsable: treat all as major (no concern is dropped)
    for i, c in enumerate(concerns): c["major"] = i in major
    return concerns

def sim_extra(concerns, evidence_texts, checks, per_concern=500):
    """Evidence block for the simulated reviewers and the AC: the step-2 verdicts (None: left out, for the ablation) and the paper passages."""
    lines = ["=== Check of the rebuttal against the paper, concern by concern ===" if checks is not None else "=== The reviewer's concerns ==="]
    for i, c in enumerate(concerns):
        sev = "" if "major" not in c else ("[major] " if c["major"] else "[minor] ")
        if checks is None: lines.append(f"{i + 1}. {sev}{c['query'][:220]}"); continue
        st = STATUS_WORD.get((checks[i] if i < len(checks) else {}).get("status"), "not checked")
        lines.append(f"{i + 1}. {sev}[{st}] {c['query'][:220]}")
    if any(evidence_texts):
        lines.append("\n=== Passages of the paper for these concerns ===")
        for i, t in enumerate(evidence_texts):
            if t: lines.append(f"Concern {i + 1}:\n" + "\n".join(p[:per_concern // 3] for p in t.split("\n\n")[:3]))   # a share for each passage
    return "\n".join(lines)

PREC_KEEP = ["uid", "paper", "conf", "year", "type", "concern", "response", "strategies", "score_change", "outcome"]

def _year(y):
    try: y = int(y)
    except Exception: return None
    return y if 1990 <= y <= 2100 else None

def _prev(previous, hist):
    """The round to compare with: the latest earlier round of the history, else a well-formed legacy previous={status, prob}."""
    import simulate as SIM
    if hist: return dict(status=hist[-1]["status"], prob=hist[-1]["prob"], mode=hist[-1].get("mode") or "")
    if not isinstance(previous, dict): return {}
    st = previous.get("status"); st = [s for s in st if isinstance(s, str) and s in SIM.STATUS_WORD][:40] if isinstance(st, list) else []
    try: pb = None if previous.get("prob") is None else min(1.0, max(0.0, float(previous["prob"])))
    except Exception: pb = None
    return dict(status=st, prob=pb)

def reuse_ok(reuse):
    """Concerns and precedents of Round 1, sent back by the page for a later round of the same review, checked and reduced to plain fields.
    Returns (concerns, precs) or None when anything is missing or malformed (the round then runs extraction and retrieval again)."""
    try:
        cs, ps = reuse["concerns"], reuse["precs"]
        if not (isinstance(cs, list) and isinstance(ps, list) and 0 < len(cs) == len(ps) <= MAX_CONCERNS): return None
        concerns = [dict(span=str(c.get("span") or "")[:600], type=c["type"] if c.get("type") in TYPES else "other", query=str(c["query"])[:600], **({"major": c["major"]} if isinstance(c.get("major"), bool) else {})) for c in cs]
        precs = []
        for lst in ps:
            if not isinstance(lst, list) or len(lst) > 10: return None
            precs.append([dict(uid=str(u["uid"])[:120], paper=str(u.get("paper") or "")[:40], conf=str(u.get("conf") or "")[:20], year=_year(u.get("year")),
                               type=str(u.get("type") or "other")[:60], concern=str(u.get("concern") or "")[:1500], response=str(u.get("response") or "")[:3000],
                               strategies=[str(x)[:60] for x in (u.get("strategies") or [])][:8], score_change=u.get("score_change") if u.get("score_change") in ("raised", "unchanged", "lowered") else None,
                               outcome=str(u.get("outcome") or "")[:60]) for u in lst])
        return (concerns, precs) if all(c["query"].strip() for c in concerns) else None
    except Exception:
        return None

def _mentioned(ms, kind, label):
    """Whether the paper's own text refers to this table or figure (e.g. "Figure 3b", "Fig. 3"), so it exists even if no caption was parsed."""
    pat = re.compile(r"\b(?:%s)\s*%s(?!\d|\.\d)" % ("Table|Tab\\." if kind == "table" else "Figure|Fig\\.", re.escape(str(label))), re.I)
    return any(pat.search(getattr(c, "text", None) or (c.get("text", "") if isinstance(c, dict) else "")) for c in ms.chunks)

def pointers(ms, text):
    """Locations the text cites (Table 3, Section 4.2, ...) and whether the paper has them. With a plain-text parse, a table, figure or
    equation that is not found is unknown (None), not missing: pypdf does not see captions reliably."""
    out, seen = [], set()
    for p in ms.check_pointers(text or ""):
        key = (p["kind"], p["label"])
        if key in seen or len(str(p["label"])) > 12 or re.fullmatch(r"[Rr]\d+|[a-z]", str(p["label"])): continue   # "Table R1": a table inside the rebuttal itself, not a pointer into the paper
        seen.add(key)
        if not p["exists"] and p["kind"] in ("table", "figure") and _mentioned(ms, p["kind"], p["label"]): p["exists"] = True   # caption missed by the parser, but the paper refers to it
        if not p["exists"] and ms.source != "mineru" and p["kind"] != "section": p["exists"] = None
        out.append(p)
    return out

def stream(backend, label, review, draft, k=None, cfg=None, previous=None, manuscript=None, history=None, reuse=None, exclude_papers=None, simulator=None, this_round=None):
    """The pipeline as a chain of replaceable modules (registry.py); yields one event per stage so the web UI can fill in progressively."""
    # With a manuscript (Manuscript object, parsed once per upload): step 2 checks every concern against the paper passages and the
    # precedents of that concern, and step 3 (the review simulation, simulate.py) reads those verdicts and passages and, from Round 2 on,
    # the earlier rounds (history). Retrieval never uses the paper. reuse: Round 1's concerns and precedents for a later round of the same review.
    import time
    cfg = cfg or R.config()
    if k is not None: cfg["retriever"]["k"] = k
    if previous: cfg["outlook"]["previous"] = previous
    if exclude_papers and cfg["retriever"]["impl"] == "server": cfg["retriever"]["exclude_papers"] = list(exclude_papers)
    def mod(slot):
        fn, p, bk = R.get(slot, cfg); b = bk or backend
        return (lambda *a: fn(b, *a, **p)) if slot not in ("retriever", "selector") else (lambda *a: fn(*a, **p))
    t0 = time.time(); tm = {}
    reused = reuse_ok(reuse) if (manuscript is not None and reuse) else None
    import simulate as SIM
    hist = SIM.clean_history(history)   # validated before any model call
    prev = _prev(previous, hist)
    yield dict(type="start", mode=((simulator or SIM.default()) if manuscript is not None else None), model=label, has_draft=bool(draft.strip()), pipeline={s: cfg[s]["impl"] for s in R.SLOTS}, round=this_round, reused=bool(reused))
    if reused: concerns, precs = reused
    else: concerns = mod("analyst")(review)
    tm["parse"] = time.time() - t0
    spans = locate(review, concerns)
    _log_run(label, review, draft, concerns, cfg)
    yield dict(type="concerns", concerns=[dict(c, label=LABEL[c["type"]], family=FAMILY.get(c["type"], 7)) for c in concerns], spans=[list(s) for s in spans])
    t1 = time.time()
    if reused: lat = 0.0
    else:
        retr = mod("retriever")
        with ThreadPoolExecutor(min(len(concerns), 6)) as ex: res = list(ex.map(lambda c: retr(c["query"]), concerns))
        precs = [r[0] for r in res]; lat = max(r[1] for r in res)
    tm["retrieve"] = time.time() - t1
    keep = PREC_KEEP
    yield dict(type="precedents", items=[[dict({f: p.get(f) for f in keep}, label=LABEL.get(p["type"], p["type"])) for p in ps] for ps in precs],
               latency_ms=lat, reused=bool(reused))
    flat = mod("selector")(precs, concerns)
    row = dict(review_text=review, author_response=draft.strip()); setting = "B" if draft.strip() else "A"
    t2 = time.time()
    if manuscript is not None:
        import diagnose
        evs = ms_evidence(manuscript, concerns, draft=draft)
        yield dict(type="evidence", items=[[dict(idx=e["idx"], page=e["page"], section=e["section"], anchors=e["anchors"], kind=e["kind"], text=e["text"][:400]) for e in ev] for _, ev in evs])
        checks = diagnose.check(backend, review, draft, concerns, evidence=[t for t, _ in evs], precs=precs) if setting == "B" else []
        # major / minor tag per concern (one call per review, kept on the concerns so later rounds that reuse them do not call again);
        # the UI groups concerns by it, and sim_extra already marks [major] / [minor] when the tag is present
        if checks and any("major" not in c for c in concerns):
            try: tag_severity(backend, review, concerns)
            except Exception: pass
        for i, c in enumerate(checks):
            c["pointers"] = pointers(manuscript, c.get("quote") or "")
            if i < len(concerns) and "major" in concerns[i]: c["severity"] = "major" if concerns[i]["major"] else "minor"
        # flips compare concern by concern, so only when this round checks the same concerns as the earlier one
        same = bool(reused) or not hist
        flips = [] if not same else [dict(concern=i, before=prev["status"][i], after=c["status"]) for i, c in enumerate(checks)
                 if i < len(prev.get("status") or []) and prev["status"][i] != c["status"]]
        yield dict(type="checks", checks=checks, coverage=diagnose.coverage(checks) if checks else None, flips=flips,
                   pointers=pointers(manuscript, draft), parser=manuscript.source)
        tm["check"] = time.time() - t2
        rnd = this_round or ((hist[-1]["round"] + 1) if hist else 1)
        sim = SIM.run(simulator, backend, review, draft, concerns, flat, checks, [t for t, _ in evs], hist, cfg, this_round=rnd,
                      manuscript=manuscript, precedents=precs, title=getattr(manuscript, "title", "") or "")
        yield dict(type="panel", panel=sim["panel"], mode=sim["mode"], kind=sim["kind"])
        ac = sim["ac"]
        same_mode = not prev.get("mode") or prev["mode"] == sim["mode"]   # a change in chance means little across two different judges
        delta = (ac["prob"] - prev["prob"]) if same_mode and ac["prob"] is not None and prev.get("prob") is not None else None
        yield dict(type="ac", prob=ac["prob"], verdict=ac["verdict"], resolution=ac.get("resolution"), delta=delta, mode=sim["mode"], kind=sim["kind"], **({"review": ac["review"]} if ac.get("review") else {}))
        tm["total"] = time.time() - t0
        yield dict(type="done", timings=tm, state=dict(round=rnd, mode=sim["mode"], kind=sim["kind"], status=[c["status"] for c in checks], prob=ac["prob"], verdict=ac["verdict"],
                                                       reactions={k: v.get("reaction", "") for k, v in sim["panel"].items()}))
        return
    with ThreadPoolExecutor(3) as ex:
        rb = ex.submit(mod("outlook"), review, draft, concerns, precs) if setting == "B" else None
        def coach_after_check():
            status = None
            if rb is not None:
                try: status = [c["status"] for c in rb.result()["checks"]]
                except Exception: status = None   # no check available: the coach reads the draft on its own
            return mod("coach")(review, draft, concerns, precs, status)
        fc = ex.submit(coach_after_check)
        pan = mod("panel")(row, setting, flat)
        tm["panel"] = time.time() - t2
        yield dict(type="panel", panel=pan["panel"])
        ac = mod("area_chair")(row, setting, flat, pan)
        yield dict(type="ac", prob=ac["prob"], verdict=ac["verdict"])
        if rb is not None:
            try: res_rb = rb.result()
            except Exception: res_rb = None
            if res_rb: yield dict(type=("diagnostic" if "checks" in res_rb else "rubric"), **res_rb)
        gaps = fc.result()
    yield dict(type="gaps", gaps=[dict(gap=g["gap"], refs=[list(r) for r in g["refs"]], concern=g.get("concern", -1)) for g in gaps])
    tm["total"] = time.time() - t0
    yield dict(type="done", timings=tm)
