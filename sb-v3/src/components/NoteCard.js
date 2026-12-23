import React, { useState } from "react";
import { ChevronDown, Pencil, Trash2 } from "lucide-react";
import AddNote, { draftKeyFor } from "./AddNote";
import { TYPE_META } from "../utils/classifier";

const dateFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" });

export default function NoteCard({ note, onUpdate, onDelete, onRetry }) {
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [retrying, setRetrying] = useState(false);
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
          {note.apiStatus === "pending" && <em>{failed ? "Indexing failed" : "Indexing…"}</em>}
        </span>
        <span className="note-title">{title || (!expanded && note.content)}</span>
        {!expanded && title && title !== note.content && <span className="preview">{note.content}</span>}
        <ChevronDown />
      </button>
      {expanded && (
        <div className="details">
          {title !== note.content && <p>{note.content}</p>}
          {summary && summary !== note.content && <p className="summary"><b>Summary</b> {summary}</p>}
          {keywords.length > 0 && <p className="keywords">{keywords.join(" · ")}</p>}
          {failed ? (
            <p role="status">Saved. Your note couldn't be indexed.{" "}
              <button className="link" disabled={retrying} onClick={async () => {
                setRetrying(true);
                setError("");
                try { await onRetry(note.id); }
                catch (err) { setError(err.message); }
                finally { setRetrying(false); }
              }}>Retry indexing</button>
            </p>
          ) : note.apiStatus === "pending" && <p role="status">Saved. Adding to chat and the graph…</p>}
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
