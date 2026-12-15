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
from agents import reviewer_messages, ac_messages, PERSONAS, prob as panel_prob, RES_DEF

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
UPDATE_HEAD = re.compile(r"^\W*(\**\s*)?(update|updated (review|score|rating|comments?)|edit|post[- ]?rebuttal|after (the )?rebuttal|after discussion|final (comment|remark|update))\b", re.I)
NEG = re.compile(r"\b(cannot|can't|can not|not|won't|will not|would|could|might|consider|considering|if|unless|maintain|keep|remain)\b", re.I)
RAISE_STMT = re.compile(r"(?P<pre>[^.!?\n]{0,30})\b(rais|increas|updat|upgrad|bump|chang|adjust)\w*\s+(my|the)\s+(overall\s+)?(score|rating|recommendation|review)", re.I)
HEDGE = re.compile(r"(\b(cannot|can not|not|would|could|might|may|consider\w*|if|unless|maintain\w*|keep|enough)\b|n't\b)", re.I)
KEEP_STMT = re.compile(r"\b(maintain|keep|retain)\w*\s+(my|the)\s+(original\s+|current\s+|initial\s+|positive\s+)?(overall\s+)?(score|rating|recommendation)|"
                       r"\b(score|rating|recommendation)\s+(remains?|stays?|is unchanged|will remain|unchanged)|"
                       r"(\bnot|n't|\bno need to)\b[^.]{0,40}?\b(change|raise|increase|update|modify|move)\w*\s+(my|the)\s+(overall\s+)?(score|rating|recommendation)", re.I)
def raise_confirmed_any(text):
    """True when some statement about the score is an unhedged raise. Directionless verbs (update, change, adjust) count only with an
    explicit increase "from X to Y"."""
    for m in RAISE_STMT.finditer(text or ""):
        after = text[m.end():m.end() + 80].split(".")[0]
        if HEDGE.search(m.group("pre")) or re.search(r"\b(if|unless|would|could)\b", after, re.I): continue
        if m.group(2).lower() in ("rais", "increas", "upgrad", "bump"): return True
        ft = re.search(r"from\s+(\d+(?:\.\d+)?)\D{0,30}?\bto\s+(\d+(?:\.\d+)?)", after)
        if ft and float(ft.group(2)) > float(ft.group(1)): return True
    return False
def raise_confirmed(ev):
    """True when the reviewer's last statement about a score change is an unhedged raise ("I have raised my score", "decided to increase")."""
    m = list(RAISE_STMT.finditer(ev or ""))
    return bool(m) and not HEDGE.search(m[-1].group("pre"))

def val(v): return v.get("value") if isinstance(v, dict) else v

PROSPECTIVE = re.compile(r"\?|\b(please|could you|can you|would you|i would like|i'd like|should (clarify|explain|discuss|provide))\b", re.I)
def leaky(sent):
    """A sentence that reports how the discussion went (or the score outcome). A question or request addressed to the authors that only
    mentions the rebuttal ("please clarify in the rebuttal") is a genuine concern and is kept."""
    if LEAK.search(sent) or KEEP_STMT.search(sent) or RAISE_STMT.search(sent): return True
    return bool(LOOKBACK.search(sent)) and not PROSPECTIVE.search(sent)

