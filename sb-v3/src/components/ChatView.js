import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, RotateCcw } from "lucide-react";
import { askNotes } from "../utils/api";

export default function ChatView({ active, notes, onWrite }) {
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
      const answer = await askNotes(text);
      setMessages((prev) => [...prev, { role: "Second Brain", text: answer }]);
    } catch (err) {
      setMessages((prev) => prev.slice(0, -1));
      setQuestion(text);
      setError(err.message);
    } finally {
      setLoading(false);
      requestAnimationFrame(() => input.current?.focus());
    }
  }

  const prompts = ["What are the main themes in my notes?",
    notes.some((n) => n.topic === "Task") ? "Which tasks are on my list?" : "What ideas have I saved?"];

  return (
    <section hidden={!active} className="chat">
      <header>
        <h1>Ask notes<span>.</span></h1>
        {messages.length > 0 && (
          <button disabled={loading} className="btn-ghost" onClick={() => { setMessages([]); setError(""); }}>
            <RotateCcw />Clear chat
          </button>
        )}
      </header>
      <div className="stream" ref={stream} role="log" aria-label="Chat conversation">
        {!messages.length && (
          <div className="chat-start">
            <img src="/boat.svg" alt="" />
            <h2>{notes.length ? "What do you want to recall?" : "Start with a note"}</h2>
            {notes.length ? prompts.map((prompt) => (
              <button key={prompt} onClick={() => { setQuestion(prompt); input.current.focus(); }}>
                {prompt}<ArrowUpRight />
              </button>
            )) : <button onClick={onWrite}>Write your first note <ArrowUpRight /></button>}
          </div>
        )}
        {messages.map(({ role, text }, i) => (
          <div key={i} className="message">
            <b className="eyebrow">{role}</b>
            <p>{text}</p>
          </div>
        ))}
        {loading && <p role="status">Looking through your notes…</p>}
      </div>
      {error && <p role="alert">{error}</p>}
      <form className="ask" onSubmit={submit}>
        <textarea placeholder="Ask a question about your notes…" aria-label="Your question" rows={2}
          value={question} ref={input} disabled={loading || !notes.length}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
          }} />
        <button className="btn-primary" disabled={loading || !question.trim() || !notes.length} aria-label="Send question">
          <ArrowUp />
        </button>
      </form>
      <small>Each question is answered independently. Check important details in your notes.</small>
    </section>
  );
}
