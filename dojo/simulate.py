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
DEFAULT = os.environ.get("RD_SIMULATOR", "outcome_judge")   # the best mode in the evaluation (experiments/icml_eval.py)
MAX_ROUNDS = 3          # earlier rounds the simulation reads (the most recent ones)
REPLY_CHARS = 1500      # characters of each earlier reply
REACT_CHARS = 300

META = {}   # name -> {label, doc, tag, order, kind, hidden}: what the page shows in the mode menu

def register(name, doc="", label=None, order=None, tag=None, kind="single", hidden=False):
    """Two signatures are accepted. The panel form above, or a judge
    fn(manuscript, review, reply, precedents, checks, history, **kw) -> {resolution, raise_prob (or prob), rationale (or verdict)},
    which gets backend, cfg, concerns, flat, evidence_texts and this_round as keywords when it asks for them."""
    def deco(fn):
        SIMS[name] = (fn, doc); META[name] = dict(label=label or name, doc=doc, tag=tag or "", kind=kind, hidden=hidden, order=100 + len(META) if order is None else order); return fn
    return deco

def default():
    if DEFAULT in SIMS: return DEFAULT
    return min((n for n in SIMS if not META[n]["hidden"]), key=lambda n: META[n]["order"])

def get(name=None):
    name = name or default()
    if name not in SIMS: raise ValueError(f"unknown simulator {name!r}; available: {', '.join(SIMS)}")
    return SIMS[name][0]

def describe(): return {n: d for n, (_, d) in SIMS.items()}

def modes():
    """The mode menu: best first, the default marked."""
    d = default()
    return [dict(name=n, label=META[n]["label"], doc=META[n]["doc"], tag=META[n]["tag"], default=(n == d)) for n in sorted(SIMS, key=lambda n: META[n]["order"]) if not META[n]["hidden"] or n == d]

def _prob(x):
    try: return None if x is None else min(1.0, max(0.0, float(x)))
    except Exception: return None

def run(name, backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, precedents=None, title=""):
    """Call a simulator of either signature; returns {"mode", "kind": "panel" or "single", "panel", "ac": {prob, verdict, resolution}}."""
    import inspect
    name = name or default(); fn = get(name)
    params = inspect.signature(fn).parameters
    anykw = any(p.kind == p.VAR_KEYWORD for p in params.values())
    if next(iter(params), "") == "backend":
        more = dict(manuscript=manuscript, title=title)
        out = fn(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=this_round, **{k: v for k, v in more.items() if anykw or k in params})
    else:
        extra = dict(backend=backend, cfg=cfg, concerns=concerns, flat=flat, evidence_texts=evidence_texts, this_round=this_round, title=title)
        out = fn(manuscript, review, reply, precedents, checks, history, **{k: v for k, v in extra.items() if anykw or k in params})
    out = out if isinstance(out, dict) else {}
    kind = META.get(name, {}).get("kind", "single")
    panel = out.get("panel") if kind == "panel" and isinstance(out.get("panel"), dict) else {}
    ac = out.get("ac") if isinstance(out.get("ac"), dict) else {}
    prob = _prob(out.get("raise_prob", ac.get("prob", out.get("prob"))))
    verdict = str(out.get("rationale") or ac.get("verdict") or out.get("verdict") or "")
    return dict(mode=name, kind="panel" if panel else "single", panel=panel, ac=dict(prob=prob, verdict=verdict, resolution=out.get("resolution") or ac.get("resolution"), **({"review": str(ac["review"])[:6000]} if ac.get("review") else {})))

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
                        prob=prob, verdict=str(r.get("verdict") or "")[:400], mode=str(r.get("mode") or "")[:40],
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
        if r["verdict"]: L.append(("Area Chair" if r["reactions"] else "Verdict") + f": {r['verdict']}" + (f" (chance of a raise {round(r['prob'] * 100)}%)" if r["prob"] is not None else ""))
    prev = history[-1]["round"]
    L.append(f"\nThis is Round {this_round}. Judge the current reply on its own merits, not on the fact that it was revised. "
             f"In your reaction, first say in a few words what changed since Round {prev}: which concern is now answered and which is still missing.")
    return "\n".join(L)