def clean_review(c):
    parts = []
    for k in FIELDS:
        v = val(c.get(k))
        if not isinstance(v, str) or not v.strip(): continue
        keep = []
        for line in v.split("\n"):
            if UPDATE_HEAD.match(line): break
            keep.append(" ".join(s for s in re.split(r"(?<=[.!?])\s+", line) if not leaky(s)))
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
            # raised vs kept from the reviewer's own post-rebuttal words: the acknowledgement note and the final justification.
            # An unhedged raise -> raised; an explicit keep and no raise -> kept; both or neither -> left out.
            ackn = [n for n in notes if kind(n) == "Rebuttal_Acknowledgement" and str(n["cdate"]) == str(ar["ack_cdate"])]
            post = " ".join(str(val(v)) for n in ackn for v in n["content"].values() if isinstance(val(v), str)) + " " + str(val(rv["content"].get("final_justification")) or "")
            up, keep = raise_confirmed_any(post), bool(KEEP_STMT.search(post))
            m = "raised" if up and not keep else "kept" if keep and not up else None
            if up and keep: st["raise_contradictory"] += 1
            reasons = " ".join(str(val(n["content"].get("reasons")) or "") for n in ackn).strip()
            out.append(dict(cid=f"{pid}:{ar['reviewer']}", paper=pid, title=acks[pid]["title"], reviewer=ar["reviewer"], review=review, reply=reply,
                            gold=ar["ack"], raise_gold={"raised": 1, "kept": 0}.get(m), final_rating_do_not_use=ar.get("rating"), ack_reasons=reasons))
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
              "`resolution`, what the reviewer will report: " + RES_DEF.replace("{", "{{").replace("}", "}}") + ". "
              "`prob_raised`: the probability, 0-100, that the reviewer raises the overall score. "
              "Reply with JSON only: {{\"resolution\": \"...\", \"prob_raised\": <integer>}}.")

JUDGE = dict(sample=0, temperature=0.0)
MODES = set()   # set per system from its name, e.g. "llm_whole_paper+cal+knn": the same options go to the baseline and to ours
# Prior for our default only (Ke 12-15): 66.9% fully_resolved among 22,590 ICML 2026 Rebuttal Acknowledgements on the 6,125 papers
# outside the 205 evaluation papers (icml26_ack.jsonl minus cases.jsonl; scratch prior.py). Baselines never get it.
CAL = (" Context: ICML 2026 rebuttals are limited to 5,000 characters, so authors can answer each concern only in a sentence or two. "
       "Reviewers know this. About two thirds of them report fully_resolved when their main concerns get a reasonable answer, and they "
       "choose a partial option only when an important concern is clearly left open.")
DEC = ("First list the reviewer's major concerns (those bearing on soundness, novelty or the main claims) that the rebuttal leaves unanswered. "
       "Then decide: none left -> fully_resolved; some left that the reviewer would follow up on -> partially_resolved; major issues that a short "
       "rebuttal cannot fix -> partially_resolved_or_unresolved. Reply with JSON only: "
       "{\"open_major\": [\"<short item>\", ...], \"resolution\": \"...\", \"prob_raised\": <integer>}.")

_KNN = {}
def knn_block(case, k=4):
    """Labelled ICML 2026 precedents: the k reviews most similar to this one (TF-IDF over review text) from OTHER papers, each with the
    rebuttal and what that reviewer reported. Leave-one-paper-out, so neither this paper nor this reviewer is ever retrieved."""
    if not _KNN:
        from sklearn.feature_extraction.text import TfidfVectorizer
        cs = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
        v = TfidfVectorizer(stop_words="english", sublinear_tf=True, max_features=50000)
        _KNN.update(cases=cs, vec=v, X=v.fit_transform([c["review"] for c in cs]))
    cs = _KNN["cases"]; sims = (_KNN["X"] @ _KNN["vec"].transform([case["review"]]).T).toarray().ravel()
    out = []
    for i in sims.argsort()[::-1]:
        if cs[i]["paper"] == case["paper"]: continue
        c = cs[i]; rs = {1: "raised the score", 0: "kept the score"}.get(c.get("raise_gold"), "score change not stated")
        out.append(f"--- Example {len(out) + 1} ---\nReview (excerpt): {c['review'][:600]}\nRebuttal (excerpt): {c['reply'][:600]}\n"
                   f"The reviewer reported: {c['gold']}; {rs}.")
        if len(out) == k: break
    return "=== Similar ICML 2026 reviews from other papers, the rebuttal and what the reviewer reported ===\n" + "\n".join(out) + "\n\n"

