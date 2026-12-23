import React, { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDownWideNarrow, Menu, Search, X } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import Sidebar from "../components/Sidebar";
import AddNote from "../components/AddNote";
import NoteCard from "../components/NoteCard";
import ChatView from "../components/ChatView";
import { TYPE_META } from "../utils/classifier";
import { getNotes, postNote, updateNote, deleteNote, retryNote } from "../utils/api";
import "./Notes.css";

const NoteGraph = React.lazy(() => import("../components/NoteGraph"));

export default function Notes() {
  const [notes, setNotes] = useState([]);
  const [status, setStatus] = useState("loading");
  const [active, setActive] = useState("all");
  const [search, setSearch] = useState("");
  const [oldest, setOldest] = useState(false);
  const menu = useRef(null);
  const editor = useRef(null);
  const finder = useRef(null);
  const [chat, setChat] = useState(false);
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
        const byId = new Map(saved.map(n => [n.id, n]));
        setNotes(current => current.flatMap(note => {
          if (!working.includes(note)) return [note];
          const latest = byId.get(note.id);
          if (!latest) return [];
          return [latest.revision >= note.revision ? latest : note];
        }));
      } catch {
        if (!cancelled) timer = setTimeout(refresh, 5000);
      }
    }
    timer = setTimeout(refresh, 2500);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [notes]);

  const select = useCallback((id) => {
    menu.current.close();
    if (id === "chat") {
      setChat(open => !open);
      return;
    }
    setActive(id);
    setSearch("");
    window.scrollTo(0, 0);
  }, []);

  const write = useCallback(() => {
    setChat(false);
    select("all");
    requestAnimationFrame(() => editor.current?.focus());
  }, [select]);

  useEffect(() => {
    function shortcut(event) {
      if (event.metaKey || event.ctrlKey || event.altKey || menu.current.open ||
          event.target.closest("input, textarea, select, [contenteditable]")) return;
      if (event.key === "n") {
        event.preventDefault();
        write();
      } else if (event.key === "/") {
        event.preventDefault();
        setChat(false);
        requestAnimationFrame(() => finder.current?.focus());
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [write]);

  async function handleAdd(content, requestId) {
    const saved = await postNote(content, requestId);
    setNotes((prev) => [saved, ...prev.filter((note) => note.id !== saved.id)]);
    setActive((current) => current === "graph" ? current : "all");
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
  const visible = notes.filter((note) => {
    if (!graph && active !== "all" && active !== (note.topic || note.aiResult?.type)) return false;
    const fields = [note.title, note.content, note.aiResult?.summary, ...(note.aiResult?.keywords || [])];
    return !query || fields.join(" ").toLowerCase().includes(query);
  });
  if (oldest) visible.reverse();
  const sidebar = { active, chat, notes, onSelect: select, onWrite: write };
  const date = new Date().toLocaleDateString("en", { weekday: "long", month: "long", day: "numeric" });

  return (
    <div className="workspace" data-chat={chat}>
      <Sidebar {...sidebar} />
      <dialog ref={menu} aria-label="Navigation" onClick={(e) => {
        if (e.target === menu.current) menu.current.close();
      }}>
        <Sidebar {...sidebar} close={() => menu.current.close()} />
      </dialog>

      <main className="notebook">
        <div className="topline">
          <button className="icon-button open-menu" aria-label="Open menu" onClick={() => menu.current.showModal()}>
            <Menu />
          </button>
          <Brand />
          <div className="searchbox">
            <Search />
            <input ref={finder} value={search} aria-label="Search notes" placeholder="Search notes…"
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") setSearch(""); }} />
            {search ? <button className="icon-button" aria-label="Clear search" onClick={() => setSearch("")}>
              <X />
            </button> : <kbd>/</kbd>}
          </div>
          <ThemeButton />
        </div>

        {status === "error" && <p role="alert">Couldn’t load your notes.{" "}
          <button className="link" onClick={() => setStatus("loading")}>Try again</button>
        </p>}
        {graph && status !== "error" && (
          <React.Suspense fallback={<p role="status">Drawing your graph…</p>}>
            {status === "loading" ? <p role="status">Loading your notes…</p> : (
              <NoteGraph notes={visible} searching={Boolean(query)} clearSearch={() => setSearch("")} onWrite={write} />
            )}
          </React.Suspense>
        )}
        <section className="library" hidden={graph}>
          <header>
            <h1>{TYPE_META[active]?.label || "All notes"}<span>.</span></h1>
            <time>{date}</time>
          </header>
          <AddNote onAdd={handleAdd} inputRef={editor} />

          <div className="list-tools">
            <h2 className="eyebrow" aria-live="polite">
              {query ? "Search results" : "Saved notes"} &nbsp; / &nbsp; {visible.length}
            </h2>
            <button className="btn-ghost" onClick={() => setOldest(!oldest)}>
              <ArrowDownWideNarrow />{oldest ? "Oldest first" : "Newest first"}
            </button>
          </div>
          {status === "loading" && <p role="status">Loading your notes…</p>}
          {status === "ready" && visible.length === 0 && (
            <div className="empty">
              <img src="/boat.svg" alt="" />
              <h2>{query ? "No matching notes" : active === "all" ? "A blank page" : "Nothing here yet"}</h2>
              {query || active !== "all"
                ? <button className="link" onClick={() => select("all")}>Show all notes</button>
                : <p>Write your first note above. It’ll be sorted into a category as you save.</p>}
            </div>
          )}
          {visible.map((note) => (
            <NoteCard key={note.id} note={note} onUpdate={handleUpdate} onRetry={handleRetry} onDelete={handleDelete} />
          ))}
        </section>
      </main>
      <ChatView active={chat} notes={notes} onWrite={write} onClose={() => setChat(false)} />
    </div>
  );
}
