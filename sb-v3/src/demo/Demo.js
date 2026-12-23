import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowRight, ChevronRight } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import examples from "./examples.json";
import "./Demo.css";

const steps = [
  ["Capture a thought", "Write a note in your own words. Second Brain separates distinct facts, tasks and reminders while keeping each one linked to your original text."],
  ["Follow the connections", "Open the graph to explore people, projects and places across notes. Filter by date to see how your notebook changed over time."],
  ["Ask in plain English", "Search finds related ideas by meaning and follows connections in the graph. The assistant ranks the notes and selects passages that support an answer."],
  ["Check the source", "Open a citation to read the original context. When a detail is missing, the assistant can share what it found or say it doesn’t know."]
];

function Examples() {
  const [index, select] = useState(0);
  const item = examples[index];
  return <section id="examples" className="tour-examples">
    <div className="tour-kicker">01 / Guided examples</div>
    <h2>A year in Yasmine’s notebook</h2>
    <p>Yasmine is a fictional designer in Tunis. Pick a question to explore a recorded answer from her 300 notes.</p>
    <div className="tour-grid">
      <div className="tour-options">
        {examples.map((e, i) => <button key={e.label} onClick={() => select(i)}
          aria-pressed={index === i} aria-controls="tour-answer">{e.label}<ChevronRight /></button>)}
      </div>
      <article id="tour-answer" aria-live="polite">
        <h3>{item.question}</h3>
        <div className="tour-kicker">{({supported:"Supported by notes", partial:"Partial answer", insufficient:"Insufficient evidence"})[item.status]}</div>
        <p>{item.answer}</p>
        {item.notes.map(note => <details key={note.date}>
          <summary>Source note · {new Date(note.date + "T12:00:00").toLocaleDateString("en-GB", {dateStyle:"long"})}</summary>
          <p>{note.text}</p>
        </details>)}
        {!item.notes.length && <small>The only suggested code appeared in a copied instruction. The assistant found no reliable source for the real code.</small>}
      </article>
    </div>
  </section>;
}

function Results() {
  return <section id="results">
    <div className="tour-kicker">03 / Evaluation · v3</div>
    <h2>How well did it work?</h2>
    <p>We tested 20 calibration questions on Yasmine’s notebook. GPT-6.1 Terra graded the answers. Code checked the quoted text against the original notes.</p>
    <dl className="tour-metrics">
      {[["95%", "Mean correctness", "20 graded answers"], ["100%", "Citation validity", "16 replies with citations"],
        ["92.2%", "Citation coverage", "17 questions needing evidence"], ["4.68 s", "Median response time", "20 chat requests"]].map(([value, name, count]) =>
        <div key={name}><dt>{name}</dt><dd>{value}</dd><small>{count}</small></div>)}
    </dl>
    <p>All three questions that lacked evidence received a refusal. The assistant also declined one question with an expected answer. A note gave a survey count but didn’t name the project.</p>
    <details><summary>How much did the graph help?</summary>
      <p>We tested retrieval separately on 80 held-out questions. Of the 69 that required saved notes, the graph supplied evidence missed by vector search for one question. After reranking, the top ten notes contained all required evidence for 68 of 69 questions.</p>
      <p>These figures measure retrieval only. The 80 answers haven’t been graded. The smaller calibration sample gives an early estimate of answer quality.</p>
    </details>
    <details><summary>What do the scores measure?</summary>
      <p>Correctness averages the judge’s scores on a four-point maximum. Validity checks whether every citation in a reply matches its source. Coverage measures how much of the required evidence each answer cited. A genuine quote can still be incomplete.</p>
      <p>Response time excludes browser and evaluation time. The median was 4.68 seconds and the 95th percentile was 8.17 seconds.</p>
    </details>
  </section>;
}

export default function Demo() {
  const signedIn = Boolean(sessionStorage.getItem("sb_token"));
  const access = <Link className="btn-primary" to={signedIn ? "/notes" : "/login"}>
    {signedIn ? "Open notebook" : "Sign in"} <ArrowRight /></Link>;
  return <main className="tour">
    <header><Brand /><nav aria-label="Demo"><a href="#examples">Examples</a><a href="#features">How it works</a><a href="#results">Results</a></nav><ThemeButton />{access}</header>
    <div className="tour-hero">
      <div><div className="tour-kicker">Second Brain / Personal notebook</div>
        <h1>What did I write<br />about <em>that<span>?</span></em></h1>
        <p>Ask a question across months of scattered notes. Follow the answer back to the words you wrote.</p>
        <a href="#examples" className="btn-primary">Explore the notebook <ArrowDown /></a>
        <a href="#results" className="tour-text">See results</a>
      </div>
      <div className="tour-print" aria-hidden="true"><div>“Leila asked for another jar of the runny lemon jam.”<small>Yasmine · 30 October 2025</small></div></div>
    </div>
    <Examples />
    <section id="features"><div className="tour-kicker">02 / Features</div><h2>From a note to an answer</h2>
      <div className="tour-steps">{steps.map(([title, text], i) => <div key={title}><span>0{i+1}</span><h3>{title}</h3><p>{text}</p></div>)}</div>
    </section>
    <Results />
    <footer><Brand />{access}</footer>
  </main>;
}
