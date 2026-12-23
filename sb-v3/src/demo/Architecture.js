import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowLeft, ArrowRight, Binary, Blocks, BookOpen, Bot, CheckCheck, Combine,
  Database, FileText, GitBranch, Network, Search, Workflow } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import "./Architecture.css";

const steps = {
  capture: [FileText, "Capture", "React + FastAPI", "Write a note or preview a UTF-8 text or Markdown file. The browser divides long files into sections. FastAPI checks the guest, quota and request ID before accepting each note."],
  store: [Database, "Save the original", "PostgreSQL", "The original text, owner, revision and indexing job are saved together. The worker retries temporary failures. A newer edit prevents an older job from publishing stale results."],
  extract: [Blocks, "Extract memories", "Wiro", "The model proposes individual facts, tasks, entities and relationships. Each extracted memory must include a verbatim excerpt from the note. The server assigns IDs and checks relationship endpoints."],
  vectors: [Binary, "Index meaning", "Voyage → Chroma", "Voyage embeds each extracted memory. Chroma stores vectors in a guest-specific collection with the note ID and revision."],
  edges: [Network, "Connect entities", "Neo4j", "The worker links notes to memories and their entities, normalizing names within each owner and entity type. Each relationship points back to its source memory."],
  ready: [CheckCheck, "Publish", "PostgreSQL", "Only a completed revision is eligible for the knowledge graph and answer retrieval. The ten starter notes reuse prepared memories and vectors."],
  ask: [Workflow, "Ask a question", "FastAPI → LangGraph", "The API authenticates the guest and starts one graph run. LangGraph coordinates retrieval, ranking, evidence selection and validation. Earlier conversations are kept in this tab and stay out of the prompt."],
  search: [Search, "Search by meaning", "Voyage + Chroma", "Voyage embeds the question. Chroma finds similar memories, and PostgreSQL checks each match against the guest’s indexed note revisions."],
  expand: [GitBranch, "Expand through entities", "Neo4j", "GraphRAG starts from matching entity names and vector hits. Neo4j finds additional memories through shared entities and nearby relationships. Exploring longer paths in the map is a separate action."],
  rank: [Combine, "Merge and rank", "Voyage reranker", "The app interleaves vector and graph candidates, then groups memories by note. It reranks longer lists and skips the call when all candidates fit. If reranking fails, the original retrieval order is used."],
  choose: [Bot, "Select evidence", "Wiro", "The model selects relevant excerpts from the shortlisted notes and explicit facts in the current message. It can flag incomplete support or insufficient evidence. There is no web search."],
  cite: [BookOpen, "Verify and cite", "Python + PostgreSQL", "The server assembles the answer from approved evidence and checks citations against current note text and revisions. Chat streams progress first, then shows the checked answer with its sources."],
};
const flows = {
  Answer: [["ask"], ["search"], ["expand"], ["rank"], ["choose"], ["cite"]],
  Ingestion: [["capture"], ["store"], ["extract"], ["vectors", "edges"], ["ready"]],
};

export default function Architecture() {
  const [flow, setFlow] = useState("Answer");
  const [selected, select] = useState("expand");
  const [Icon, title, tech, description] = steps[selected];
  return <div className="architecture">
    <header><Link to="/"><Brand /></Link><ThemeButton />
      <Link className="btn-primary" to="/notes">Open app <ArrowRight /></Link>
    </header>
    <main>
      <Link to="/" className="back"><ArrowLeft />Back to demo</Link>
      <h1>How it works<span>.</span></h1>
      <p>Follow a note from capture to citation. Select a step to inspect its role.</p>
      <div className="flow-tabs">
        {Object.keys(flows).map(key => <button key={key} aria-pressed={flow === key}
          onClick={() => { setFlow(key); select(flows[key][0][0]); }}>{key}</button>)}
      </div>
      <div className="blueprint">
        <div className="flow" aria-label={flow + " pipeline"}>
          {flows[flow].map((row, index) => <React.Fragment key={row[0]}>
            {index > 0 && <ArrowDown aria-hidden="true" />}
            <div className="flow-row">
              {row.map(id => {
                const [Tool, label, service] = steps[id];
                return <button key={id} onClick={() => select(id)} aria-pressed={selected === id}>
                  <Tool /><span>{label}</span><small>{service}</small>
                </button>;
              })}
            </div>
          </React.Fragment>)}
        </div>
        <div className="flow-info">
          <section aria-live="polite">
            <Icon /><p>{tech}</p><h2>{title}</h2><p>{description}</p>
          </section>
          <details open>
            <summary>Tools and MCP</summary>
            <p>The app calls Chroma, Neo4j, Voyage and Wiro directly. No external Model Context Protocol (MCP) tools are connected in this deployment.</p>
            <p>Open the activity row under a chat answer to inspect retrieval results, skipped calls and timing.</p>
          </details>
          <Link className="link" to="/benchmark">Explore the benchmark <ArrowRight /></Link>
        </div>
      </div>
    </main>
  </div>;
}
