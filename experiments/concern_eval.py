"""Per-concern evaluation on ICML 2026 (Table 2): does a method find which of the reviewer's concerns a reply leaves unanswered?

A. omission: real replies written as labelled blocks (W1, Q2, ...). One block is deleted (seeded), the remaining labels are renumbered,
   and the concerns that block answered (and no other block answers) must be flagged "not answered". False flags are counted on the
   untouched reply. Gold needs no annotation; the block-to-concern map is one LLM call on the original reply.
B. open issues: pairs the reviewer marked partially resolved. The reviewer's acknowledgement reasons say what is still open; two
   different model families map the reasons to the concern list and only the concerns both name are gold. Methods never see the reasons.

Every method gets the same concern list (extracted once from the review), the paper text, the review and the reply, and labels each
concern answered / partly / not. Usage:
  python3 concern_eval.py prep  [--limit N]          # segment, map blocks, choose deletions; write ce_A.jsonl and ce_B_todo.jsonl
  python3 concern_eval.py run   --systems a,b --part A|B [--limit N]
  python3 concern_eval.py score --part A|B
"""
import os, sys, re, json, argparse, random, collections, hashlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dojo"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm import chat, parse_json, REVIEW_MAX, REPLY_MAX
import diagnose, pipeline
import icml_eval as E

D = E.D; BE = "deepseek"
OUT = os.path.join(D, "concern_eval"); os.makedirs(OUT, exist_ok=True)
LABEL = re.compile(r"(?m)^(\W{0,4}(?:\*\*)?\s*\(?)(W|Q|Weakness|Question|Concern|Comment|C|R)(\s*\.?\s*)(\d+)\b")
STATUS = {"answered": "resolved", "partly": "partial", "not": "unresolved"}

def cases(): return [json.loads(l) for l in open(os.path.join(D, "cases.jsonl"), encoding="utf-8")]
def concerns_of(c): return pipeline.parse_concerns(BE, c["review"])
def numbered(cs): return "\n".join(f"{i + 1}. {x['query']}" for i, x in enumerate(cs))
def seed(cid): return int(hashlib.md5(cid.encode()).hexdigest()[:8], 16)

def segments(reply):
    ms = list(LABEL.finditer(reply))
    if len(ms) < 3: return None
    head = reply[:ms[0].start()]
    segs = [reply[m.start():(ms[i + 1].start() if i + 1 < len(ms) else len(reply))] for i, m in enumerate(ms)]
    return head, segs

def renumber(text):
    cnt = collections.Counter()
    def f(m):
        k = m.group(2).lower(); cnt[k] += 1
        return f"{m.group(1)}{m.group(2)}{m.group(3)}{cnt[k]}"
    return LABEL.sub(f, text)

MAP_SYS = ("A review was split into numbered concerns, and the authors' reply is split into numbered blocks. For each block, list the numbers "
           "of the concerns it answers (empty if none). Reply with JSON only: {\"blocks\": [[<concern numbers>], ...]} with one list per block, in order.")

