import React, { useState } from "react";
import { ChevronDown, Pencil, Trash2, Network, FileText } from "lucide-react";
import AddNote, { draftKeyFor } from "./AddNote";
import { TYPE_META } from "../utils/classifier";

const dateFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" });

export default function NoteCard({ note, onUpdate, onDelete, onRetry, onExplore }) {
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const ready = note.processingStatus === "completed";
  const failed = note.processingStatus === "failed";
  const [error, setError] = useState("");
  const type = note.topic || note.aiResult?.type || "Idea";
  const { Icon } = TYPE_META[type] || TYPE_META.Idea;
  const title = note.title && note.title !== "Untitled" ? note.title : "";
  const { summary, keywords = [] } = note.aiResult || {};

  async function remove() {
    const key = draftKeyFor(note.id);
    setDeleting(true);
    try {
      await onDelete(note.id);
      sessionStorage.removeItem(key);
    } catch (err) {
      setError(err.status === 429 ? err.message : "Deletion was not confirmed. Refresh to check.");
      setDeleting(false);
    }
  }

  if (editing) {
    return <AddNote note={note} onCancel={() => setEditing(false)} onAdd={async (content) => {
      await onUpdate(note.id, content);
      setEditing(false);
    }} />;
  }

  return (
    <article className="note">
      <button className="note-summary" aria-expanded={expanded}
        onClick={() => { setExpanded(!expanded); setConfirm(false); }}>
        <span className="metadata">
          <span className={type}><Icon />{type}</span>
          <time dateTime={note.createdAt}>{dateFormat.format(new Date(note.createdAt))}</time>
          {note.imported && <span className="file-tag"><FileText />{note.imported.name} · {note.imported.part}/{note.imported.total}</span>}
          <em data-state={note.processingStatus}>{ready ? "Indexed" : failed ? "Indexing failed" :
            note.processingStatus === "processing" ? "Indexing…" : note.attempts ? "Retry scheduled" :
            note.processingStatus === "pending" ? "Queued" : "Unindexed"}</em>
        </span>
        <span className="note-title">{title || (!expanded && note.content)}</span>
        {!expanded && title && title !== note.content && <span className="preview">{note.content}</span>}
        <ChevronDown />
      </button>
      {expanded && (
        <div className="details">
          {title !== note.content && <p>{note.content}</p>}
          {summary && summary !== note.content && <p className="summary"><b>Summary</b> {summary}</p>}
          {ready && <div className="note-context">
            <button className="link" onClick={() => onExplore("note-" + note.id)}><Network />Open in graph</button>
            {keywords.map(word => <span key={word}>{word}</span>)}
          </div>}
          {ready && note.aiResult.atoms.length > 0 && <details className="atoms">
            <summary>Extracted memories ({note.aiResult.atoms.length}) · Revision {note.revision}</summary>
            {note.aiResult.atoms.map(atom => <p key={atom.id}><strong>{atom.type}</strong> {atom.text}</p>)}
          </details>}
          {failed ? (
            <p role="status">Saved, but unavailable to search by meaning or in the graph.{" "}
              <button className="link" disabled={retrying} onClick={async () => {
                setRetrying(true);
                setError("");
                try { await onRetry(note.id); }
                catch (err) { setError(err.message); }
                finally { setRetrying(false); }
              }}>Retry indexing</button>
            </p>
          ) : note.apiStatus === "pending" && <p role="status">Saved. {note.aiResult.atoms.length ? "Building indexes…" : "Preparing searchable memories…"}</p>}
          <div className="actions">
            {confirm ? (
              <>
                <span>Delete this note and its draft?</span>
                <button className="btn-ghost" disabled={deleting} onClick={() => setConfirm(false)}>Cancel</button>
                <button className="action danger" disabled={deleting} onClick={remove}>
                  {deleting ? "Deleting…" : "Confirm delete"}
                </button>
              </>
            ) : (
              <>
                <button className="action" onClick={() => setEditing(true)}><Pencil />Edit</button>
                <button className="action danger" onClick={() => setConfirm(true)}><Trash2 />Delete</button>
              </>
            )}
          </div>
          {error && <p role="alert">{error}</p>}
        </div>
      )}
    </article>
  );
}