@register("panel_ac", "Three reviewer personas and an area chair (registry slots panel and area_chair), shown the paper check, the manuscript passages and the earlier rounds.", kind="panel", hidden=True)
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

def _open(checks, concerns):
    """The concerns the check still finds open, by their own words, for the verdict text of the judges that give no reasons."""
    out = []
    for i, c in enumerate(checks or []):
        if c.get("status") in ("partial", "unresolved") and i < len(concerns or []):
            q = " ".join(str(concerns[i].get("query") or "").split()[:12])
            if q: out.append(f"{q} ({STATUS_WORD[c['status']]})")
    return out

def _says(text):
    """The reviewer's own words from a free-text review (Liang et al., AgentReview), without the rating lines that are parsed separately."""
    import re
    t = re.split(r"\n\s*\**\s*(?:Resolution|Raise probability)\s*:", text or "")[0]
    m = re.search(r"Summary\s*:\s*(.+?)(?:<EOS>|$)", t, re.S)
    t = (m.group(1) if m else t).replace("```", "")
    r = re.search(r"reasons for rejection[\s:*\"]*(.+?)(?:\n\s*\**\s*4\.|$)", t, re.S | re.I)   # Liang et al.: the outline's reasons for rejection
    if r: t = "Reasons for rejection:\n" + r.group(1)
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    return t[:2400]

_TEX = {"le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "times": "×", "cdot": "·", "approx": "≈", "neq": "≠", "ne": "≠", "pm": "±", "to": "→",
        "rightarrow": "→", "infty": "∞", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ", "lambda": "λ",
        "mu": "μ", "sigma": "σ", "ell": "ℓ", "sim": "~", "in": "∈", "ldots": "…", "dots": "…", "%": "%"}