def judge(be, u, paper_phrase, case):
    sysm = DIRECT_SYS.format(paper=paper_phrase)
    if "cal" in MODES: sysm = sysm.replace("Predict how the reviewer", CAL.strip() + " Predict how the reviewer")
    if "dec" in MODES: sysm = sysm[:sysm.index("Reply with JSON only")] + DEC
    if "knn" in MODES: u = knn_block(case) + u
    d = parse_json(chat(be, [{"role": "system", "content": sysm}, {"role": "user", "content": u}], max_tokens=500 if "dec" in MODES else 200, **JUDGE)) or {}
    res = d.get("resolution") if d.get("resolution") in RES3 else None
    try: p = min(100.0, max(0.0, float(d["prob_raised"]))) / 100
    except Exception: p = None
    return dict(res=res, prob=p)
def _direct(be, case, with_paper):
    u = ""
    if with_paper: u += f"=== Paper (text extracted from the PDF) ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n"
    u += f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\nReturn the JSON now."
    return judge(be, u, ", together with the paper itself" if with_paper else "", case)

def res_from_checks(checks):
    """Review-level class from the per-concern verdicts of step 2 (rule fixed before any result was seen):
    every concern answered -> fully; at least half of the concern weight answered (answered 1, partly 0.5) -> partially; else unresolved."""
    if not checks: return None
    if all(c["status"] == "resolved" for c in checks): return "fully_resolved"
    return "partially_resolved" if diagnose.coverage(checks) >= 0.5 else "partially_resolved_or_unresolved"

def _wp_precs_only(be, case, k=3):
    concerns = pipeline.parse_concerns(be, case["review"]); pipeline.tag_severity(be, case["review"], concerns)
    precs = [pipeline.retrieve(c["query"], k=k, method="hybrid")[0] if c["major"] else [] for c in concerns]
    return sim_wholepaper_plus(be, case, pipeline._selector_rr(precs, concerns), "")

def _dojo(be, case, with_precs=True, k=3, sim="personas_ac", with_check=True, with_extract=True, with_sev=False):
    """Rebuttal Dojo: concerns -> precedents (concern text only) -> per-concern check against the paper -> review simulation.
    The review-level class is the simulation's own output (the AC's `resolution`); res_rule keeps the rule over the checks for reference.
    Ablations: with_check=False gives the simulation the concern list without verdicts; with_extract=False (implies no check) treats the
    whole review as one query, as the `whole_review` analyst does; with_precs=False drops the precedents."""
    ms = ms_of(case["paper"])   # load before any paid call
    if with_extract: concerns = pipeline.parse_concerns(be, case["review"])
    else: concerns, with_check = [dict(span="", type="other", query=case["review"][:600])], False
    if with_sev and with_extract: pipeline.tag_severity(be, case["review"], concerns)
    precs = [pipeline.retrieve(c["query"], k=k, method="hybrid")[0] if c.get("major", True) else [] for c in concerns] if with_precs else [[] for _ in concerns]
    evs = pipeline.ms_evidence(ms, concerns, k=3 if with_extract else 6, draft=case["reply"])
    checks = diagnose.check(be, case["review"], case["reply"], concerns, evidence=[t for t, _ in evs], precs=precs if with_precs else None) if with_check else None
    extra = "" if not with_extract and sim == "wpplus" else pipeline.sim_extra(concerns, [t for t, _ in evs], checks) if with_extract else \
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
             "Resolution: <fully_resolved | partially_resolved | partially_resolved_or_unresolved>  # what you report about the authors' response: " + RES_DEF + "\n"
             "Raise probability: <integer 0-100>  # probability that you raise your overall score after the response")

