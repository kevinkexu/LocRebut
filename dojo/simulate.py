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
DEFAULT = os.environ.get("RD_SIMULATOR")   # unset: the mode with the lowest order (the best in the evaluation)
MAX_ROUNDS = 3          # earlier rounds the simulation reads (the most recent ones)
REPLY_CHARS = 1500      # characters of each earlier reply
REACT_CHARS = 300

META = {}   # name -> {label, doc, order}: what the page shows in the mode menu

def register(name, doc="", label=None, order=None, tag=None):
    """Two signatures are accepted. The panel form above, or a judge
    fn(manuscript, review, reply, precedents, checks, history, **kw) -> {resolution, raise_prob (or prob), rationale (or verdict)},
    which gets backend, cfg, concerns, flat, evidence_texts and this_round as keywords when it asks for them."""
    def deco(fn):
        SIMS[name] = (fn, doc); META[name] = dict(label=label or name, doc=doc, tag=tag or "", order=100 + len(META) if order is None else order); return fn
    return deco

def default():
    if DEFAULT in SIMS: return DEFAULT
    return min(SIMS, key=lambda n: META[n]["order"])

def get(name=None):
    name = name or default()
    if name not in SIMS: raise ValueError(f"unknown simulator {name!r}; available: {', '.join(SIMS)}")
    return SIMS[name][0]

def describe(): return {n: d for n, (_, d) in SIMS.items()}

def modes():
    """The mode menu: best first, the default marked."""
    d = default()
    return [dict(name=n, label=META[n]["label"], doc=META[n]["doc"], tag=META[n]["tag"], default=(n == d)) for n in sorted(SIMS, key=lambda n: META[n]["order"])]

def _prob(x):
    try: return None if x is None else min(1.0, max(0.0, float(x)))
    except Exception: return None

def run(name, backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, precedents=None):
    """Call a simulator of either signature; returns {"mode", "kind": "panel" or "single", "panel", "ac": {prob, verdict, resolution}}."""
    import inspect
    name = name or default(); fn = get(name)
    params = inspect.signature(fn).parameters
    if next(iter(params), "") == "backend":
        out = fn(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=this_round)
    else:
        extra = dict(backend=backend, cfg=cfg, concerns=concerns, flat=flat, evidence_texts=evidence_texts, this_round=this_round)
        anykw = any(p.kind == p.VAR_KEYWORD for p in params.values())
        out = fn(manuscript, review, reply, precedents, checks, history, **{k: v for k, v in extra.items() if anykw or k in params})
    out = out if isinstance(out, dict) else {}
    if isinstance(out.get("panel"), dict) and out["panel"] and isinstance(out.get("ac"), dict):
        ac = out["ac"]; panel = out["panel"]
    else:
        ac = out.get("ac") if isinstance(out.get("ac"), dict) else out; panel = {}
    ac = dict(prob=_prob(ac.get("raise_prob", ac.get("prob"))), verdict=str(ac.get("rationale") or ac.get("verdict") or ""), resolution=ac.get("resolution"))
    return dict(mode=name, kind="panel" if panel else "single", panel=panel, ac=ac)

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
        if r["verdict"]: L.append(("Area chair" if r["reactions"] else "Verdict") + f": {r['verdict']}" + (f" (chance of a raise {round(r['prob'] * 100)}%)" if r["prob"] is not None else ""))
    prev = history[-1]["round"]
    L.append(f"\nThis is Round {this_round}. Judge the current reply on its own merits, not on the fact that it was revised. "
             f"In your reaction, first say in a few words what changed since Round {prev}: which concern is now answered and which is still missing.")
    return "\n".join(L)

@register("panel_ac", "Watch a panel argue: one reviewer mirrors yours, one advocates for you, and an area chair decides. It judges strictly.", label="Review Panel", tag="Rehearsal", order=30)
def _panel_ac(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1):
    import pipeline as P
    extra = P.sim_extra(concerns, evidence_texts, checks)
    hb = history_block(history, concerns, this_round)
    if hb: extra += "\n\n" + hb
    row = dict(review_text=review, author_response=reply.strip()); setting = "B"
    fn, p, bk = R.get("panel", cfg); pan = fn(bk or backend, row, setting, flat, extra=extra, **p)
    fn, p, bk = R.get("area_chair", cfg); ac = fn(bk or backend, row, setting, flat, pan, extra=extra, **p)
    return dict(panel=pan["panel"], ac=ac)

# more simulation methods: RD_SIM_PLUGINS names modules (comma separated, on the Python path) that call @register when imported
for _m in filter(None, (x.strip() for x in os.environ.get("RD_SIM_PLUGINS", "").split(","))):
    __import__(_m)
