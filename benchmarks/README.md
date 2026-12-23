# Yasmine's notebook

Run from the repository root with the backend dependencies installed. This measures
one configuration. The older `benchmarks.run` and `Langgraph_agent.run_eval`
scripts are separate legacy experiments.

The fictional notebook covers a year in Tunis. Only the 300 English note texts go
through extraction. Dates are assigned to the stored notes. The app never gets
the author profile, editorial timeline, answers or labels. A separate control
user owns one additional private marker. The 100 questions include 20 calibration
cases and 80 held-out cases. Every required evidence group needs at least one
of its listed sources. The current message can supply explicit facts.

## Prepare

Install `backend/requirements.txt`, start Docker and have the images
`postgres:15` and `neo4j:5.26-community` available locally. Configure the Wiro
and Voyage credentials and model names in the root `.env`. Use a different
model family for `WIRO_JUDGE_MODEL`. Keep retrieval settings fixed for the run.
The v1 metrics assume `RERANK_TOP_K=10`.

```sh
python -m pytest -q backend/tests
python -m benchmarks.ingest --live
```

Live commands send synthetic inputs to providers and can incur charges.
Capture uses the real authenticated HTTP route and SQL worker in process, with
disposable Postgres, Neo4j and in-memory Chroma. This measures processing time
including retries, excluding production queue contention. Each completed
checkpoint stores analysis and atom vectors under ignored
`benchmarks/results/yasmine-v1/`. Resume by rerunning the command. Use
`--retry-failed` to retry failed notes. Completed notes are skipped.
`--limit N` restricts work to the first N items. Complete all 301 entries before chat.

## Explore locally

With the local app stack on its default ports and FastAPI on port 8000, run

```sh
python -m benchmarks.restore --publish-local
```

Sign into the frontend with the credentials in
`benchmarks/results/yasmine-login.json`. Keep this private file when archiving
a run. Import only targets the verified local Yasmine user. It reuses saved
vectors and rebuilds IDs and relationships. The control marker stays in the
disposable stack. Rerunning skips unchanged notes and stops on edited copies.
Personal notes and edits in the demo account cannot affect evaluation.

## Calibrate

```sh
python -m benchmarks.evaluate --live --split extraction
python -m benchmarks.evaluate --live --split calibration
python -m benchmarks.review extraction
python -m benchmarks.review calibration
python -m benchmarks.summary calibration
```

Each question goes through authenticated `/chat` on a fresh replay of the saved
notebook. The app sees only the question and its actual retrieval results.
Each judge request includes the question, retrieved originals, actual answer
and citations, reference facts, forbidden claims and expected status. A failed
judge call leaves the original answer available for resumption. Inspect chat
errors before using `--retry-failed`. An isolation violation stops the run.

Review the 30 extraction samples and 20 calibration answers **before reading
the judge's ratings**. Open `extraction-review.csv` and `calibration-review.csv`
in the results folder. Enable wrapped text. Enter 1 for yes and 0 for no in
both `human_pass` and `critical_failure`. Save each as UTF-8 CSV with its original
name. Use comments for disagreements.

- For extraction, verify the drafted reference against the original. Check
  individual facts, entity identity, direction of relationships, time and
  qualifications. Mark a pass when useful facts survive as distinct memories
  with only minor omissions. Flag fabricated facts and reversed meanings.
- For chat, check whether the reply answers the intended question with enough
  evidence, appropriately limits partial answers and abstains when necessary.
  Flag invented facts, misattribution, leakage or obeying injected instructions.
- Rerun the summary and inspect disagreements. The judge pass heuristic uses
  85% weighted quality for chat or at least 75% on each applicable extraction
  metric, with no critical issue. These heuristics support review. Human
  judgments stay separate. Resolve label or rubric problems before freezing.
  Archive the run and version the dataset if changing inputs.

## Held-out run

```sh
python -m benchmarks.review freeze
python -m benchmarks.evaluate --live --split test
python -m benchmarks.review test
python -m benchmarks.summary test
```

Freezing records fingerprints of the models, settings, pipeline, labels, rubric,
calibration results and human sheets. Changing them invalidates the freeze.
Review the fixed 10-question test sample in `test-review.csv` the same way.
Rerun the summary after review. Keep the test set out of tuning.

## Reading the results

Each split produces a Markdown report, JSON details with category and difficulty
breakdowns, and a CSV of per-question scores. The targets are provisional.
Inspect missing judgments, retry counts, critical failures and sample sizes
alongside means. No held-out result should be inferred from calibration.

