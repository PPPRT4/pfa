import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, BookOpen, CalendarDays, Gift, History, MessageSquare, MessagesSquare, Network, Plus, Trash2 } from "lucide-react";
import { ThemeButton } from "./Brand";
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

export default function ChatView({ active, notes, status = "ready", indexed, entityCount, onWrite, onSelect, onExplore, children }) {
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

  const starting = !messages.length && !loading;
  const prompts = notes.some(n => n.content?.includes("Mom’s birthday picnic"))
    ? [[Network, "Where am I meeting the person bringing the lemon cake?"],
      [Gift, "What gift did I plan for Mom, and where can I buy it?"],
      [CalendarDays, "When and where is Mom’s birthday picnic?"]]
    : [[CalendarDays, "What plans have I made?"],
      [BookOpen, notes.some(n => n.topic === "Task") ? "Which tasks are on my list?" : "What ideas have I saved?"]];

  return (
    <section id="ask-notes" aria-label="Ask notes" hidden={!active} className="chat">
      <div className="topline">
        {children}
        <h1><MessagesSquare />Ask notes</h1>
        <div className="utilities">
          <button className="btn-ghost" title="History" aria-label="Conversation history" aria-expanded={history}
            disabled={loading} onClick={() => setHistory(!history)}><History /><span>History</span></button>
          <button className="btn-ghost" title="New chat" aria-label="New chat" disabled={loading}
            onClick={() => { choose(undefined); setHistory(false); setError(""); }}>
            <Plus /><span>New chat</span>
          </button>
          {active && <ThemeButton />}
        </div>
      </div>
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
      <div className={starting ? "conversation starting" : "conversation"} hidden={history}>
        {starting && <div className="chat-intro">
          <img src="/boat.svg" alt="" />
          <h2>What do you want to recall<span>?</span></h2>
          <p>Ask about your notes and follow the answer back to its sources.</p>
        </div>}
        <div className="stream" hidden={starting} ref={stream} role="log" aria-label="Chat conversation">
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
        <form className="ask" onSubmit={submit}>
          <textarea placeholder="Ask a question about your notes…" aria-label="Your question" rows={2} maxLength={1000}
            value={question} ref={input} disabled={loading}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
            }} />
          <div className="ask-tools">
            {status === "loading" && <span role="status">Loading notes…</span>}
            {status === "ready" && onSelect && <>
              <button type="button" title="Browse notes" onClick={() => onSelect("all")}>
                <BookOpen />{indexed} indexed {indexed === 1 ? "note" : "notes"}
              </button>
              <button type="button" title="Explore graph" onClick={() => onSelect("graph")}>
                <Network />{entityCount} {entityCount === 1 ? "entity" : "entities"}
              </button>
            </>}
            <button className="btn-primary" disabled={loading || !question.trim()} aria-label="Send question">
              <ArrowUp />
            </button>
          </div>
        </form>
        {starting && status === "ready" && <div className="chat-start">
          {notes.length ? <>
            <h3 className="eyebrow">Try a question</h3>
            {prompts.map(([Icon, prompt]) => (
              <button key={prompt} onClick={() => { setQuestion(prompt); input.current.focus(); }}>
                <Icon />{prompt}<ArrowUpRight />
              </button>
            ))}
          </> : <button onClick={onWrite}>Write your first note <ArrowUpRight /></button>}
        </div>}
        {!starting && <small>Each answer uses saved notes and your current message.</small>}
      </div>
    </section>
  );
}
