<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner_dark.png">
    <img src="assets/banner_light.png" width="600" alt="Rebuttal Dojo: Grounding Conference Rebuttals in Precedents and the Manuscript, Round by Round">
  </picture>
</p>

<p align="center">
  <b><a href="https://kevinkexu.github.io">Ke Xu</a> &nbsp; <a href="https://wuizakaseiyo.github.io/">Yuxuan Huang</a> &nbsp; <a href="https://mengfn.github.io/">Meng Fang</a></b><br>
  University of Liverpool
</p>

<p align="center">
  Rebuttal Dojo takes the review, your draft reply and the paper PDF and does two jobs for every concern of the review:
  it shows how authors of accepted papers answered similar concerns, and it judges whether your reply will satisfy the reviewer.
  You revise and run the next round. It never writes the reply for you.
</p>

<p align="center">
  <a href="https://kevinkexu.github.io/rebuttal-dojo/"><b>Project page</b></a> &nbsp;·&nbsp;
  <a href="https://kevinkexu.github.io/rebuttal-dojo/#video"><b>2-minute video</b></a> &nbsp;·&nbsp;
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><b>Live demo</b></a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo"><b>Dataset</b></a> &nbsp;·&nbsp;
  Paper&nbsp;(coming&nbsp;soon)
</p>

<p align="center">
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><img src="assets/app-rounds.jpg" width="100%" alt="The web app after two rounds: the review and the next reply on the left; on the right the Revision Rounds panel, the Outcome Prediction by LLM-as-a-Judge + Checks and Coverage and Citation Verification"></a>
</p>

## How it works

<p align="center"><img src="assets/system.png" width="100%" alt="Review Point Extraction splits the review into concerns. For each concern, Precedent Retrieval finds how similar concerns fared among 365,776 records. Rebuttal Outcome Prediction first runs Coverage and Citation Verification on the draft reply against the paper, then an evaluation method, by direct judgment or reviewer simulation, gives the resolution and the score-increase probability. The author revises the reply over revision rounds."></p>

A run takes three inputs, all required: the review, your draft reply and the paper PDF. **Review Point Extraction** turns the review into concerns, each with its type and a major or minor tag. Then two jobs run for every concern.

**Precedent Retrieval.** The **Precedents** panel retrieves how authors answered similar concerns in accepted papers, five per concern, from 365,776 concern–reply records of 24,287 accepted OpenReview papers, together with whether the reviewer then raised the score. This job does not use your paper.

**Rebuttal Outcome Prediction.** The **Coverage and Citation Verification** marks each concern addressed, partially addressed or unaddressed, shows the passages of your paper that speak to it, and looks up every table, figure and section the reply cites in the paper. The **Rebuttal Outcome Prediction** step then reads the whole draft and judges whether the reviewer will be satisfied (fully resolved, partially resolved or unresolved) and its score-increase probability. You choose the evaluation method. In direct judgment, a judge or an area chair judges the reply and gives the verdict: LLM-as-a-Judge + Checks (default), LLM-as-a-Judge and Multi-Agent Debate. In reviewer simulation, a model plays the reviewer, rewrites the review, and the verdict comes from that review: AgentReview and Single-LLM Reviewer. The modes are registered in `dojo/simulate.py`, so another method can be added. AgentReview follows Jin et al. (2024) and Single-LLM Reviewer follows Liang et al. (2024).

**Revision Rounds.** You revise the reply and run the next round. The same concerns are checked again, a grid shows how each concern moved across rounds, and the Rebuttal Outcome Prediction step sees the earlier rounds.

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
- **Any model.** Every model is reached through the OpenAI chat-completions format. In the model picker, enter a base URL and key for OpenAI, OpenRouter, vLLM, SGLang, Ollama or LM Studio. To keep everything on your machine, see the next section.
- **Full PDF parsing.** Install MinerU and set `RD_MINERU` to the path of `mineru-kit`. Without it, uploaded PDFs are read as plain text.
- **Your own method.** Each stage is a replaceable module, and so is the evaluation method. See [MODULES.md](MODULES.md).

## Run fully local

Rebuttal Dojo runs locally and offline with a locally served open model: the manuscript, the review and the draft reply never leave your machine. Set `RD_OFFLINE=1` to start it this way.

```bash
# install the retrieval models (the precedent library was downloaded above)
hf download BAAI/bge-m3
hf download BAAI/bge-reranker-v2-m3

# any OpenAI-compatible local server, for example vLLM
vllm serve Qwen/Qwen4-35B-A3B --port 8000

# the retrieval service and the web app, offline
export RD_OFFLINE=1
python dojo/retr_server.py --port 8765 &
RD_BASE_URL=http://127.0.0.1:8000/v1 RD_RETR_URL=http://127.0.0.1:8765 python dojo/server.py --port 8501
```

