import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownToLine, ArrowLeft, ArrowRight, ChevronLeft, ChevronRight } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import results from "./benchmark.json";
import "./Benchmark.css";

const groups = [
  ["retrieval", "Retrieval"],
  ["calibration", "Answer quality"],
  ["graph", "Graph recovery"],
];
const total = groups.reduce((sum, [key]) => sum + results[key].cases.length, 0);
const percent = score => Number((score.mean * 100).toFixed(1)) + "%";
const ratio = score => score.total + " / " + score.n;

function Metric({ label, value }) {
  return <div className="measure"><dt>{label}</dt><dd>{value}</dd></div>;
}

function Retrieval() {
  const { cases, scores } = results.retrieval;
  const { recall_at_10: recall, complete_evidence: full, graph_helped_after_rank: added } = scores;
  return (
    <div className="findings">
      <section>
        <p className="caption">Held-out retrieval · v3</p>
        <h2>{percent(recall)}</h2>
        <h3>Recall in the top 10</h3>
        <p>On average, how much of the required evidence appeared in the ten highest-ranked notes? This run measured retrieval only. No answers were generated.</p>
        <dl>
          <Metric label="All required evidence found" value={ratio(full)} />
          <Metric label="Extra evidence from the graph" value={ratio(added)} />
        </dl>
      </section>
      <section className="casebook">
        <p className="caption">One square per question</p>
        <div className="evidence-map" aria-hidden="true">
          {cases.map((item, index) => <i key={index} data-full={item.complete_evidence ?? "na"} />)}
        </div>
        <ul className="map-key">
          <li><i data-full="1" />Complete <b>{full.total}</b></li>
          <li><i data-full="0" />Partial <b>{full.n - full.total}</b></li>
          <li><i data-full="na" />No note required <b>{cases.length - full.n}</b></li>
        </ul>
        <p>Of {cases.length} questions, {full.n} required saved notes. For {added.total} of those, the graph found evidence that vector search missed and the reranker kept.</p>
      </section>
    </div>
  );
}

function AnswerExample({ cases }) {
  const [index, setIndex] = useState(0);
  const row = cases[index];
  const step = delta => setIndex((index + delta + cases.length) % cases.length);
  return (
    <section className="casebook">
      <div className="case-controls">
        <label className="caption">Question
          <select value={index} onChange={event => setIndex(Number(event.target.value))}>
            {cases.map((item, i) => <option key={item.id} value={i}>{item.id}</option>)}
          </select>
        </label>
        <button className="icon-button" aria-label="Previous question" onClick={() => step(-1)}><ChevronLeft /></button>
        <button className="icon-button" aria-label="Next question" onClick={() => step(1)}><ChevronRight /></button>
      </div>
      <div aria-live="polite">
        <h3>{row.question}</h3>
        <p className="caption">Recorded answer · {row.seconds.toFixed(2)} s</p>
        <blockquote>{row.answer}</blockquote>
        <p className="reference"><strong>Reference</strong> {row.reference_answer}</p>
        <p className="outcome" data-miss={row.status !== row.expected_status}>
          Returned {row.status} · Expected {row.expected_status}
        </p>
        {row.sources.length > 0 && (
          <details key={row.id}>
            <summary>View cited evidence ({row.sources.length})</summary>
            {row.sources.map((s, i) => <p key={i}><strong>{s.id}</strong> {s.evidence}</p>)}
          </details>
        )}
      </div>
    </section>
  );
}

function Graded({ graph }) {
  const { cases, latency, scores } = graph ? results.graph : results.calibration;
  return (
    <div className="findings">
      <section>
        <p className="caption">{graph ? "Controlled diagnostic · v2" : "Calibration · v3"}</p>
        <h2>{graph ? ratio(scores.graph_pass) : percent(scores.correctness)}</h2>
        <h3>{graph ? "Graph tests passed" : "Mean correctness"}</h3>
        <p>{graph
          ? "We hid one required note from vector search. To pass, Neo4j had to recover it, the reranker had to keep it, and the answer had to cite both notes and earn full marks."
          : "A separate model graded 20 answers on a 0–4 scale. The assistant missed one answer when it said the notes lacked enough information."}</p>
        <dl>
          {graph ? <>
            <Metric label="Hidden notes recovered" value={ratio(scores.graph_recovered)} />
            <Metric label="Citation validity" value={percent(scores.citation_validity)} />
          </> : <>
            <Metric label="Groundedness" value={percent(scores.groundedness)} />
            <Metric label={`Citation validity · ${scores.citation_validity.n} cited answers`} value={percent(scores.citation_validity)} />
            <Metric label={`Citation coverage · ${scores.citation_coverage.n} cases`} value={percent(scores.citation_coverage)} />
            <Metric label="Correct abstentions" value={ratio(scores.correct_abstention)} />
          </>}
          <Metric label="Response time · median / p95" value={`${latency.p50.toFixed(2)} s / ${latency.p95.toFixed(2)} s`} />
        </dl>
        {graph && <p>This earlier run used an artificial omission. See Retrieval for the graph’s contribution in normal search.</p>}
      </section>
      <AnswerExample cases={cases} />
    </div>
  );
}

export default function Benchmark() {
  const [group, setGroup] = useState("retrieval");
  const { indexing, models } = results;
  return (
    <div className="benchmark">
      <header>
        <Link to="/" aria-label="Second Brain home"><Brand /></Link>
        <ThemeButton />
        <Link className="btn-primary" to="/notes">Open app <ArrowRight /></Link>
      </header>
      <main>
        <Link to="/" className="return"><ArrowLeft /> Back to demo</Link>
        <div className="bench-title">
          <h1>Benchmark<span>.</span></h1>
          <a className="link" download="second-brain-benchmark.json"
            href={"data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(results, null, 2))}>
            <ArrowDownToLine /> Download results
          </a>
        </div>
        <p className="scope">{total} questions across {indexing.completed} fictional notes and {indexing.atoms} extracted memories.</p>
        <nav aria-label="Benchmark results">
          {groups.map(([key, title]) => (
            <button key={key} aria-pressed={group === key} onClick={() => setGroup(key)}>
              {title} <span>{results[key].cases.length}</span>
            </button>
          ))}
        </nav>
        {group === "retrieval" ? <Retrieval /> : <Graded key={group} graph={group === "graph"} />}
        <details className="method">
          <summary>How we measured it</summary>
          <p>These saved runs used one fictional year of English notes. All {indexing.target} notes were indexed with {indexing.retries} retries. The 80 held-out prompts tested retrieval, while 20 calibration questions and 6 controlled graph questions received graded answers. The groups have different scoring rules and no combined accuracy score.</p>
          <p>Voyage {models.embedding} provided embeddings. We searched up to {models.vector_k} vector hits and {models.graph_k} graph hits, then used {models.reranker} to keep {models.rerank_k} notes. Each required fact could have multiple acceptable sources. Recall gives partial credit for finding some facts.</p>
          <p>Wiro served {models.answer} for answers and {models.judge} as judge. Code checked citations against the original text. The judge scored correctness and grounding against references and evidence. Human review is pending. Response times exclude grading and browser overhead.</p>
          <p>Graph recovery used the earlier v2 pipeline and scoring rubric. The v3 runs measured calibration and natural retrieval. The download includes all graded examples and anonymous retrieval scores in run order.</p>
        </details>
      </main>
    </div>
  );
}
