import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, BookOpen, MessageSquare, RotateCcw, X } from "lucide-react";
import { askNotes } from "../utils/api";

function Citation({ source, notes, number }) {
  const fromNote = source.type === "note";
  const note = fromNote && notes.find(n => n.id === source.noteId && n.revision === source.revision);
  const Icon = fromNote ? BookOpen : MessageSquare;
  const title = fromNote ? source.title : "Your message";
  const offset = note ? note.content.indexOf(source.evidence) : -1;
  return (
    <details className="citation" onToggle={e => {
      if (e.currentTarget.open) e.currentTarget.scrollIntoView?.({ block: "nearest" });
    }}>
      <summary><Icon size={14} aria-hidden="true" />{number ? `${number}. ${title}` : title}</summary>
      {offset >= 0 ? (
        <p>{note.content.slice(0, offset)}<mark>{source.evidence}</mark>
          {note.content.slice(offset + source.evidence.length)}</p>
      ) : (
        <>
          <p>{source.evidence}</p>
          {fromNote && <small>The original note has changed or is unavailable.</small>}
        </>
      )}
    </details>
  );
}

export default function ChatView({ active, notes, onWrite, onClose }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const stream = useRef(null);
  const input = useRef(null);

  useEffect(() => {
    if (active) stream.current.scrollTop = stream.current.scrollHeight;
  }, [active, messages, loading]);

  async function submit(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || loading) return;
    setError("");
    setMessages((prev) => [...prev, { role: "You", text }]);
    setQuestion("");
    setLoading(true);
    try {
      const { answer, sources, status } = await askNotes(text);
      setMessages((prev) => [...prev, { role: "Second Brain", text: answer, sources, status }]);
    } catch (err) {
      setMessages((prev) => prev.slice(0, -1));
      setQuestion(text);
      setError(err.message);
    } finally {
      setLoading(false);
      requestAnimationFrame(() => input.current?.focus());
    }
  }

  const prompts = notes.some(n => n.content?.includes("Mom’s birthday picnic"))
    ? ["When and where is Mom’s birthday picnic?", "What gift did I plan for Mom, and where can I buy it?",
      "Where am I meeting the person bringing the lemon cake?"]
    : ["What plans have I made?",
      notes.some(n => n.topic === "Task") ? "Which tasks are on my list?" : "What ideas have I saved?"];

  return (
    <aside id="ask-notes" aria-label="Ask notes" hidden={!active} className="chat">
      <header>
        <h2>Ask notes<span>.</span></h2>
        {messages.length > 0 && (
          <button disabled={loading} className="btn-ghost" onClick={() => { setMessages([]); setError(""); }}>
            <RotateCcw />Clear chat
          </button>
        )}
        <button className="icon-button" aria-label="Close chat" onClick={onClose}><X /></button>
      </header>
      <div className="stream" ref={stream} role="log" aria-label="Chat conversation">
        {!messages.length && (
          <div className="chat-start">
            <img src="/boat.svg" alt="" />
            <h2>{notes.length ? "What do you want to recall?" : "What would you like to ask?"}</h2>
            {notes.length ? prompts.map((prompt) => (
              <button key={prompt} onClick={() => { setQuestion(prompt); input.current.focus(); }}>
                {prompt}<ArrowUpRight />
              </button>
            )) : <button onClick={onWrite}>Write your first note <ArrowUpRight /></button>}
          </div>
        )}
        {messages.map(({ role, text, sources, status }, i) => (
          <div key={i} className="message">
            <b className="eyebrow">{role}{status === "partial" && " · Partial answer"}</b>
            <p>{text}</p>
            {sources?.length > 0 && (
              <div className="citations" aria-label="Sources">
                {sources.map((source, index) => (
                  <Citation key={index} source={source} notes={notes} number={sources.length > 1 ? index + 1 : null} />
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && <p role="status">Checking sources…</p>}
      </div>
      {error && <p role="alert">{error}</p>}
      <form className="ask" onSubmit={submit}>
        <textarea placeholder="Ask a question about your notes…" aria-label="Your question" rows={2} maxLength={1000}
          value={question} ref={input} disabled={loading}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
          }} />
        <button className="btn-primary" disabled={loading || !question.trim()} aria-label="Send question">
          <ArrowUp />
        </button>
      </form>
      <small>Answers use only your saved notes and the current message.</small>
    </aside>
  );
}
