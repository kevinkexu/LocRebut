"""Table 1 (precedent retrieval) restricted to test reviews whose paper has a pre-submission arXiv PDF.
Uses the existing judgements only (no new LLM calls). Same scoring as judge.py `score`."""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as Jm

def has_pdf():
    ok = set()
    for l in open(os.path.join(Jm.ROOT, "papers", "index.jsonl")):
        d = json.loads(l)
        if d["status"] == "ok": ok.add(d["paper"])
    return ok

def main():
    ok = has_pdf(); rows = []
    dcg = lambda xs: sum(x / np.log2(i + 2) for i, x in enumerate(xs))
    for s in ["T1", "T2"]:
        allq = {q["tid"]: q for q in Jm.select_queries(s, 300)}
        runs = {m: {r["tid"]: r for r in Jm.load_jsonl(os.path.join(Jm.RES, f"{s}__{Jm.QF}__{m}.jsonl"))} for m in Jm.METHODS}
        J = json.load(open(os.path.join(Jm.JD, f"judge_{s}_gpt.json")))
        for name, qs in [("all", allq), ("pdf", {t: q for t, q in allq.items() if q["paper"] in ok})]:
            valid = {t for t in qs if all(J.get(f"{t}||{u}") in (0, 1, 2) for m in Jm.METHODS for u in runs[m][t]["uids"][:5])}
            for m in Jm.METHODS:
                nd = []
                for t in valid:
                    g = [J[f"{t}||{u}"] for u in runs[m][t]["uids"][:5]]
                    idcg = dcg(sorted([J[k] for k in J if k.startswith(t + "||")], reverse=True)[:5])
                    nd.append(dcg(g) / idcg if idcg > 0 else 0.0)
                rows.append(dict(set=s, subset=name, method=m, nq=len(qs), n_valid=len(valid), ndcg5=round(100 * float(np.mean(nd)), 1)))
    for r in rows: print(json.dumps(r))
    json.dump(rows, open(os.path.join(Jm.ROOT, "ms_table1.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
