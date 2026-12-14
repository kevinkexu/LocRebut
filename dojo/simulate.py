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
DEFAULT = os.environ.get("RD_SIMULATOR", "panel_ac")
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
def _panel_ac(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1):
    import pipeline as P
    extra = P.sim_extra(concerns, evidence_texts, checks)
    hb = history_block(history, concerns, this_round)
    if hb: extra += "\n\n" + hb
    row = dict(review_text=review, author_response=reply.strip()); setting = "B"
    fn, p, bk = R.get("panel", cfg); pan = fn(bk or backend, row, setting, flat, extra=extra, **p)
    fn, p, bk = R.get("area_chair", cfg); ac = fn(bk or backend, row, setting, flat, pan, extra=extra, **p)
    return dict(panel=pan["panel"], ac=ac)
