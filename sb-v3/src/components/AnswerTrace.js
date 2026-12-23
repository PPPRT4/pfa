import React from "react";
import { Activity, Check, Network } from "lucide-react";

export const stages = {
  retrieve: "Searching notes and connections",
  rerank: "Preparing the shortlist",
  select: "Selecting evidence",
  validate: "Verifying citations",
};

const duration = ms => ms < 1000 ? ms + " ms" : (ms / 1000).toFixed(1) + " s";
const origin = doc => doc.graph.length ? doc.vector.length ? "Hybrid" : "Graph" : "Vector";

function Result({ doc, note, cited, onExplore }) {
  if (!note) return <p className="obsolete">Source changed or unavailable</p>;
  const matches = note.aiResult.atoms.filter(a => doc.vector.includes(a.id) || doc.graph.includes(a.id));
  return (
    <details className="hit">
      <summary>{note.title} <span>{doc.rank ? "#" + doc.rank : "Outside shortlist"} · {origin(doc)}{cited && " · Cited"}</span></summary>
      {matches.map(atom => (
        <div key={atom.id}>
          <strong>{doc.graph.includes(atom.id) ? "Neo4j" : "Chroma"}</strong>
          <p>{atom.evidence}</p>
          {atom.relationships.map((rel, index) => <small key={index}>
            {rel.source} → {rel.type.toLowerCase().replaceAll("_", " ")} → {rel.target}
          </small>)}
          {!atom.relationships.length && <small>{atom.entities.map(e => e.name).join(" · ")}</small>}
        </div>
      ))}
      <button className="link" onClick={() => onExplore("note-" + note.id)}>Locate on graph</button>
    </details>
  );
}

export default function AnswerTrace({ trace, sources, notes, onExplore }) {
  const docs = [...trace.documents].sort((a,b) => (a.rank || Infinity) - (b.rank || Infinity));
  const vector = docs.filter(d => d.vector.length);
  const graph = docs.filter(d => d.graph.length);
  const cited = new Set(sources.filter(s => s.type === "note").map(s => s.noteId));
  const graphOnly = graph.filter(d => !d.vector.length && cited.has(d.noteId));
  const current = doc => notes.find(n => n.id === doc.noteId && n.revision === doc.revision);
  const linked = docs.filter(d => cited.has(d.noteId) && current(d));
  const strategy = !docs.length ? "No note hits" : vector.length && graph.length ?
    "Hybrid retrieval" : graph.length ? "Graph retrieval" : "Vector retrieval";
  let contribution = "Graph expansion added no extra passages.";
  if (graphOnly.length) {
    contribution = graphOnly.length + (graphOnly.length === 1 ? " cited note came" : " cited notes came") +
      " only from graph expansion.";
  } else if (graph.length) {
    contribution = cited.size ? "Every cited note was also found by vector search." : "No retrieved note was cited.";
  }
  const steps = {
    retrieve: docs.length ? `Chroma · ${vector.length} notes, Neo4j · ${graph.length} notes` : "No matching indexed notes",
    rerank: trace.ranking === "fallback" ? "Voyage unavailable · kept retrieval order" :
      trace.ranking === "voyage" ? "Voyage reranked the shortlist" : "Reranking skipped · within limit",
    select: trace.modelUsed ? "Wiro · evidence selection" : "No eligible passages · model skipped",
    validate: `${sources.length} verified ${sources.length === 1 ? "excerpt" : "excerpts"}`,
  };
  return <>
    {linked.length > 0 && <button className="link locate" onClick={() => onExplore("note-" + linked[0].noteId,
      linked[1] ? "note-" + linked[1].noteId : undefined)}><Network />
      {linked.length > 1 ? "Trace two sources" : "View source in graph"}</button>}
    <details className="answer-trace">
      <summary><Activity />{strategy}<time>{duration(trace.ms)}</time></summary>
      <ol>{trace.steps.map(step => <li key={step.name}>
        <Check />{steps[step.name]}<time>{duration(step.ms)}</time>
      </li>)}</ol>
      {docs.length > 0 && <p>{contribution}</p>}
      {docs.length > 0 && <h4>Retrieved notes · {docs.filter(d => d.rank).length} of {docs.length} shortlisted</h4>}
      {docs.map(doc => <Result key={doc.noteId} doc={doc} note={current(doc)}
        cited={cited.has(doc.noteId)} onExplore={onExplore} />)}
    </details>
  </>;
}
