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

## Evaluation methods

With a paper, the last step is called through `dojo/simulate.py`, which keeps a registry of evaluation methods. The page lists them in `/api/config` (`modes`) and sends the chosen one as the request field `simulator`; `RD_SIMULATOR` sets the server default (`outcome_judge`). A mode is a function

```python
@register("my_method", "one-line description", label="My Method", order=60)
def my_method(backend, review, reply, concerns, flat, checks, evidence_texts, history, cfg, this_round=1, manuscript=None, title="", **kw):
    return {"resolution": "fully_resolved" | "partially_resolved" | "partially_resolved_or_unresolved",
            "raise_prob": p, "rationale": text}
```

where `checks` are the per-concern verdicts of coverage and citation verification, `evidence_texts` the passages of the paper for each concern, `flat` the precedents, `manuscript` the parsed paper, and `history` the earlier rounds of this discussion (up to three; each with the reply, the per-concern status, the chance of a raise, the verdict and the mode). A mode registered with `kind="panel"` may also return `"panel": {name: {"prob": p, "reaction": text}}`, which the page shows under the verdict. Modules named in `RD_SIM_PLUGINS` are imported at start, so a method can live outside this repository.

The built-in modes are `outcome_judge` (LLM-as-a-Judge + Checks, default), `whole_paper` (LLM-as-a-Judge), `calibrated_panel` (Multi-Agent Debate), `agentreview` (AgentReview) and `liang` (Single-LLM Reviewer, the method of Liang et al., 2024). The registry keys stay as they are so the evaluation code keeps working. Their prompts are those of `experiments/icml_eval.py`, so the app and the evaluation run the same code.

`GET /api/modules` lists the slots, the active configuration and every registered implementation. The `start` event of each run carries the chosen implementation names, and every web run is appended to `web_runs.jsonl` together with its configuration.


