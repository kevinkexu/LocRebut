<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner_dark.png">
    <img src="assets/banner_light.png" width="600" alt="Rebuttal Dojo: Verification and Rehearsal with 365K Real Reviewer Concerns">
  </picture>
</p>

<p align="center">
  <b><a href="https://kevinkexu.github.io">Ke Xu</a> &nbsp; <a href="https://wuizakaseiyo.github.io/">Yuxuan Huang</a> &nbsp; <a href="https://mengfn.github.io/">Meng Fang</a></b><br>
  University of Liverpool
</p>

<p align="center">
  Add a review, your draft reply and your paper. See how authors of accepted papers answered the same concerns,
  check every answer against your own paper, and revise in draft rounds with a readiness critic that reads
  the earlier rounds. It never writes the reply for you.
</p>

<p align="center">
  <a href="https://kevinkexu.github.io/rebuttal-dojo/"><b>Project page</b></a> &nbsp;·&nbsp;
  <a href="https://kevinkexu.github.io/rebuttal-dojo/#video"><b>2-minute video</b></a> &nbsp;·&nbsp;
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><b>Live demo</b></a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo"><b>Dataset</b></a> &nbsp;·&nbsp;
  Paper&nbsp;(coming&nbsp;soon)
</p>

<p align="center">
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><img src="assets/app-rounds.jpg" width="100%" alt="The web app after two rounds: the review and the next reply on the left; on the right the Draft Rounds card, the readiness judgment of the Grounded Critic and the grounding check"></a>
</p>

## How it works

A run takes three inputs, all required: the review, your draft reply and the paper PDF.

1. **Concern Extraction.** The review is decomposed into atomic concerns, each tied to the exact words that state it.
2. **Precedent Retrieval.** For each concern, sparse and dense search over 365,776 records from 24,287 accepted papers returns how other authors replied and whether the reviewer then raised the score. This step does not use your paper.
3. **Grounding Check.** For each concern, a verifier quotes the passage of the draft that answers it, marks it answered, partly answered or not answered, and shows the passages of your paper that speak to it. Every table, figure and section the draft cites is looked up in the paper, and a location the paper does not have is flagged.
4. **Readiness.** The last step judges whether the reply is ready: it predicts whether the reviewer will be satisfied and how likely a score raise is. You choose the critic. The default, the Grounded Critic, reads the paper, the review, the reply and Dojo's grounding check. The other critics are a Cold-Read Critic that reads only the paper, the review and the reply, a Mock Committee to rehearse against (a member that role-plays your reviewer, one that argues your side and an area chair), and two published methods: AgentReview (Jin et al., 2024) and Single-Pass Reviewer, the single-reviewer method of Liang et al. (2024). The menu lists the critics in the order of our evaluation, best first. They are registered in `dojo/simulate.py`, so another method can be added.

**Draft Rounds.** As in an ARR discussion, you revise the reply and run again. Each revision is a new round: the same concerns are checked again, a grid shows how each concern moved across rounds, and the readiness critic reads the earlier replies and judgments before it judges the new one. Each round records the critic that produced it.

**Parsing the paper.** The built-in examples are ICLR 2023 submissions whose PDFs were parsed in advance with [MinerU](https://github.com/opendatalab/MinerU), so tables, figures and sections are read in full. A PDF you upload to the online demo is read as plain text with pypdf, and the page says so. Run it yourself with MinerU installed and set `RD_MINERU` to its `mineru-kit` command for the full parse.

## Try it online

1. Open the [live demo](https://xxxxxxk-rebuttal-dojo.hf.space).
2. Click **API key** and paste your own [OpenRouter key](https://openrouter.ai/keys). It stays in your browser, is sent only with your requests, and is not stored or logged.
3. Pick a built-in example, or paste your own review and draft and add your paper PDF, then click **Run Round 1**.
4. Edit the reply and run the next round. On a built-in example, the first draft was written for the demo and is not the authors' text; their real reply is offered as the next round.

After a quiet period the demo needs a minute or two to wake up.

## Run it yourself

```bash
git clone https://github.com/kevinkexu/rebuttal-dojo.git
cd rebuttal-dojo
pip install -r requirements.txt

# the precedent library, about 1.1 GB
hf download xxxxxxk/rebuttal-dojo --repo-type dataset --local-dir exp

# the retrieval service
python dojo/retr_server.py --port 8765 &

# the web app, with any provider's key or a local model
cp dojo/presets.example.json dojo/presets.json
export OPENROUTER_API_KEY=...
RD_RETR_URL=http://127.0.0.1:8765 python dojo/server.py --port 8501
```

Open http://localhost:8501. The built front end is committed in `web/dist/`, so Node is not needed.

- **Without a GPU,** set `RD_DEVICE=cpu` for the retrieval service. It then skips the reranker.
- **Any model.** Every model is reached through the OpenAI chat-completions format. In the model picker, enter a base URL and key for OpenAI, OpenRouter, vLLM, SGLang, Ollama or LM Studio. With a local model, your review never leaves your machine.
- **Full PDF parsing.** Install MinerU and set `RD_MINERU` to the path of `mineru-kit`. Without it, uploaded PDFs are read as plain text.
- **Your own method.** Each stage is a replaceable module, and so is the readiness critic. See [MODULES.md](MODULES.md).

## Results

Results of the new design will be published with the paper.

## Reproduce the experiments

The library, the test sets and the judge labels are in the [dataset](https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo). Download it into `exp/` as above, or point `DOJO_ROOT` at it.

| Scripts in `experiments/` | What they do |
|:---|:---|
| `prep_index.py`, `prep_test.py`, `postprep.py` | Build the library and the time-split test sets from public OpenReview discussions |
| `judge.py`, `metrics.py` | Relevance judging and metrics for precedent retrieval |
| `judge_check.py`, `check_baselines.py`, `check_dev.py` | Response verification and its baselines |
| `eval_steps.py` | Single steps of the pipeline |
| `predict.py`, `score_baselines.py`, `louis_features.py`, `train_encoder.py` | Score-change prediction and its baselines |
| `sensitivity.py`, `sensitivity_score.py` | Sensitivity to the content of the draft |
| `tables.py` | Tables of the paper |

The judge in `judge_check.py` and `eval_steps.py` was called through a local Codex wrapper that is not part of this repository. Its labels are in the dataset.

## Repository layout

- `dojo/` is the system: web server, pipeline stages, retrieval and model access.
- `web/` is the React front end, with the built page in `web/dist/`.
- `experiments/` holds data preparation, evaluation and baselines.
- `deploy/` publishes the Hugging Face Space and dataset.
- `docs/` is the project page.

## Responsible use

Rebuttal Dojo is a practice tool. Simulated reactions are not predictions of what your reviewers or area chair will decide. Check your venue's policy before sending review text to a model provider, and use a local model if it must stay on your machine.

## License

The code is released under the [MIT license](LICENSE). The data is released under CC BY 4.0, the license of the public OpenReview discussions it comes from. The glass components in `web/src/components/liquid-glass/` are third-party MIT code, see [web/LICENSE-liquid-glass](web/LICENSE-liquid-glass).