def prep(a):
    random.seed(0); cs = [c for c in cases() if segments(c["reply"])]
    if a.limit: cs = sorted(cs, key=lambda c: seed(c["cid"]))[:a.limit]
    def one(c):
        con = concerns_of(c); n = len(con)
        if n < 2: return None
        head, segs = segments(c["reply"])
        blk = "\n\n".join(f"[Block {i + 1}]\n{s[:1500]}" for i, s in enumerate(segs))
        d = parse_json(chat(BE, [{"role": "system", "content": MAP_SYS}, {"role": "user", "content": f"Concerns:\n{numbered(con)}\n\nReply blocks:\n{blk}"}], max_tokens=600)) or {}
        try: m = [{int(x) - 1 for x in b if 1 <= int(x) <= n} for b in d.get("blocks", [])]
        except Exception: return None
        if len(m) != len(segs): return None
        cover = collections.Counter(i for b in m for i in b)
        cand = [j for j, b in enumerate(m) if b and all(cover[i] == 1 for i in b)]   # its concerns are answered only in this block
        if not cand: return None
        j = random.Random(seed(c["cid"])).choice(cand)
        pert = renumber(head + "".join(s for k, s in enumerate(segs) if k != j))
        return dict(cid=c["cid"], n=n, deleted=sorted(m[j]), answered_any=sorted(cover), reply_pert=pert)
    with ThreadPoolExecutor(a.workers) as ex: rows = [r for r in ex.map(one, cs) if r]
    with open(os.path.join(OUT, "A.jsonl"), "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    print(f"A: {len(cs)} segmented pairs, {len(rows)} usable (a block whose concerns no other block answers)")

# ---------------- methods: each returns one status per concern ----------------
PER_CONCERN_OUT = ("For each numbered concern, say whether the authors' reply answers it: answered, partly, or not. "
                   "Reply with JSON only: {\"status\": [\"answered\" | \"partly\" | \"not\", ...]} with one entry per concern, in order.")
ADAPT_CONCERN = ("\n\n## Added output section (for this evaluation)\nAfter the review, add one line per numbered concern listed above, exactly:\n"
                 "Concern <number>: <answered | partly | not>  # whether the authors' reply answers this concern")

def _parse_list(d, n):
    st = (d or {}).get("status")
    if not isinstance(st, list) or len(st) != n: return None
    return [STATUS.get(str(s).strip().lower()) for s in st]

def _parse_lines(t, n):
    out = [None] * n
    for m in re.finditer(r"Concern\s*(\d+)\s*:\s*\**\s*(answered|partly|not)\b", t or "", re.I):
        i = int(m.group(1)) - 1
        if 0 <= i < n: out[i] = STATUS[m.group(2).lower()]
    return out if all(out) else None

def m_dojo(c, con, reply):
    ms = E.ms_of(c["paper"])
    precs = [pipeline.retrieve(x["query"], k=3, method="hybrid")[0] for x in con]
    evs = pipeline.ms_evidence(ms, con, k=3, draft=reply)
    ch = diagnose.check(BE, c["review"], reply, con, evidence=[t for t, _ in evs], precs=precs)
    return [x["status"] for x in ch]

def m_whole(c, con, reply):
    u = (f"=== Paper (text extracted from the PDF) ===\n{E.txt_of(c['paper'])[:E.PAPER_MAX]}\n\n=== Review ===\n{c['review'][:REVIEW_MAX]}\n\n"
         f"=== The review's concerns, numbered ===\n{numbered(con)}\n\n=== Authors' reply ===\n{reply[:REPLY_MAX]}\n\nReturn the JSON now.")
    sysm = "You read a paper, a peer review of it and the authors' reply to the review. " + PER_CONCERN_OUT
    return _parse_list(parse_json(chat(BE, [{"role": "system", "content": sysm}, {"role": "user", "content": u}], max_tokens=400)), len(con))

def m_agentreview(c, con, reply):
    u = (f"=== Paper ===\n{E.txt_of(c['paper'])[:E.PAPER_MAX]}\n\n=== Your review (Reviewer 1) ===\n{c['review'][:REVIEW_MAX]}\n\n"
         f"=== Your concerns, numbered ===\n{numbered(con)}\n\n=== Author (to Reviewer 1) ===\n{reply[:REPLY_MAX]}\n\n=== AC ===\n{E.AR_AC_MSG}")
    return _parse_lines(chat(BE, [{"role": "system", "content": E.AR_REVIEWER + ADAPT_CONCERN}, {"role": "user", "content": u}], max_tokens=1200), len(con))

def m_liang(c, con, reply):
    u = (f'Your task now is to draft a high-quality review outline for a top-tier Machine Learning (ML) conference for a submission titled '
         f'"{c["title"]}":\n\n{E.txt_of(c["paper"])[:26000]}\n\n======\n'
         f"A reviewer wrote this review:\n{c['review'][:REVIEW_MAX]}\n\nIts concerns, numbered:\n{numbered(con)}\n\nThe authors replied:\n{reply[:REPLY_MAX]}\n\n"
         "======\nYour task:\nCompose a high-quality peer review of an ML paper submitted to a top-tier ML conference on OpenReview, "
         "as this reviewer after reading the authors' reply.\n\nStart by \"Review outline:\".\nAnd then:\n\"1. Significance and novelty\"\n"
         "\"2. Potential reasons for acceptance\"\n\"3. Potential reasons for rejection\", List 4 key reasons. For each of 4 key reasons, use "
         "**>=2 sub bullet points** to further clarify and support your arguments in painstaking details.\n\"4. Suggestions for improvement\", "
         "List 4 key suggestions.\n\nBe thoughtful and constructive. Write Outlines only." + ADAPT_CONCERN)
    return _parse_lines(chat(BE, [{"role": "user", "content": u}], max_tokens=3000), len(con))

PANEL_AC_CONCERNS = ("You are the area chair of a simulated review panel. You read the paper, a review, the authors' reply, a brief from a panelist "
                     "who role-plays this reviewer, a brief from a panelist who argues the authors' side, a per-concern check against the paper, and "
                     "precedents of how similar concerns went in past reviews. " + E.LIMIT_CTX + " Decide, concern by concern, what this reviewer will "
                     "still consider open after the reply. Then give the reviewer's overall verdict. Reply with JSON only: "
                     "{\"status\": [\"answered\" | \"partly\" | \"not\", ...], \"resolution\": \"fully_resolved | partially_resolved | partially_resolved_or_unresolved\"} "
                     "with one status per numbered concern, in order.")

def m_panel(c, con, reply):
    """Rebuttal Dojo's review simulation: reviewer mirror + author advocate (one parallel round, major concerns) -> area chair, whose output
    is the list of concerns still open for this reviewer and the overall verdict. Per-concern checks and precedents are evidence."""
    pipeline.tag_severity(BE, c["review"], con)
    ms = E.ms_of(c["paper"])
    precs = [pipeline.retrieve(x["query"], k=3, method="hybrid")[0] for x in con]
    evs = pipeline.ms_evidence(ms, con, k=3, draft=reply)
    ch = diagnose.check(BE, c["review"], reply, con, evidence=[t for t, _ in evs], precs=precs)
    extra = pipeline.sim_extra(con, [t for t, _ in evs], ch)
    flat = pipeline._selector_rr(precs, con)
    base = f"=== Review ===\n{c['review'][:REVIEW_MAX]}\n\n=== Authors' reply ===\n{reply[:REPLY_MAX]}\n\n{extra}\n\nReturn the JSON now."
    jobs = [("Reviewer (role-playing the author of this review)", E.MIRROR_SYS.replace("{{", "{").replace("}}", "}")), ("Author advocate", E.ADVOCATE_SYS)]
    def brief(j): return f"--- {j[0]} ---\n{(chat(BE, [{'role': 'system', 'content': j[1]}, {'role': 'user', 'content': base}], max_tokens=600) or '').strip()[:1500]}"
    with ThreadPoolExecutor(2) as ex: briefs = list(ex.map(brief, jobs))
    prec = "\n".join(f"- {r.get('concern','')[:200]} | reply: {str(r.get('response',''))[:200]} | outcome: {r.get('score_change') or r.get('outcome') or ''}" for r in flat[:6])
    u = (f"=== Paper (text extracted from the PDF) ===\n{E.txt_of(c['paper'])[:E.PAPER_MAX]}\n\n=== Review ===\n{c['review'][:REVIEW_MAX]}\n\n"
         f"=== The review's concerns, numbered ===\n{numbered(con)}\n\n=== Authors' reply ===\n{reply[:REPLY_MAX]}\n\n=== Panel briefs ===\n"
         + "\n".join(briefs) + f"\n\n=== Per-concern check against the paper ===\n{extra}\n\n=== Precedents ===\n{prec}\n\nReturn the JSON now.")
    return _parse_list(parse_json(chat(BE, [{"role": "system", "content": PANEL_AC_CONCERNS}, {"role": "user", "content": u}], max_tokens=500)), len(con))

METHODS = dict(dojo=m_dojo, dojo_panel=m_panel, whole_paper=m_whole, agentreview=m_agentreview, liang=m_liang)
# methods that label each concern by design; AgentReview and Liang only give an overall verdict, so they are left out (Ke 12-14 23:53)
PER_CONCERN = ("dojo", "dojo_panel", "whole_paper")

def items(part):
    C = {c["cid"]: c for c in cases()}
    if part == "A":
        for l in open(os.path.join(OUT, "A.jsonl")):
            r = json.loads(l); yield C[r["cid"]], "orig", C[r["cid"]]["reply"]; yield C[r["cid"]], "pert", r["reply_pert"]
    else:
        for l in open(os.path.join(OUT, "B.jsonl")):
            r = json.loads(l); yield C[r["cid"]], "orig", C[r["cid"]]["reply"]

def run(a):
    its = list(items(a.part))
    if a.limit: its = its[:a.limit]
    for name in a.systems.split(","):
        path = os.path.join(OUT, f"{a.part}_{name}.jsonl"); done = set()
        if os.path.exists(path):
            for l in open(path):
                try: r = json.loads(l)
                except Exception: continue
                if r.get("status"): done.add((r["cid"], r["ver"]))
        def one(t):
            c, ver, reply = t
            try: st = METHODS[name](c, concerns_of(c), reply); err = None if st else "unparsable"
            except Exception as e: st, err = None, repr(e)[:200]
            return dict(cid=c["cid"], ver=ver, status=st, err=err)
        todo = [t for t in its if (t[0]["cid"], t[1]) not in done]
        with ThreadPoolExecutor(a.workers) as ex, open(path, "a") as f:
            for r in ex.map(one, todo): f.write(json.dumps(r) + "\n"); f.flush()
        print(name, a.part, "done", len(todo), flush=True)

def prf(tp, fp, fn):
    P = tp / max(1, tp + fp); R = tp / max(1, tp + fn); return 100 * P, 100 * R, 100 * 2 * P * R / max(1e-9, P + R)

def score(a):
    gold = {json.loads(l)["cid"]: json.loads(l) for l in open(os.path.join(OUT, f"{a.part}.jsonl"))}
    for name in PER_CONCERN:
        path = os.path.join(OUT, f"{a.part}_{name}.jsonl")
        if not os.path.exists(path): continue
        P = {}
        for l in open(path):
            r = json.loads(l)
            if r.get("status"): P[(r["cid"], r["ver"])] = r["status"]
        rows = []
        for flag_name, flagged in (("not", {"unresolved"}), ("not+partly", {"unresolved", "partial"})):
            tp = fp = fn = 0; ff = tot = 0; n = 0
            for cid, g in gold.items():
                if (cid, "orig") not in P or (a.part == "A" and (cid, "pert") not in P): continue
                n += 1
                if a.part == "A":
                    pert = P[(cid, "pert")]; orig = P[(cid, "orig")]; dl = set(g["deleted"])
                    fl = {i for i, s in enumerate(pert) if s in flagged}
                    tp += len(fl & dl); fp += len(fl - dl); fn += len(dl - fl)
                    ff += sum(s in flagged for s in orig); tot += len(orig)
                else:
                    gs = set(g["open"]); fl = {i for i, s in enumerate(P[(cid, "orig")]) if s in flagged}
                    tp += len(fl & gs); fp += len(fl - gs); fn += len(gs - fl)
            p, r, f = prf(tp, fp, fn)
            extra = f" false-flag on untouched {100 * ff / max(1, tot):5.1f}%" if a.part == "A" else ""
            rows.append(f"[{flag_name:10s}] P={p:5.1f} R={r:5.1f} F1={f:5.1f}{extra}")
        print(f"{name:12s} n={n:4d} " + " | ".join(rows))

# ---------------- B: map the reviewer's own reasons to the concern list ----------------
OPEN_MAP = ("A reviewer listed concerns about a paper, the authors replied, and the reviewer then wrote a short note on what remains open. Given the "
            "numbered concerns and that note, list the numbers of the concerns the note says are still open or only partly addressed. Use only "
            "the note. Reply with JSON only: {\"open\": [<numbers>]}.")

def prepB(a):
    cs = [c for c in cases() if c["gold"] != "fully_resolved" and len(c.get("ack_reasons") or "") > 40]
    cs = sorted(cs, key=lambda c: seed(c["cid"]))
    if a.limit: cs = cs[:a.limit]
    def one(c):
        con = concerns_of(c); n = len(con)
        if n < 2: return None
        d = parse_json(chat(BE, [{"role": "system", "content": OPEN_MAP}, {"role": "user", "content": f"Concerns:\n{numbered(con)}\n\nReviewer's note:\n{c['ack_reasons'][:3000]}"}], max_tokens=200)) or {}
        try: o = sorted({int(x) - 1 for x in d.get("open", []) if 1 <= int(x) <= n})
        except Exception: return None
        return dict(cid=c["cid"], n=n, concerns=numbered(con), note=c["ack_reasons"][:3000], open_ds=o)
    with ThreadPoolExecutor(a.workers) as ex: rows = [r for r in ex.map(one, cs) if r]
    with open(os.path.join(OUT, "B_todo.jsonl"), "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    print(f"B: {len(cs)} pairs, {len(rows)} mapped by DeepSeek")

def mergeB(a):
    """gem answers are in B_gem_*.json ({cid: [numbers]}); gold = concerns both models name; pairs with no agreed concern are dropped."""
    gm = {}
    for fn in os.listdir(OUT):
        if fn.startswith("B_gem_") and fn.endswith(".json"):
            try: gm.update(json.load(open(os.path.join(OUT, fn))))
            except Exception as e: print("bad", fn, e)
    rows = [json.loads(l) for l in open(os.path.join(OUT, "B_todo.jsonl"))]
    agree = both = 0; out = []
    for r in rows:
        if r["cid"] not in gm: continue
        g = {int(x) - 1 for x in gm[r["cid"]] if str(x).lstrip("-").isdigit() and 1 <= int(x) <= r["n"]}
        d = set(r["open_ds"]); both += 1; agree += (g == d)
        inter = sorted(g & d)
        if inter: out.append(dict(cid=r["cid"], n=r["n"], open=inter))
    with open(os.path.join(OUT, "B.jsonl"), "w") as f:
        for r in out: f.write(json.dumps(r) + "\n")
    js = [len(set(r["open_ds"]) & {int(x) - 1 for x in gm.get(r["cid"], [])}) / max(1, len(set(r["open_ds"]) | {int(x) - 1 for x in gm.get(r["cid"], [])})) for r in rows if r["cid"] in gm]
    print(f"B: {both} pairs mapped by both, exact agreement {100 * agree / max(1, both):.1f}%, mean Jaccard {100 * sum(js) / max(1, len(js)):.1f}%, {len(out)} pairs with an agreed open concern")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--systems", default=",".join(PER_CONCERN)); ap.add_argument("--part", default="A")
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args()
    dict(prep=prep, prepB=prepB, mergeB=mergeB, run=run, score=score)[a.cmd](a)