`RD_BASE_URL` fills the model picker with the models of that server. For Ollama use `http://127.0.0.1:11434/v1`. A `presets.json` entry with a local `base_url` works too, as in `dojo/presets.example.json`.

With `RD_OFFLINE=1`, the app sends model calls only to servers on this machine or the local network (`localhost`, private addresses, or names listed in `RD_LOCAL_HOSTS`) and refuses hosted endpoints, and the Hugging Face libraries read only their local cache. The page ships its own fonts and loads nothing from other sites. PDF parsing, precedent retrieval and every model call then run locally. Two features need local data offline. The full OpenReview discussion behind a precedent opens only when `RD_THREADS` points at a local copy of the discussion datasets. The full MinerU parse needs MinerU and its models installed beforehand, with `RD_MINERU` set as above; without it, PDFs are read as plain text with pypdf.

In a full round run in a sandbox with no network access beyond loopback, the app connected only to the local model server and the retrieval service.

The [online demo](https://xxxxxxk-rebuttal-dojo.hf.space) calls a hosted model and is meant for public papers and the built-in examples.

## Results

All numbers are percentages.

**Precedent retrieval** on 150 concerns per venue from ICLR 2026 and NeurIPS 2026, later than everything in the library.

| Retriever | ICLR 2026 nDCG@5 | ICLR 2026 Success@5 | NeurIPS 2026 nDCG@5 | NeurIPS 2026 Success@5 |
|:---|:---:|:---:|:---:|:---:|
| Random | 6.8 | 1.3 | 8.5 | 4.7 |
| BM25 | 66.7 | 52.0 | 66.9 | 55.3 |
| BGE-M3 | 72.4 | 57.3 | 70.7 | 58.0 |
| Fusion | **75.5** | 61.3 | **75.2** | 58.0 |
| + reranker | 74.5 | **62.0** | 73.8 | **61.3** |

**Rebuttal outcome prediction** on 763 ICML 2026 review–reply pairs, labeled with the reviewer's own rebuttal acknowledgement. Always Fully Resolved is a reference row. Qwen4-35B-A3B is served locally.

| Method | DeepSeek V4.1 Flash Macro-F1 | QWK | Score-Increase AUROC | GPT-6 Luna Macro-F1 | QWK | Score-Increase AUROC | Qwen4-35B-A3B, local Macro-F1 | QWK | Score-Increase AUROC |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| *Reference* | | | | | | | | | |
| Always Fully Resolved | 26.3 | 0.0 | 50.0 | 26.3 | 0.0 | 50.0 | 26.3 | 0.0 | 50.0 |
| *Reviewer simulation* | | | | | | | | | |
| Single-LLM Reviewer | 17.3 | 4.0 | 47.2 | 15.7 | 1.6 | **54.3** | 20.0 | 7.1 | 46.3 |
| AgentReview | 34.1 | 14.7 | 55.1 | 25.0 | 9.5 | 48.6 | **37.7** | **23.3** | **60.9** |
| *Direct judgment* | | | | | | | | | |
| LLM-as-a-Judge | 34.1 | **25.0** | **61.4** | 31.4 | 13.9 | 46.4 | 37.6 | 22.4 | 48.8 |
| Rebuttal Dojo, LLM-as-a-Judge + Checks | **35.9** | 18.9 | 57.3 | **32.4** | **17.7** | 47.7 | 36.7 | 16.6 | 56.0 |

Rebuttal Dojo with LLM-as-a-Judge + Checks reaches a macro-F1 higher than or comparable to every compared method on all three models. It reaches the highest macro-F1 on DeepSeek V4.1 Flash, 35.9 against 34.1, and on GPT-6 Luna, 32.4 against 31.4, and a slightly lower macro-F1 than AgentReview on Qwen4-35B-A3B served locally, 36.7 against 37.7.

## Reproduce the experiments

The library and the retrieval test sets are in the [dataset](https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo). Download it into `exp/` as above, or point `DOJO_ROOT` at it. The experiment code is in `experiments/`: `judge.py` and `metrics.py` judge and score precedent retrieval, and `icml_eval.py` runs the rebuttal outcome prediction evaluation on ICML 2026.

## Repository layout

- `dojo/` is the system: web server, pipeline stages, retrieval and model access.
- `web/` is the React front end, with the built page in `web/dist/`.
- `experiments/` holds data preparation, evaluation and baselines.
- `deploy/` publishes the Hugging Face Space and dataset.
- `docs/` is the project page.

## Responsible use

Rebuttal Dojo is a practice tool. Simulated reactions are not predictions of what your reviewers or area chair will decide. Check your venue's policy before sending review text to a model provider, and [run it fully local](#run-fully-local) if it must stay on your machine.

## License

The code is released under the [MIT license](LICENSE). The data is released under CC BY 4.0, the license of the public OpenReview discussions it comes from. The glass components in `web/src/components/liquid-glass/` are third-party MIT code, see [web/LICENSE-liquid-glass](web/LICENSE-liquid-glass).
