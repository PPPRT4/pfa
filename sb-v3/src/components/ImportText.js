import "./ImportText.css";
import React, { useRef, useState } from "react";
import { FileText, Upload, X } from "lucide-react";
import { sections } from "../utils/importText";

export default function ImportText({ onAdd, count }) {
  const dialog = useRef(null);
  const key = "sb_import:" + sessionStorage.getItem("sb_guest_id");
  const [batch, setBatch] = useState(() => JSON.parse(sessionStorage.getItem(key) || "null"));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function remember(value) {
    if (value) sessionStorage.setItem(key, JSON.stringify(value));
    else sessionStorage.removeItem(key);
    setBatch(value);
    setError("");
  }

  async function preview(file) {
    if (!file || busy || batch) return;
    setBusy(true);
    setError("");
    try {
      if (!/\.(txt|md)$/i.test(file.name)) throw new Error("Choose a .txt or .md file.");
      if (file.size > 40000) throw new Error("Use a shorter document. The limit is 8,000 characters.");
      const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      remember({ name: file.name, saved: 0, parts: sections(text).map(content => ({ content, id: crypto.randomUUID() })) });
    } catch (err) {
      setError(err instanceof TypeError ? "Save this file as UTF-8 and try again." : err.message);
    } finally { setBusy(false); }
  }

  async function save() {
    if (busy) return;
    setBusy(true);
    try {
      if (!batch.saved && !batch.started && batch.parts.length > 30 - count) {
        setError("This file needs more note slots. Delete a note or choose a shorter file.");
        return;
      }
      remember({ ...batch, started: true });
      for (let i = batch.saved; i < batch.parts.length; i++) {
        const { content, id } = batch.parts[i];
        await onAdd(content, id, { name: batch.name, part: i + 1, total: batch.parts.length });
        remember({ ...batch, started: true, saved: i + 1 });
      }
      remember(null);
      dialog.current.close();
    } catch (err) {
      setError(err.status ? err.message : "Import interrupted. Resume to confirm the remaining sections.");
    } finally { setBusy(false); }
  }

  const remaining = batch && batch.parts.length - batch.saved;
  return <>
    <button className="btn-ghost import-button" onClick={() => dialog.current.showModal()}>
      <Upload />{batch ? "Resume import" : "Import"}
    </button>
    <dialog className="import-modal" ref={dialog} aria-labelledby="import-title"
      onCancel={event => { if (busy) event.preventDefault(); }}>
      <button className="icon-button" aria-label="Close import" disabled={busy} onClick={() => dialog.current.close()}><X /></button>
      <h2 id="import-title">Import a document</h2>
      {!batch ? <label className="drop" onDragOver={e => e.preventDefault()}
        onDrop={e => { e.preventDefault();
          if (e.dataTransfer.files.length > 1) setError("Choose one document at a time.");
          else preview(e.dataTransfer.files[0]); }}>
        <FileText /><strong>Choose a file or drop it here</strong>
        Plain text or Markdown · UTF-8 · up to 8,000 characters
        <input type="file" accept=".txt,.md" disabled={busy} onChange={e => {
          preview(e.target.files[0]); e.target.value = "";
        }} />
      </label> : <>
        <h3>{batch.name}</h3>
        <p>{batch.saved} of {batch.parts.length} {batch.parts.length === 1 ? "section" : "sections"} saved · {count} of 30 note slots used</p>
        <progress value={batch.saved} max={batch.parts.length} />
        <div className="paper-preview">
          {batch.parts.map(({ content, id }, i) => <section key={id}>
            <strong>Section {i + 1}{i < batch.saved && " · Saved"}</strong>
            <p>{content}</p>
          </section>)}
        </div>
      </>}
      <p>Each section becomes one note of up to 800 characters. Saving sends text to Wiro and Voyage for indexing. Use sample data.</p>
      {error && <p role="alert">{error}</p>}
      {batch && <div className="actions">
        <button className="btn-ghost" disabled={busy} onClick={() => remember(null)}>Discard unsaved</button>
        <button className="btn-primary" disabled={busy} onClick={save}>
          {busy ? "Importing…" : `Save ${remaining} ${remaining === 1 ? "note" : "notes"}`}
        </button>
      </div>}
    </dialog>
  </>;
}