def _parse_adapted(t):
    # also accept the two lines written as JSON keys ("Resolution": "fully_resolved"), which some models (Qwen4) do
    m = re.search(r"Resolution\"?:\s*\**\s*\"?(fully_resolved|partially_resolved_or_unresolved|partially_resolved)(?![A-Za-z_])", t or "")
    q = re.search(r"Raise probability\"?:\s*\**\s*\"?(\d{1,3})(?![\d.])", t or "")
    p = int(q.group(1)) if q else None
    return dict(res=m.group(1) if m else None, prob=p / 100 if p is not None and p <= 100 else None, text=t or "")   # text: shown by the app only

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
    return _parse_adapted(chat(be, [{"role": "user", "content": u}], max_tokens=3000))

HOLISTIC_NOTE = ("The block below comes from a strict automated checker that went through the review concern by concern. Use it as advisory "
                 "evidence only: decide yourself which concerns are major for this reviewer, and remember that reviewers report fully_resolved "
                 "when the major concerns are answered even if minor points are only partly answered.")

def sim_wholepaper_plus(be, case, flat, extra):
    """The llm_whole_paper prompt, unchanged, with the Dojo outputs appended as one advisory block after the rebuttal."""
    u = f"=== Paper (text extracted from the PDF) ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n"
    u += f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\n"
    blk = []
    if extra: blk.append(f"{HOLISTIC_NOTE}\n{extra}")
    if flat: blk.append("Similar concerns in past reviews and what happened:\n" + "\n".join(
        f"- {r.get('concern','')[:200]} | reply: {str(r.get('response',''))[:200]} | outcome: {r.get('score_change') or r.get('outcome') or ''}" for r in flat[:6]))
    if blk: u += "=== Advisory notes from Rebuttal Dojo ===\n" + "\n\n".join(blk) + "\n\n"
    u += "Return the JSON now."
    return judge(be, u, ", together with the paper itself", case)

# ---- Calibrated review panel: reviewer mirror + author advocate (one parallel round, major concerns only) -> precedent-calibrated area chair ----
LIMIT_CTX = ("ICML 2026 rebuttals are limited to 5,000 characters, so the authors could answer each concern only in a sentence or two; "
             "reviewers know this and judge whether the main points were answered, not whether every detail was proven.")
MIRROR_SYS = ("You are the reviewer who wrote the review below. Keep this reviewer's own standards, tone and confidence as they show in the review. "
              + LIMIT_CTX + " Read the authors' rebuttal. For each concern marked [major], decide whether it is now answered for you; minor ones do not "
              "decide your view. For every major concern still open, say whether a short follow-up could settle it (fixable) or not. "
              "Reply with JSON only: {{\"open_major\": [{{\"concern\": <number>, \"fixable\": true|false, \"why\": \"<short>\"}}], \"view\": \"<two sentences>\"}}.")
ADVOCATE_SYS = ("You argue the authors' side. " + LIMIT_CTX + " For each concern marked [major], show as strongly as the rebuttal and the paper passages "
                "honestly allow how it was answered; ignore minor nitpicks. Do not invent content that is not in the rebuttal or the paper. "
                "Reply with JSON only: {\"answered\": [{\"concern\": <number>, \"how\": \"<short>\"}], \"case\": \"<two sentences>\"}.")
PANEL_AC_SYS = ("You are the area chair. You read the paper, a review, the authors' rebuttal, a brief from a panelist who role-plays this reviewer and a "
                "brief from a panelist who argues the authors' side. " + LIMIT_CTX + " Decide holistically on the MAJOR concerns: fully_resolved if they "
                "were substantively answered even with minor gaps; partially_resolved if a major concern stays open but a follow-up could settle it; "
                "partially_resolved_or_unresolved if a major concern stays open that a short rebuttal cannot fix. The per-concern check and the "
                "labelled precedents are advisory. `prob_raised`: the probability, 0-100, that the reviewer raises the overall score. "
                "Reply with JSON only: {\"resolution\": \"...\", \"prob_raised\": <integer>}.")
GENERIC_SYS = ("You are a peer reviewer of this paper (not the author of the review). " + LIMIT_CTX + " For each concern marked [major], decide whether "
               "the rebuttal answers it. Reply with JSON only: {\"open_major\": [{\"concern\": <number>, \"fixable\": true|false, \"why\": \"<short>\"}], \"view\": \"<two sentences>\"}.")

