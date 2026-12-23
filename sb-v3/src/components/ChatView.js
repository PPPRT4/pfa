import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, BookOpen, MessageSquare, History, Plus, Trash2, X } from "lucide-react";
import AnswerTrace, { stages } from "./AnswerTrace";
import useConversations from "./useConversations";
import "./ChatView.css";
import { askNotes } from "../utils/api";

const empty = [];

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

export default function ChatView({ active, notes, onWrite, onClose, onExplore }) {
  const { current, threads, append, remove, choose, storageError } = useConversations();
  const [history, setHistory] = useState(false);
  const [stage, setStage] = useState("");
  const [pending, setPending] = useState("");
  const messages = current?.messages || empty;
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const stream = useRef(null);
  const input = useRef(null);

  useEffect(() => {
    if (active) stream.current.scrollTop = stream.current.scrollHeight;
  }, [active, messages, loading, history]);

  async function submit(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || loading) return;
    setError("");
    setPending(text);
    setStage("");
    setQuestion("");
    setLoading(true);
    try {
      const { answer, sources, status, trace } = await askNotes(text, setStage);
      append(text, { role: "Second Brain", text: answer, sources, status, trace });
    } catch (err) {
      setQuestion(text);
      setError(err.stage ? stages[err.stage] + " failed. " + err.message : err.message);
    } finally {
      setLoading(false);
      setPending("");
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
        <button className="icon-button" title="History" aria-label="Conversation history" aria-expanded={history}
          disabled={loading} onClick={() => setHistory(!history)}><History /></button>
        <button className="icon-button" title="New chat" aria-label="New chat" disabled={loading}
          onClick={() => { choose(undefined); setHistory(false); setError(""); }}><Plus /></button>
        <button className="icon-button" aria-label="Close chat" onClick={onClose}><X /></button>
      </header>
      {storageError && <p role="alert">History couldn’t be saved in this tab.</p>}
      {history && <section className="chat-history">
        <h3>Recent conversations</h3>
        <p>Up to 10 conversations in this tab. Each question uses only your notes and current message.</p>
        {!threads.length && <p>Ask a question to start your first conversation.</p>}
        {threads.map(t => <div key={t.id}>
          <button aria-current={t === current} onClick={() => { choose(t.id); setHistory(false); setError(""); }}>
            {t.title}<small>{t.messages.length / 2} {t.messages.length === 2 ? "question" : "questions"}</small>
          </button>
          <button className="icon-button" aria-label={"Delete conversation " + t.title} onClick={() => remove(t.id)}><Trash2 /></button>
        </div>)}
      </section>}
      <div className="stream" hidden={history} ref={stream} role="log" aria-label="Chat conversation">
        {!messages.length && !loading && (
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
        {messages.map(({ role, text, sources, status, trace }, i) => (
          <div key={current.id + ":" + i} className="message" data-user={role === "You"}>
            <b className="eyebrow">{role}{status === "partial" ? " · Partial answer" : status === "supported" ? " · Supported" : status === "insufficient" ? " · Insufficient evidence" : ""}</b>
            {text.split(/\n+/).map((line, index) => <p key={index}>{line}</p>)}
            {sources?.length > 0 && (
              <div className="citations" aria-label="Sources">
                {sources.map((source, index) => (
                  <Citation key={index} source={source} notes={notes} number={sources.length > 1 ? index + 1 : null} />
                ))}
              </div>
            )}
            {trace && <AnswerTrace trace={trace} sources={sources} notes={notes} onExplore={onExplore} />}
          </div>
        ))}
        {loading && <>
          <div className="message" data-user="true"><b className="eyebrow">You</b><p>{pending}</p></div>
          <p className="progress" role="status">{stages[stage] || "Sending question"}…</p>
        </>}
      </div>
      {error && <p role="alert">{error}</p>}
      <form className="ask" hidden={history} onSubmit={submit}>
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
      {!history && <small>Each answer uses saved notes and your current message.</small>}
    </aside>
  );
}