def _clean_review(text):
    """A simulated review as plain readable text: no rating lines, code fences, Markdown marks or LaTeX math markup."""
    import re
    t = re.split(r"\n\s*\**\s*(?:Resolution|Raise probability)\s*:", text or "")[0]
    t = t.replace("<EOS>", "").replace("```", "")
    t = re.sub(r"\\[()\[\]]", "", t)                                   # \( \) \[ \]
    t = re.sub(r"\$\$?([^$]{1,200}?)\$\$?", r"\1", t)                       # $x$ and $x$
    for _ in range(3): t = re.sub(r"\\(?:text|mathrm|mathbf|mathit|mathcal|textbf|textit|emph|operatorname)\s*\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\(?:frac)\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"\1/\2", t)
    t = re.sub(r"\\([A-Za-z]+|%)", lambda m: _TEX.get(m.group(1), m.group(1)), t)
    t = re.sub(r"[{}]", "", t)
    t = re.sub(r"\*\*([^*\n]+)\*\*|__([^_\n]+)__", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"(?m)^\s*#+\s*", "", t)
    t = re.sub(r"(?m)^(\s*)[*-]\s+", r"\1• ", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    return t[:6000]

def _out(r, who, checks=None, concerns=None):
    res = r.get("res"); p = r.get("prob")
    word = {"fully_resolved": "The main concerns look addressed.", "partially_resolved": "Some important concerns still look open.",
            "partially_resolved_or_unresolved": "The main concerns look unresolved."}.get(res, "No verdict.")
    review = _clean_review(r.get("text")) if r.get("text") else ""   # reviewer simulation: the full simulated review, folded on the page
    why = ""
    if not why and not review and res != "fully_resolved" and checks:
        op = _open(checks, concerns)
        if op: why = f"Coverage and citation verification still finds {len(op)} of {len(checks)} concerns not fully addressed."
    rationale = (word + " " + why).strip()
    panel = {}
    for name, view, holds in r.get("briefs") or []:
        name = {"Reviewer (role-playing the author of this review)": "Simulated Reviewer", "Author advocate": "Author Advocate"}.get(name, name)
        panel[name] = dict(prob=None if holds is None else (0.2 if holds else 0.8), reaction=view)
    ac = dict(prob=p, verdict=rationale, resolution=res, **({"review": review} if review else {}))
    return dict(panel=panel or {who: dict(prob=p, reaction=rationale)}, ac=ac, resolution=res, raise_prob=p, rationale=rationale)

def _run(fn_name, modes, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=True, who="Judge"):
    E = _eval(); case = _case(review, reply, manuscript, title, history, concerns)
    import pipeline as P
    extra = P.sim_extra(concerns, evidence_texts, checks) if advisory else ""
    with _ELOCK:   # MODES and JUDGE are module state of the eval code
        E.MODES.clear(); E.MODES.update(modes); E.JUDGE.update(sample=0, temperature=0.0)
        try: r = getattr(E, fn_name)(backend, case, flat if advisory else [], extra)
        finally: E.MODES.clear()
    with E._load: E._txt.pop(case["paper"], None)
    return _out(r, who, checks, concerns)

@register("outcome_judge", "Default. One judge reads the paper, the review and the reply, with LocRebut's per-concern checks, major/minor tags and precedents as advisory evidence and the 5,000-character rebuttal context (Table 2: best macro-F1).")
def _outcome_judge(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_wholepaper_plus", {"cal"}, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, who="Outcome judge")

@register("whole_paper", "One LLM reads the paper, the review and the reply, nothing else from LocRebut.")
def _whole_paper(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_wholepaper_plus", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Single reader")

@register("liang", "Liang et al. (2024) single-LLM reviewer, adapted to read the reply: paper, review and reply only.")
def _liang(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_liang", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Single-LLM Reviewer")

@register("agentreview", "AgentReview (EMNLP 2024) Phase III reviewer update, given the real reply: paper, review and reply only.")
def _agentreview(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_agentreview", set(), backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, advisory=False, who="Reviewer (AgentReview)")

@register("calibrated_panel", "Multi-agent panel: one agent plays this reviewer, one argues the authors' side, an area chair decides on the major concerns.")
def _calibrated_panel(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return _run("sim_calpanel", {"noknn"}, backend, review, reply, concerns, flat, checks, evidence_texts, history, manuscript, title, who="Area Chair")


# the mode menu of the page, best first (the evaluation's ranking; no scores are shown)
for _n, _label, _tag, _doc, _order, _kind in [
    ("outcome_judge", "LLM-as-a-Judge + Checks", "", "Reads the paper, the review, your reply and LocRebut's concern-by-concern coverage and citation verification, then predicts whether the reviewer will be satisfied.", 10, "single"),
    ("whole_paper", "LLM-as-a-Judge", "", "Reads only the paper, the review and your reply, without LocRebut's coverage and citation verification.", 20, "single"),
    ("calibrated_panel", "Multi-Agent Debate", "", "Watch a committee argue: one member role-plays your reviewer, one argues your side, and an area chair decides. It judges strictly.", 30, "panel"),
    ("agentreview", "AgentReview", "", "A simulated reviewer takes on the original reviewer's persona, as in AgentReview, and updates the review and score after your reply.", 40, "single"),
    ("liang", "Single-LLM Reviewer", "", "One simulated reviewer re-reads the paper with your reply and writes an updated review.", 50, "single")]:
    if _n in META: META[_n].update(label=_label, tag=_tag, doc=_doc, order=_order, kind=_kind)

# more simulation methods: RD_SIM_PLUGINS names modules (comma separated, on the Python path) that call @register when imported
for _m in filter(None, (x.strip() for x in os.environ.get("RD_SIM_PLUGINS", "").split(","))):
    __import__(_m)
