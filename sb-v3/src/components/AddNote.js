import React, { useRef, useState } from "react";
import { ArrowUp, ChevronDown, Tag } from "lucide-react";
import { NOTE_TYPES } from "../utils/classifier";

const LIMIT = 800;

export function draftKeyFor(noteId) {
  const key = "sb_guest_draft:" + sessionStorage.getItem("sb_guest_id");
  return noteId ? key + ":" + noteId : key;
}

export default function AddNote({ onAdd, note, onCancel, inputRef }) {
  const key = draftKeyFor(note?.id);
  const [draft, setDraft] = useState(() => JSON.parse(sessionStorage.getItem(key) || "null"));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const submitting = useRef(false);
  const text = draft?.text ?? note?.content ?? "";
  const length = Array.from(text).length;
  const prefix = NOTE_TYPES.find((type) => text.startsWith(type + ": ")) || "";

  function change(value) {
    const next = { text: value, id: crypto.randomUUID() };
    sessionStorage.setItem(key, JSON.stringify(next));
    setDraft(next);
    setError("");
  }

  function changePrefix(type) {
    const body = prefix ? text.slice(prefix.length + 2) : text;
    change(type ? type + ": " + body : body);
    inputRef?.current?.focus();
  }

  async function submit(event) {
    event.preventDefault();
    if (submitting.current || !draft || !text.trim() || length > LIMIT) return;
    submitting.current = true;
    setLoading(true);
    setError("");
    try {
      await onAdd(text.trim(), draft.id);
      // The user may already have started a different draft in this tab.
      if (JSON.parse(sessionStorage.getItem(key) || "null")?.id === draft.id) {
        sessionStorage.removeItem(key);
        setDraft(null);
      }
    } catch (err) {
      setError(err.status === 429 ? err.message : "Save not confirmed. Your draft is still here. Try again.");
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <form className="editor" onSubmit={submit}>
      <textarea aria-label={note ? "Edit note" : "New note"} placeholder="Capture a thought, a plan or a detail…"
        rows={note ? 6 : 2} ref={inputRef} autoFocus={Boolean(note)}
        value={text} disabled={loading} onChange={(event) => change(event.target.value)}
        onKeyDown={(event) => {
          if ((event.metaKey || event.ctrlKey) && event.key === "Enter") submit(event);
        }} />
      {error && <p role="alert">{error}</p>}
      <div className="editor-actions">
        <label className="picker">
          <Tag />{prefix || "Add prefix"}<ChevronDown />
          <select aria-label="Note prefix" disabled={loading} value={prefix}
            onChange={(event) => changePrefix(event.target.value)}>
            <option value="">No prefix</option>
            {NOTE_TYPES.map((type) => <option key={type}>{type}</option>)}
          </select>
        </label>
        <small className={length > LIMIT ? "danger" : ""}>{length} / {LIMIT}</small>
        {note && <button type="button" className="btn-ghost" disabled={loading}
          onClick={() => { sessionStorage.removeItem(key); onCancel(); }}>Cancel</button>}
        <button type="submit" className="btn-primary" title="Save (Ctrl or ⌘ + Enter)"
          disabled={loading || !draft || !text.trim() || length > LIMIT}>
          {loading ? "Saving…" : note ? "Save changes" : "Save note"}<ArrowUp />
        </button>
      </div>
    </form>
  );
}