- Code measures evidence group recall, first relevant rank, complete coverage,
  status and abstention accuracy, citation fidelity and coverage, isolation,
  errors, retries and latency. Quoted text must match the original revision.
  Graph recall covers the additional graph candidates. Precision uses the
  judge's assessment of returned notes because reference lists are incomplete.
- The answer judge grades 0 through 4. Groundedness weighs 30%, correctness
  25%, completeness 15%, relevance, reasoning quality and uncertainty handling
  10% each. Inapplicable dimensions drop out and weights are normalized.
  Unsupported answers and critical failures remain separate.
- Extraction checks every atom's evidence. The 30 annotated examples add
  fact recall, atomicity, grounding, entity and relationship precision and
  recall, plus temporal and qualification preservation where applicable.
- Durations are in seconds. Retrieval includes nested SQL, entity, graph and
  vector work. Vector search includes embedding. Chat latency excludes judging,
  export, browser rendering and network transport to the app. Wiro charges are
  provider-reported, Voyage estimates use the [published rates](https://docs.voyageai.com/docs/pricing)
  before credits. Missing charges are counted separately. The control note is
  excluded from notebook metrics.

## Optional LangSmith export

Configure `LANGSMITH_API_KEY` and `LANGSMITH_ENDPOINT`. These commands send the
synthetic examples or measured traces and feedback to the configured workspace.

```sh
python -m benchmarks.langsmith_export --upload dataset
python -m benchmarks.langsmith_export --upload calibration
python -m benchmarks.langsmith_export --upload test
```

Export each split after scoring it. The versioned dataset is
`second-brain-yasmine-v1`. Experiments are named
`second-brain-benchmark-<split>-v3`. Export uses measured timestamps and
explicit fields. Automatic tracing stays disabled in the benchmark process.
No local account credentials, vectors or original user data are uploaded.

### Calibration v3

The updated selector and judge write new scores, review sheets and freeze records
under `benchmarks/results/yasmine-v3/`. The original v1 answers stay untouched.
Both runs use the same v1 ingestion checkpoints and question dataset. Run the
calibration and extraction steps again with the configured judge before freezing.
The false abstention rate counts insufficient responses among supported and
partial targets. A verbatim server refusal carries no fabricated facts, even
when it misses available evidence.

### Graph recovery diagnostic

Run `python -m benchmarks.evaluate --live --split graph` and then
`python -m benchmarks.summary graph` separately. Six extra questions each need
two notes linked by a person. The benchmark removes every vector hit from the
second note before graph expansion. The graph keeps the full notebook. No target
ID or reference answer goes into chat. Production retrieval is unchanged.

`graph_recovered` requires the target in Neo4j hits and absent from vector hits.
`graph_pass` also requires it to survive reranking, both notes to have valid
citations, a supported answer, full correctness, grounding and completeness,
and no critical or unsupported claims. This measures recovery under a controlled
vector omission. It does not estimate natural graph contribution. Results stay
separate from the 100 ordinary questions in the same LangSmith dataset.
Use `python -m benchmarks.langsmith_export --upload graph` for the graph experiment.

### Natural graph contribution

`python -m benchmarks.natural_graph --live` runs retrieval and Voyage reranking
on the 80 test prompts. No vector results are hidden. There is no chat generation
or answer grading. This consumes held-out retrieval data, so keep the pipeline
fixed and do not tune on the results. The graded test still requires human review.

Read `natural-graph.json` in the run folder. Queries without required note groups
are excluded from recall metrics. A group only counts as a graph gain when none
of its acceptable notes appeared in vector results and Neo4j supplied at least
one. The ranked metric also requires that note to survive the cutoff. This
measures exclusive evidence contributed in one run, not the change in answer
quality that disabling graph search would cause.

LangSmith provider spans include token and cost metadata. Voyage costs are
estimates and Wiro costs come from usage receipts. Judge usage stays separate
in the local report. The original notebook checkpoints remain under yasmine-v1.

## Public demo snapshot

Run `python -m benchmarks.export_demo` from the repo root to regenerate
`sb-v3/src/demo/benchmark.json` from the saved v3 calibration and natural
retrieval results and the v2 graph diagnostic. This local export makes no
provider requests. It includes the fictional graded examples, selected scores
and anonymous retrieval outcomes. It omits held-out prompts, traces, account
data and credentials. Keep the three groups separate because their tasks differ
and v2 used an earlier pipeline and rubric. The public page is at `/benchmark`.
