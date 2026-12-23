import React from "react";
import { BookCopy, ChartNoAxesColumn, Network, ArrowLeft, Workflow, MessagesSquare, Plus, X } from "lucide-react";
import { Link } from "react-router-dom";
import { NOTE_TYPES, TYPE_META } from "../utils/classifier";
import { Brand } from "./Brand";

export default function Sidebar({ notes, active, onSelect, onWrite, close }) {
  const pending = notes.filter((note) => ["pending", "processing"].includes(note.processingStatus)).length;

  function link(id, Icon, label, count) {
    return (
      <button key={id} onClick={() => onSelect(id)} aria-current={active === id ? "page" : undefined}>
        <Icon className={TYPE_META[id] ? id : undefined} />{label}
        {count != null && <small>{count}</small>}
      </button>
    );
  }

  return (
    <aside className="rail">
      <div className="rail-header">
        <Brand />
        {close && <button className="icon-button" aria-label="Close menu" onClick={close}><X /></button>}
      </div>
      <nav aria-label="Second Brain">
        <button className="btn-primary" aria-current={active === "chat" ? "page" : undefined} onClick={() => onSelect("chat")}>
          <MessagesSquare />Ask notes
        </button>
        <button onClick={onWrite}><Plus />Add note<kbd>N</kbd></button>
        {link("graph", Network, "Note graph")}
        {link("all", BookCopy, "All notes", notes.length)}
        <h2 className="eyebrow">Categories</h2>
        {NOTE_TYPES.map((type) => link(type, TYPE_META[type].Icon, TYPE_META[type].label,
          notes.filter((note) => note.topic === type || note.aiResult?.type === type).length))}
      </nav>
      <div className="rail-foot">
        {pending > 0 && <p role="status">{pending} awaiting indexing</p>}
        <div className="landscape" />
        <div className="guest-links">
          <Link className="btn-ghost" to="/#architecture"><Workflow />Architecture</Link>
          <Link className="btn-ghost" to="/#benchmark"><ChartNoAxesColumn />Benchmark</Link>
          <Link className="btn-ghost" to="/"><ArrowLeft />Back to demo</Link>
          <small>Guest data expires after 24 hours of inactivity.</small>
        </div>
      </div>
    </aside>
  );
}