def sim_calpanel(be, case, flat, extra):
    """Ablations via MODES: nomirror (a generic reviewer replaces the mirror), noadv (no advocate), noknn (no labelled precedents for the AC)."""
    base = f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\n{extra}\n\nReturn the JSON now."
    rev_sys = GENERIC_SYS if "nomirror" in MODES else MIRROR_SYS.replace("{{", "{").replace("}}", "}")
    jobs = [("Reviewer" if "nomirror" in MODES else "Reviewer (role-playing the author of this review)", rev_sys)]
    if "noadv" not in MODES: jobs.append(("Author advocate", ADVOCATE_SYS))
    def brief(j):
        t = chat(be, [{"role": "system", "content": j[1]}, {"role": "user", "content": base}], max_tokens=600, **JUDGE)
        return f"--- {j[0]} ---\n{(t or '').strip()[:1500]}"
    with ThreadPoolExecutor(2) as ex: briefs = list(ex.map(brief, jobs))
    u = (knn_block(case) if "noknn" not in MODES else "") + f"=== Paper (text extracted from the PDF) ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n"
    u += f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\n"
    u += "=== Panel briefs ===\n" + "\n".join(briefs) + f"\n\n=== Per-concern check (advisory) ===\n{extra}\n\nReturn the JSON now."
    d = parse_json(chat(be, [{"role": "system", "content": PANEL_AC_SYS}, {"role": "user", "content": u}], max_tokens=200, **JUDGE)) or {}
    res = d.get("resolution") if d.get("resolution") in RES3 else None
    try: p = min(100.0, max(0.0, float(d["prob_raised"]))) / 100
    except Exception: p = None
    return dict(res=res, prob=p, briefs=[_brief_view(j[0], b) for j, b in zip(jobs, briefs)])   # briefs: shown by the app only

def _brief_view(name, b):
    """A panel brief as the app shows it: who, the two-sentence view, and whether a major concern stays open for this panelist."""
    d = parse_json(b.split("---\n", 1)[-1]) or {}
    view = str(d.get("view") or d.get("case") or "").strip()
    holds = (len(d.get("open_major") or []) > 0) if "open_major" in d else None
    return (name, view, holds)

def sim_holistic(be, case, flat, extra):
    """One holistic judgement over paper, review and reply; the per-concern verdicts, paper passages and precedents are advisory."""
    u = f"=== Paper (text extracted from the PDF) ===\n{txt_of(case['paper'])[:PAPER_MAX]}\n\n"
    u += f"=== Review ===\n{case['review'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{case['reply'][:REPLY_MAX]}\n\n"
    if extra: u += f"=== Concern-by-concern check (advisory) ===\n{HOLISTIC_NOTE}\n{extra}\n\n"
    if flat:
        u += "=== Similar concerns in past reviews and what happened ===\n" + "\n".join(
            f"- {r.get('concern','')[:200]} | reply: {str(r.get('response',''))[:200]} | outcome: {r.get('score_change') or r.get('outcome') or ''}" for r in flat[:6]) + "\n\n"
    u += "Return the JSON now."
    d = parse_json(chat(be, [{"role": "system", "content": DIRECT_SYS.format(paper=", together with the paper itself")}, {"role": "user", "content": u}], max_tokens=200, **JUDGE)) or {}
    res = d.get("resolution") if d.get("resolution") in RES3 else None
    try:
        p = float(d["prob_raised"]); p = p / 100 if 0 <= p <= 100 else None
    except Exception: p = None
    return dict(res=res, prob=p)

SIMULATORS = {"calpanel": sim_calpanel, "wpplus": sim_wholepaper_plus, "holistic": sim_holistic, "personas_ac": sim_personas_ac, "single": sim_single, "agentreview": sim_agentreview, "liang": sim_liang}

