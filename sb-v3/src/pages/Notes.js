import React, { useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { ArrowDownWideNarrow, Menu, MessagesSquare, Search, X, Network, SlidersHorizontal } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import Sidebar from "../components/Sidebar";
import ImportText from "../components/ImportText";
import AddNote from "../components/AddNote";
import NoteCard from "../components/NoteCard";
import ChatView from "../components/ChatView";
import { TYPE_META } from "../utils/classifier";
import { getNotes, postNote, updateNote, deleteNote, retryNote } from "../utils/api";
import "./Notes.css";

const NoteGraph = React.lazy(() => import("../components/NoteGraph"));

export default function Notes() {
  const location = useLocation();
  const [notes, setNotes] = useState([]);
  const [status, setStatus] = useState("loading");
  const [active, setActive] = useState(() => new URLSearchParams(location.search).get("view") === "graph" ? "graph" : "chat");
  const [search, setSearch] = useState("");
  const [oldest, setOldest] = useState(false);
  const menu = useRef(null);
  const editor = useRef(null);
  const finder = useRef(null);
  const [filter, setFilter] = useState("all");
  const [focus, setFocus] = useState(() => location.state?.pathLabels ? { labels: location.state.pathLabels } : null);
  const [syncIssue, setSyncIssue] = useState(false);
  const chat = active === "chat";
  const graph = active === "graph";

  useEffect(() => {
    if (status !== "loading") return;
    let cancelled = false;
    getNotes().then((saved) => {
      if (cancelled) return;
      setNotes((current) => [...current, ...saved.filter((n) => !current.some((c) => c.id === n.id))]);
      setStatus("ready");
    }).catch(() => { if (!cancelled) setStatus("error"); });
    return () => { cancelled = true; };
  }, [status]);

  useEffect(() => {
    const working = notes.filter(n => ["pending", "processing"].includes(n.processingStatus));
    if (!working.length) return;
    let cancelled = false;
    let timer;
    async function refresh() {
      try {
        const saved = await getNotes();
        if (cancelled) return;
        setSyncIssue(false);
        const byId = new Map(saved.map(n => [n.id, n]));
        setNotes(current => current.flatMap(note => {
          if (!working.includes(note)) return [note];
          const latest = byId.get(note.id);
          if (!latest) return [];
          return [latest.revision >= note.revision ? latest : note];
        }));
      } catch {
        if (!cancelled) { setSyncIssue(true); timer = setTimeout(refresh, 5000); }
      }
    }
    timer = setTimeout(refresh, 2500);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [notes]);

  const select = useCallback((id) => {
    menu.current.close();
    setFocus(null);
    setFilter("all");
    setActive(id);
    setSearch("");
    window.scrollTo(0, 0);
  }, []);

  function explore(from, to) {
    select("graph");
    setFocus({ from, to });
  }

  const write = useCallback(() => {
    select("all");
    requestAnimationFrame(() => editor.current?.focus());
  }, [select]);

  useEffect(() => {
    function shortcut(event) {
      if (document.querySelector("dialog[open]")) return;
      if (event.metaKey || event.ctrlKey || event.altKey ||
          event.target.closest("input, textarea, select, [contenteditable]")) return;
      if (event.key === "n") {
        event.preventDefault();
        write();
      } else if (event.key === "/") {
        event.preventDefault();
        if (chat) select("all");
        requestAnimationFrame(() => finder.current?.focus());
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [chat, select, write]);

  async function handleAdd(content, requestId, imported) {
    const saved = await postNote(content, requestId, imported);
    setFilter(imported ? "files" : "all");
    setNotes((prev) => [saved, ...prev.filter((note) => note.id !== saved.id)]);
    setActive((current) => !imported && (current === "graph" || current === "chat") ? current : "all");
    setSearch("");
    setOldest(false);
  }

  async function handleUpdate(id, content) {
    const updated = await updateNote(id, content);
    setNotes((prev) => prev.map((n) => n.id === id ? updated : n));
  }

  async function handleRetry(id) {
    const saved = await retryNote(id);
    setNotes(prev => prev.map(n => n.id === id && n.revision === saved.revision ? saved : n));
  }

  async function handleDelete(id) {
    await deleteNote(id);
    setNotes((prev) => prev.filter((n) => n.id !== id));
  }

  const query = search.trim().toLowerCase();
  const indexed = notes.filter(n => n.processingStatus === "completed");
  const entities = new Set(indexed.flatMap(n => n.aiResult.atoms.flatMap(atom =>
    atom.entities.map(entity => entity.type + ":" + entity.key))));
  const memories = indexed.reduce((total, note) => total + note.aiResult.atoms.length, 0);
  const visible = notes.filter((note) => {
    if (!graph && !chat && active !== "all" && active !== (note.topic || note.aiResult?.type)) return false;
    if (!graph && filter !== "all") {
      if (filter === "files" && !note.imported) return false;
      if (filter === "working" && !["pending", "processing"].includes(note.processingStatus)) return false;
      if (["completed", "failed"].includes(filter) && note.processingStatus !== filter) return false;
    }
    const fields = [note.imported?.name, note.title, note.content, note.aiResult?.summary, ...(note.aiResult?.keywords || [])];
    return !query || fields.join(" ").toLowerCase().includes(query);
  });
  if (oldest) visible.reverse();
  const sidebar = { active, notes, onSelect: select, onWrite: write };
  const navigation = (
    <>
      <button className="icon-button open-menu" aria-label="Open menu" onClick={() => menu.current.showModal()}>
        <Menu />
      </button>
      <Brand />
    </>
  );

  return (
    <div className="workspace">
      <Sidebar {...sidebar} />
      <dialog ref={menu} aria-label="Navigation" onClick={(e) => {
        if (e.target === menu.current) menu.current.close();
      }}>
        <Sidebar {...sidebar} close={() => menu.current.close()} />
      </dialog>

      <main className="notebook">
        {!chat && <div className="topline">
          {navigation}
          <div className="searchbox">
            <Search />
            <input ref={finder} value={search} aria-label="Search notes" placeholder="Search notes, files and entities…"
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") setSearch(""); }} />
            {search ? <button className="icon-button" aria-label="Clear search" onClick={() => setSearch("")}>
              <X />
            </button> : <kbd>/</kbd>}
          </div>
          <div className="utilities">
            <button className="icon-button return-chat" aria-label="Ask notes" onClick={() => select("chat")}>
              <MessagesSquare />
            </button>
            <ImportText count={notes.length} onAdd={handleAdd} />
            <ThemeButton />
          </div>
        </div>}

        {syncIssue && <p role="status">Indexing updates interrupted. Reconnecting…</p>}
        {status === "error" && <p role="alert">Couldn’t load your notes.{" "}
          <button className="link" onClick={() => setStatus("loading")}>Try again</button>
        </p>}
        <ChatView active={chat} notes={notes} status={status} indexed={indexed.length} entityCount={entities.size}
          onSelect={select} onExplore={explore} onWrite={write}>
          {chat && navigation}
        </ChatView>
        {graph && status !== "error" && (
          <React.Suspense fallback={<p role="status">Drawing your graph…</p>}>
            {status === "loading" ? <p role="status">Loading your notes…</p> : (
              <NoteGraph key={focus ? JSON.stringify(focus) : "graph"} focus={focus} notes={visible}
                indexKey={indexed.map(n => n.id + ":" + n.revision).join(",")} searching={Boolean(query)} clearSearch={() => setSearch("")} onWrite={write} />
            )}
          </React.Suspense>
        )}
        <section className="library" hidden={graph || chat}>
          <header>
            <h1>{TYPE_META[active]?.label || "All notes"}<span>.</span></h1>
            <button className="btn-ghost graph-shortcut" onClick={() => select("graph")}><Network />View graph</button>
          </header>
          <div className="overview" aria-label="Workspace totals">
            <span><b>{indexed.length}</b> indexed notes</span><span><b>{memories}</b> memories</span>
            <span><b>{entities.size}</b> entities</span>
          </div>
          <AddNote onAdd={handleAdd} inputRef={editor} />

          <div className="list-tools">
            <h2 className="eyebrow" aria-live="polite">
              {query ? "Search results" : "Saved notes"} &nbsp; / &nbsp; {visible.length}
            </h2>
            <label className="picker status-filter"><SlidersHorizontal />
              {{ all: "Filter", files: "Files", completed: "Indexed", working: "Indexing", failed: "Failed" }[filter]}
              <select aria-label="Filter notes" value={filter} onChange={e => setFilter(e.target.value)}>
                <option value="all">All notes</option><option value="files">Imported files</option>
                <option value="completed">Indexed</option><option value="working">Indexing</option>
                <option value="failed">Failed</option>
              </select>
            </label>
            <button className="btn-ghost" onClick={() => setOldest(!oldest)}>
              <ArrowDownWideNarrow />{oldest ? "Oldest first" : "Newest first"}
            </button>
          </div>
          {status === "loading" && <p role="status">Loading your notes…</p>}
          {status === "ready" && visible.length === 0 && (
            <div className="empty">
              <img src="/boat.svg" alt="" />
              <h2>{query || filter !== "all" ? "No matching notes" : active === "all" ? "A blank page" : "Nothing here yet"}</h2>
              {query || filter !== "all" || active !== "all"
                ? <button className="link" onClick={() => select("all")}>Show all notes</button>
                : <p>Write your first note above. It’ll be sorted into a category as you save.</p>}
            </div>
          )}
          {visible.map((note) => (
            <NoteCard key={note.id} note={note} onExplore={explore} onUpdate={handleUpdate} onRetry={handleRetry} onDelete={handleDelete} />
          ))}
        </section>
      </main>
    </div>
  );
}
