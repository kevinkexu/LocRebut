"""Multi-agent review simulation behind one interface, with the memory of earlier rounds (the Dojo loop).

A simulator is a function registered by name:

    fn(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg) -> {"panel": {name: {prob, reaction}},
                                                                                         "ac": {"prob", "verdict", "resolution"}}

  review, reply      the reviewer's comments and the current reply
  concerns           [{span, type, query}] from concern extraction
  flat               the short list of precedents shown to the simulation (selector output)
  checks             per-concern verification against the manuscript [{concern, status, quote}]
  evidence_texts     per-concern manuscript passages as text
  history            earlier rounds, oldest first: [{round, reply, status, prob, verdict, reactions}] (see clean_history)
  cfg                the pipeline configuration (registry.config())

The default, "panel_ac", is the reviewer panel and area chair of registry.py, shown the paper check and the earlier rounds.
Published simulation methods are added with @register(name) and chosen with RD_SIMULATOR or the request's "simulator" field.
"""
import os
import registry as R

SIMS = {}
DEFAULT = os.environ.get("RD_SIMULATOR", "outcome_judge")   # the best mode on ICML 2026 (experiments/icml_eval.py, Table 2)
MAX_ROUNDS = 3          # earlier rounds the simulation reads (the most recent ones)
REPLY_CHARS = 1500      # characters of each earlier reply
REACT_CHARS = 300

def register(name, doc=""):
    def deco(fn): SIMS[name] = (fn, doc); return fn
    return deco

def get(name=None):
    name = name or DEFAULT
    if name not in SIMS: raise ValueError(f"unknown simulator {name!r}; available: {', '.join(SIMS)}")
    return SIMS[name][0]

def describe(): return {n: d for n, (_, d) in SIMS.items()}

STATUS_WORD = {"resolved": "answered", "partial": "partly answered", "unresolved": "not answered"}

def clean_history(h):
    """Earlier rounds as sent by the page, reduced to plain, bounded fields. Anything malformed is dropped."""
    out = []
    for r in (h if isinstance(h, list) else [])[-MAX_ROUNDS:]:
        if not isinstance(r, dict): continue
        try: rnd = int(r.get("round") or 0)
        except Exception: rnd = 0
        prob = r.get("prob")
        try: prob = None if prob is None else min(1.0, max(0.0, float(prob)))
        except Exception: prob = None
        reacts = r.get("reactions") if isinstance(r.get("reactions"), dict) else {}
        out.append(dict(round=rnd, reply=str(r.get("reply") or "")[:REPLY_CHARS],
                        status=[s for s in (r.get("status") if isinstance(r.get("status"), list) else []) if isinstance(s, str) and s in STATUS_WORD][:40],
                        prob=prob, verdict=str(r.get("verdict") or "")[:400],
                        reactions={str(k)[:20]: str(v)[:REACT_CHARS] for k, v in list(reacts.items())[:6]}))
    return [r for r in out if r["reply"].strip()]

def history_block(history, concerns, this_round):
    """Text block for the simulated reviewers and the area chair: what happened in the earlier rounds of this discussion."""
    if not history: return ""
    L = ["=== Earlier rounds of this discussion (oldest first) ===",
         "The authors revised their reply after each round. These are the earlier versions and how the panel reacted to them."]
    for r in history:
        L.append(f"\n--- Round {r['round']} ---\nReply (excerpt):\n{r['reply']}")
        if r["status"]:
            L.append("Check against the paper: " + "; ".join(f"concern {i + 1} {STATUS_WORD[s]}" for i, s in enumerate(r["status"]) if i < len(concerns)))
        for k, v in r["reactions"].items():
            if v: L.append(f"[{k}] {v}")
        if r["verdict"]: L.append(f"Area chair: {r['verdict']}" + (f" (chance of a raise {round(r['prob'] * 100)}%)" if r["prob"] is not None else ""))
    prev = history[-1]["round"]
    L.append(f"\nThis is Round {this_round}. Judge the current reply on its own merits, not on the fact that it was revised. "
             f"In your reaction, first say in a few words what changed since Round {prev}: which concern is now answered and which is still missing.")
    return "\n".join(L)