SYSTEMS = {
    "llm_review_reply": lambda be, c: _direct(be, c, False),
    "llm_whole_paper": lambda be, c: _direct(be, c, True),
    "dojo_no_precedents": lambda be, c: _dojo(be, c, with_precs=False),
    "dojo": lambda be, c: _dojo(be, c),
    "dojo_no_check": lambda be, c: _dojo(be, c, with_check=False),
    "dojo_no_extract": lambda be, c: _dojo(be, c, with_extract=False),
    "dojo_holistic": lambda be, c: _dojo(be, c, sim="holistic"),
    "calpanel": lambda be, c: _dojo(be, c, sim="calpanel", with_sev=True),   # concern precedents inform the checks upstream; the AC gets labelled ICML precedents
    # ablations of the default mode (run with +cal): one component removed at a time
    "abl_no_check": lambda be, c: _dojo(be, c, sim="wpplus", with_sev=True, with_check=False),
    "abl_no_extract": lambda be, c: _dojo(be, c, sim="wpplus", with_extract=False),
    "abl_no_precedents": lambda be, c: _dojo(be, c, sim="wpplus", with_sev=True, with_precs=False),
    "abl_no_severity": lambda be, c: _dojo(be, c, sim="wpplus"),
    "wp_a": lambda be, c: _dojo(be, c, sim="wpplus", with_sev=True),                    # + verdicts, major/minor, precedents for major concerns
    "wp_b": lambda be, c: _dojo(be, c, sim="wpplus", with_sev=True, with_precs=False),  # + verdicts and major/minor, no precedents
    "wp_c": lambda be, c: _wp_precs_only(be, c),                                        # + precedents only
    "dojo_holistic_sev": lambda be, c: _dojo(be, c, sim="holistic", with_sev=True),
    # ablations and persuasion controls of the default (holistic) simulator, locked after the dev pilot
    "dojo_holistic_no_check": lambda be, c: _dojo(be, c, sim="holistic", with_check=False),
    "dojo_holistic_no_extract": lambda be, c: _dojo(be, c, sim="holistic", with_extract=False),
    "dojo_holistic_no_precedents": lambda be, c: _dojo(be, c, sim="holistic", with_precs=False),
    "dojo_holistic_no_reply": lambda be, c: _dojo(be, dict(c, reply="(The authors did not respond.)"), sim="holistic"),
    "dojo_holistic_irrelevant_reply": lambda be, c: _dojo(be, dict(c, reply=c.get("other_reply") or ""), sim="holistic"),
    # published baselines as their authors ran them: paper, review and reply only (no Dojo concerns, checks or precedents)
    "agentreview": lambda be, c: sim_agentreview(be, c, [], ""),
    "liang": lambda be, c: sim_liang(be, c, [], ""),
    "dojo_sim_agentreview": lambda be, c: _dojo(be, c, sim="agentreview"),
    "dojo_sim_liang": lambda be, c: _dojo(be, c, sim="liang"),
    "dojo_no_reply": lambda be, c: _dojo(be, dict(c, reply="(The authors did not respond.)")),
    "dojo_irrelevant_reply": lambda be, c: _dojo(be, dict(c, reply=c.get("other_reply") or "")),
}

