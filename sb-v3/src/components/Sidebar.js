import React from "react";
import { BookCopy, Network, LogOut, MessagesSquare, Plus, X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { signOut } from "../utils/api";
import { NOTE_TYPES, TYPE_META } from "../utils/classifier";
import { Brand } from "./Brand";

export default function Sidebar({ notes, active, onSelect, onWrite, close }) {
  const navigate = useNavigate();
  const username = sessionStorage.getItem("sb_user") || "Reader";
  const pending = notes.filter((note) => note.apiStatus === "pending").length;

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
      <button className="btn-primary" onClick={onWrite}><Plus />New note<kbd>N</kbd></button>
      <nav aria-label="Notebook">
        {link("all", BookCopy, "All notes", notes.length)}
        {link("graph", Network, "Note graph")}
        {link("chat", MessagesSquare, "Ask notes")}
        <h2 className="eyebrow">Categories</h2>
        {NOTE_TYPES.map((type) => link(type, TYPE_META[type].Icon, TYPE_META[type].label,
          notes.filter((note) => note.topic === type || note.aiResult?.type === type).length))}
      </nav>
      <div className="rail-foot">
        {pending > 0 && <p role="status">{pending} awaiting indexing</p>}
        <div className="landscape" />
        <div className="profile">
          <span>{username.charAt(0).toUpperCase()}</span>
          <strong>{username}</strong>
          <button className="icon-button" title="Sign out" aria-label="Sign out"
            onClick={() => { signOut(); navigate("/", { replace: true }); }}><LogOut /></button>
        </div>
      </div>
    </aside>
  );
}
