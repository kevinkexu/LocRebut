# Rebuttal Dojo: replaceable modules

The demo pipeline (`dojo/pipeline.py: stream`) is a chain of seven slots. Each slot has named implementations in a registry (`dojo/registry.py`), and a configuration picks the implementation, its parameters and optionally its own LLM backend. The four stages of the page map to the slots as follows: Concern Extraction is `analyst`, Precedent Retrieval is `retriever` and `selector`, Response Verification is `outlook` and `coach`, and Multi-Agent Review Simulation is `panel` and `area_chair`. To try another method or model, add a function with `@R.register(slot, name)` and select it in the configuration. The page, the NDJSON events and the evaluation scripts do not change.

| Slot | Input | Output | Default implementation | Other implementations |
|---|---|---|---|---|
| analyst | review text | concerns `[{span, type, query}]` | `llm_split` (one LLM call, no cap on the count) | `whole_review` (no parsing) |
| retriever | one concern query | (precedent units, latency ms) | `server`: `method` hybrid_rerank, `k` 5 | same service with `method` = random, bm25, dense, hybrid; `url` for another service |
| selector | precedents of all concerns | short list for panel and chair | `round_robin` | |
| panel | review, draft, short list | `{persona: {prob, reaction}}` and raw texts | `personas` (rigor, responsiveness and contribution reviewers) | |
| area_chair | panel output | `{prob, verdict}` | `llm_chair` | |
| coach | review, draft, concerns, precedents, check marks of the draft | gaps `[{gap, refs}]` | `llm_gaps` | |
| outlook | review, draft, concerns, precedents | draft diagnosis, score estimate dict, or None | `diagnostic` (prior from the review, per-concern check with quotes, head-to-head with a courtesy reply and the previous draft; `diagnose.py`) | `rubric_lr` (10 rated dimensions + logistic regression), `none` |

Configuration is read from `RD_PIPELINE` (a JSON string or a path to a JSON file) and merged over the defaults, for example

```json
{"retriever": {"method": "bm25", "k": 8}, "panel": {"backend": "deepseek"}, "outlook": {"impl": "none"}}
```

## Review simulation

With a paper, the panel and the area chair are called through `dojo/simulate.py`, which keeps a registry of simulation methods. A method is a function

```python
@register("my_method", "one-line description")
def my_method(backend, review, reply, concerns, precedents, checks, evidence_texts, history, cfg, this_round=1):
    return {"panel": {persona: {"prob": p, "reaction": text}}, "ac": {"prob": p, "verdict": text}}
```

where `checks` are the per-concern verdicts of the paper check, `evidence_texts` the passages of the paper for each concern, and `history` the earlier rounds of this discussion (up to three; each with the reply, the per-concern status, the chance of a raise, the area chair's verdict and the reviewers' reactions). Choose a method with `RD_SIMULATOR` or the request field `simulator`. The default, `panel_ac`, is the panel and area chair above, shown the paper check and the earlier rounds.

`GET /api/modules` lists the slots, the active configuration and every registered implementation. The `start` event of each run carries the chosen implementation names, and every web run is appended to `web_runs.jsonl` together with its configuration.