def run(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    if a.seed is not None: random.Random(a.seed).shuffle(cases)   # pilot: a fixed random subset with the natural class mix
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
            k = int(name.split("@s")[1]) if "@s" in name else 0
            JUDGE.update(sample=k, temperature=0.7 if k else 0.0)
            MODES.clear(); MODES.update(name.split("@")[0].split("+")[1:])
            def one(c):
                try:
                    r = SYSTEMS[name.split("@")[0].split("+")[0]](be, c)
                    if r.get("res") is None and r.get("prob") is None: r["err"] = "no valid output"   # retried on the next run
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

# ---------------- follow-up localization: does the per-concern check flag the concerns the reviewer says are still open? ----------------
OPEN_JUDGE = ("A reviewer listed concerns about a paper, the authors replied, and the reviewer then wrote a short note on what remains open. Given the numbered "
              "concerns and that note, list the numbers of the concerns the note says are still open or only partly addressed. Use only the note. "
              "Reply with JSON only: {\"open\": [<numbers>]}.")
OPEN_LLM = ("You read a paper, a review split into numbered concerns, and the authors' rebuttal. Predict which concerns the reviewer will still consider "
            "open or only partly addressed after the rebuttal. Reply with JSON only: {\"open\": [<numbers>]}.")
def _nums(d, n):
    try: return {int(x) - 1 for x in (d or {}).get("open", []) if 1 <= int(x) <= n}
    except Exception: return None

def followup(a):
    """Gold: concerns the reviewer's own acknowledgement note names as open (judge reads the note only). Compared: the Dojo checker's
    partly / not verdicts, and a holistic whole-paper LLM asked for the same list. Pairs whose gold is not fully_resolved."""
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    be = a.backends.split(",")[0]
    pred = {}
    for l in open(os.path.join(D, "pred", f"dojo_holistic__{be}.jsonl")):
        r = json.loads(l)
        if not r.get("err"): pred[r["cid"]] = r
    todo = [c for c in cases if c["gold"] != "fully_resolved" and len(c.get("ack_reasons") or "") > 40 and c["cid"] in pred]
    if a.limit: todo = todo[:a.limit]
    def one(c):
        cs = pipeline.parse_concerns(be, c["review"]); n = len(cs)
        if n < 2 or len(pred[c["cid"]].get("checks") or []) != n: return None
        lst = "\n".join(f"{i + 1}. {x['query']}" for i, x in enumerate(cs))
        g = _nums(parse_json(chat(be, [{"role": "system", "content": OPEN_JUDGE}, {"role": "user", "content": f"Concerns:\n{lst}\n\nReviewer's note:\n{c['ack_reasons']}"}], max_tokens=200)), n)
        h = _nums(parse_json(chat(be, [{"role": "system", "content": OPEN_LLM}, {"role": "user", "content": f"=== Paper ===\n{txt_of(c['paper'])[:PAPER_MAX]}\n\n=== Concerns ===\n{lst}\n\n=== Rebuttal ===\n{c['reply'][:REPLY_MAX]}\n\nReturn the JSON now."}], max_tokens=200)), n)
        k = {i for i, v in enumerate(pred[c["cid"]]["checks"]) if v != "resolved"}
        return None if g is None or not g else dict(cid=c["cid"], n=n, gold=sorted(g), checker=sorted(k), llm=sorted(h) if h is not None else None)
    with ThreadPoolExecutor(a.workers) as ex: rows = [r for r in ex.map(one, todo) if r]
    def prf(key):
        tp = fp = fn = 0
        for r in rows:
            if r[key] is None: continue
            g, p = set(r["gold"]), set(r[key]); tp += len(g & p); fp += len(p - g); fn += len(g - p)
        P = tp / max(1, tp + fp); R = tp / max(1, tp + fn)
        return dict(precision=round(100 * P, 1), recall=round(100 * R, 1), f1=round(100 * 2 * P * R / max(1e-9, P + R), 1))
    base = sum(len(r["gold"]) for r in rows) / max(1, sum(r["n"] for r in rows))
    out = dict(pairs=len(rows), concerns=sum(r["n"] for r in rows), open_rate=round(100 * base, 1), checker=prf("checker"), holistic_llm=prf("llm"))
    json.dump(dict(summary=out, rows=rows), open(os.path.join(D, f"followup_{be}.json"), "w"), indent=1); print(json.dumps(out, indent=1))

def report(a):
    cases = [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
    if a.seed is not None: random.Random(a.seed).shuffle(cases)   # pilot: a fixed random subset with the natural class mix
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
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=8); ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args(); dict(build=build, run=run, report=report, followup=followup)[a.cmd](a)