@register("panel_ac", "Three reviewer personas and an area chair (registry slots panel and area_chair), shown the paper check, the manuscript passages and the earlier rounds.")
def _panel_ac(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, **kw):
    import pipeline as P
    extra = P.sim_extra(concerns, evidence_texts, checks)
    hb = history_block(history, concerns, this_round)
    if hb: extra += "\n\n" + hb
    row = dict(review_text=review, author_response=reply.strip()); setting = "B"
    fn, p, bk = R.get("panel", cfg); pan = fn(bk or backend, row, setting, flat, extra=extra, **p)
    fn, p, bk = R.get("area_chair", cfg); ac = fn(bk or backend, row, setting, flat, pan, extra=extra, **p)
    return dict(panel=pan["panel"], ac=ac, resolution=ac.get("resolution"), raise_prob=ac.get("prob"), rationale=ac.get("verdict", ""))


# ---------------- the review-simulation modes evaluated in Table 2 (experiments/icml_eval.py holds the prompts: one source for app and eval) ----------------
# Every mode is called as fn(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="")
# and returns {"resolution": fully_resolved | partially_resolved | partially_resolved_or_unresolved, "raise_prob": float, "rationale": str}
# plus "panel" and "ac" for the page. The published methods (liang, agentreview, whole_paper) read only the paper, the review and the reply.
import threading, uuid
_E = None; _ELOCK = threading.Lock()
def _eval():
    global _E
    if _E is None:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "experiments"))
        import icml_eval as E
        _E = E
    return _E

def _case(review, reply, manuscript, title, history, concerns):
    E = _eval(); pid = "app-" + uuid.uuid4().hex[:12]
    text = "\n".join(c["text"] for c in manuscript.chunks) if manuscript is not None else ""
    with E._load: E._txt[pid] = text
    hb = history_block(history, concerns, (history[-1]["round"] + 1) if history else 1) if history else ""
    return dict(paper=pid, title=title or (getattr(manuscript, "title", "") or ""), review=review, reply=reply + ("\n\n" + hb if hb else ""))

def _out(r, who):
    res = r.get("res"); p = r.get("prob")
    word = {"fully_resolved": "The main concerns look answered.", "partially_resolved": "Some important concerns still look open.",
            "partially_resolved_or_unresolved": "The main concerns look unresolved."}.get(res, "No verdict.")
    ac = dict(prob=p, verdict=word, resolution=res)
    return dict(panel={who: dict(prob=p, reaction=word)}, ac=ac, resolution=res, raise_prob=p, rationale=word)

def _run(fn_name, modes, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=True, who="Judge"):
    E = _eval(); case = _case(review, reply, manuscript, title, history, concerns)
    import pipeline as P
    extra = P.sim_extra(concerns, evidence_texts, checks) if advisory else ""
    with _ELOCK:   # MODES and JUDGE are module state of the eval code
        E.MODES.clear(); E.MODES.update(modes); E.JUDGE.update(sample=0, temperature=0.0)
        try: r = getattr(E, fn_name)(backend, case, flat if advisory else [], extra)
        finally: E.MODES.clear()
    with E._load: E._txt.pop(case["paper"], None)
    return _out(r, who)

@register("outcome_judge", "Default. One judge reads the paper, the review and the reply, with Dojo's per-concern checks, major/minor tags and precedents as advisory evidence and the 5,000-character rebuttal context (Table 2: best macro-F1).")
def _outcome_judge(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_wholepaper_plus", {"cal"}, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, who="Outcome judge")

@register("whole_paper", "One LLM reads the paper, the review and the reply, nothing else from Dojo.")
def _whole_paper(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_wholepaper_plus", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Single reader")

@register("liang", "Liang et al. (2024) single-LLM reviewer, adapted to read the reply: paper, review and reply only.")
def _liang(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_liang", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Reviewer (Liang et al.)")

@register("agentreview", "AgentReview (EMNLP 2024) Phase III reviewer update, given the real reply: paper, review and reply only.")
def _agentreview(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_agentreview", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Reviewer (AgentReview)")

@register("calibrated_panel", "Multi-agent panel: one agent plays this reviewer, one argues the authors' side, an area chair decides on the major concerns.")
def _calibrated_panel(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_calpanel", {"noknn"}, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, who="Area chair")
