import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { forceCollide, forceLink, forceSimulation, forceX, forceY } from "d3-force";
import { CalendarDays, ChevronDown, Maximize, Minus, Network, Plus, X } from "lucide-react";
import { TYPE_META } from "../utils/classifier";
import { getGraph } from "../utils/api";
import { buildGraph, knowledgeGraph, picnicPath, inPeriod, PERIODS } from "../utils/noteGraph";
import "./NoteGraph.css";

function layout({ nodes, links }) {
  if (!nodes.length) return null;
  // Settle once so the drawing stays still while reading and selecting notes.
  forceSimulation(nodes)
    .force("links", forceLink(links).distance(158).strength(0.6))
    .force("x", forceX(0).strength(0.05))
    .force("y", forceY(0).strength(0.12))
    .force("spacing", forceCollide(72).iterations(2))
    .stop().tick(100);
  const x = nodes.map(n => n.x);
  const y = nodes.map(n => n.y);
  const left = Math.min(...x) - 88;
  const top = Math.min(...y) - 65;
  const width = Math.max(...x) + 88 - left;
  const height = Math.max(...y) + 83 - top;
  nodes.forEach(n => {
    n.x -= left;
    n.y -= top;
  });
  return { nodes, links, width, height };
}

function MapCanvas({ graph, selected, onSelect }) {
  const frame = useRef(null);
  const drag = useRef(null);
  const [view, setView] = useState({ x: 0, y: 0, scale: 1 });
  const { nodes, links, width, height } = graph;

  const fit = useCallback(() => {
    const { clientWidth, clientHeight } = frame.current;
    // Spread the layout into available space without stretching the icons.
    const usableHeight = clientHeight - 46;
    const scale = Math.min(1, clientWidth / width, usableHeight / height);
    const sx = Math.min(1.6, clientWidth / (width * scale));
    const sy = Math.min(1.4, usableHeight / (height * scale));
    setView({ sx, sy, scale, x: (clientWidth - width * scale * sx) / 2,
      y: (usableHeight - height * scale * sy) / 2 + 10 });
  }, [width, height]);

  useLayoutEffect(() => {
    const observer = new ResizeObserver(fit);
    observer.observe(frame.current);
    fit();
    return () => observer.disconnect();
  }, [fit]);

  function zoom(factor) {
    const { clientWidth, clientHeight } = frame.current;
    const scale = Math.min(2.5, Math.max(0.1, view.scale * factor));
    const center = (length, pos) => length / 2 - (length / 2 - pos) * scale / view.scale;
    setView({ ...view, x: center(clientWidth, view.x), y: center(clientHeight, view.y), scale });
  }

  function startDrag(event) {
    if (event.button !== 0 || event.target.closest("button")) return;
    frame.current.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX - view.x, y: event.clientY - view.y };
  }

  function move(event) {
    if (!drag.current || !frame.current.hasPointerCapture(event.pointerId)) return;
    setView({ ...view, x: event.clientX - drag.current.x, y: event.clientY - drag.current.y });
  }

  const { sx = 1, sy = 1 } = view;
  const related = new Set(selected?.kind ? [selected.source, selected.target] : selected?.neighbors);
  return (
    <div className="graph-frame">
      <div className="graph-canvas" ref={frame} onPointerDown={startDrag} onPointerMove={move}
        onLostPointerCapture={() => { drag.current = null; }}>
        <div className="drawing" style={{ width: width * sx, height: height * sy,
          "--label-size": Math.min(18, Math.max(13, 13 / view.scale)) + "px",
          transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }}>
          <svg width={width * sx} height={height * sy} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
            <defs>
              <marker id="direction" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M0 0 L10 5 L0 10 Z" fill="var(--accent)" />
              </marker>
            </defs>
            {links.map(link => {
              const { source, target, kind } = link;
              const dx = target.x - source.x, dy = target.y - source.y;
              const offset = kind ? Math.min(.4, 28 / (Math.hypot(dx, dy) || 1)) : 0;
              return <line key={link.id || source.id + target.id} x1={source.x} y1={source.y}
                x2={target.x - dx * offset} y2={target.y - dy * offset}
                markerEnd={kind ? "url(#direction)" : undefined}
                className={selected === link || selected === source || selected === target ? "lit" : ""} />;
            })}
          </svg>
          {links.map(link => link.kind && (selected === link || selected === link.source || selected === link.target) && (
            <button className="edge-label" key={link.id} onClick={() => onSelect(link)}
              style={{ left: (link.source.x + link.target.x) * sx / 2, top: (link.source.y + link.target.y) * sy / 2 }}>
              {link.label}
            </button>
          ))}
          {nodes.map(node => {
            const { Icon } = TYPE_META[node.type] || TYPE_META.Idea;
            return (
              <button key={node.id} title={node.label}
                className={`vertex ${node.note ? node.type : "junction"}`}
                data-dim={Boolean(selected && selected !== node && !related.has(node))}
                aria-pressed={selected === node} onClick={() => onSelect(node)}
                style={{ left: node.x * sx, top: node.y * sy }}>
                <span>{node.note ? <Icon /> : node.neighbors.length}</span>
                <b>{node.label}</b>
              </button>
            );
          })}
        </div>
      </div>
      <div className="graph-controls">
        <button className="icon-button" aria-label="Zoom out" onClick={() => zoom(0.8)}><Minus /></button>
        <button className="icon-button" aria-label="Zoom in" onClick={() => zoom(1.25)}><Plus /></button>
        <button className="icon-button" aria-label="Fit graph" onClick={fit}><Maximize /></button>
      </div>
    </div>
  );
}

function Inspector({ node, onSelect, byCategory }) {
  const label = byCategory ? "Category" : "Shared keyword";
  if (!node) return <p className="graph-tip">Select a note or {label.toLowerCase()} to explore its connections. Drag to move around. Matching #tags also connect notes.</p>;
  return (
    <section className="inspector" aria-live="polite">
      <button className="icon-button" aria-label="Close details" onClick={() => onSelect(null)}><X /></button>
      <p className="eyebrow">{node.note ? node.type + " · " + new Date(node.note.createdAt).toLocaleDateString() : label}</p>
      <h2>{node.label}</h2>
      {node.note && node.label !== node.note.content && <p>{node.note.content}</p>}
      <div className="connections">
        {node.neighbors.map(neighbor => (
          <button key={neighbor.id} className="link" onClick={() => onSelect(neighbor)}>
            {neighbor.label}{!neighbor.note && " (" + neighbor.neighbors.length + ")"}
          </button>
        ))}
        {!node.neighbors.length && <small>No shared keywords in this selection.</small>}
      </div>
    </section>
  );
}

function KnowledgeInspector({ graph, item, onSelect }) {
  const path = picnicPath(graph);
  if (path && !item) return (
    <p className="graph-tip">Where am I meeting the person bringing the lemon cake?{" "}
      <button className="link" onClick={() => onSelect(path.person)}>Trace the connection</button>
    </p>
  );
  if (!item) return <p className="graph-tip">Select a note or entity to see how it connects. Choose a relationship to read its source.</p>;
  const edge = Boolean(item.kind);
  return (
    <section className="inspector" aria-live="polite">
      <button className="icon-button" aria-label="Close details" onClick={() => onSelect(null)}><X /></button>
      <p className="eyebrow">{edge ? "Relationship" : item.type}</p>
      {edge ? (
        <>
          <h2><button className="link" onClick={() => onSelect(item.source)}>{item.source.label}</button>
            {" "}{item.label}{" "}<button className="link" onClick={() => onSelect(item.target)}>{item.target.label}</button></h2>
          {item.sources.map(({ note, atom }) => (
            <div key={atom.id} className="graph-evidence">
              <p>{atom.text}</p>
              <details><summary>{note.title}</summary><p>{note.content}</p></details>
            </div>
          ))}
        </>
      ) : (
        <>
          <h2>{item.label}</h2>
          {item === path?.person && (
            <div className="graph-evidence">
              <p>{path.links[0].target.label} → {item.label} → {path.links[1].target.label}</p>
              {path.links.map(link => (
                <p key={link.id}>{link.sources[0].atom.text}{" "}
                  <button className="link" onClick={() => onSelect(link)}>{link.sources[0].note.title}</button>
                </p>
              ))}
            </div>
          )}
          {item.note && <p>{item.note.content}</p>}
          <div className="connections">
            {item.connections.map(link => (
              <button className="link" key={link.id} onClick={() => onSelect(link)}>
                {link.source.label} → {link.label} → {link.target.label}
              </button>
            ))}
            {!item.connections.length && <small>No entities found in this note.</small>}
          </div>
        </>
      )}
    </section>
  );
}

export default function NoteGraph({ notes, searching, clearSearch, onWrite }) {
  const [period, setPeriod] = useState("All time");
  const [mode, setMode] = useState("Knowledge");
  const [selection, setSelection] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const knowledge = mode === "Knowledge";
  const byCategory = mode === "Categories";
  const filtered = useMemo(() => inPeriod(notes, period), [notes, period]);
  const ready = notes.filter(n => n.processingStatus === "completed").map(n => n.id + ":" + n.revision).join(",");
  useEffect(() => {
    if (!knowledge || !ready) return;
    let cancelled = false;
    setError(false);
    setData(null);
    getGraph().then(result => { if (!cancelled) setData(result); })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; };
  }, [knowledge, ready, retry]);

  const graph = useMemo(() => {
    if (!filtered.length) return null;
    if (!knowledge) return layout(buildGraph(filtered, byCategory));
    return data ? layout(knowledgeGraph(filtered, data)) : null;
  }, [filtered, knowledge, byCategory, data]);
  const selected = graph?.nodes.find(n => n.id === selection) || graph?.links.find(l => l.id && l.id === selection);
  const shared = graph ? graph.nodes.filter(n => !n.note).length : 0;

  function select(node) {
    setSelection(node && selected !== node ? node.id : null);
  }

  return (
    <section className="graph-view">
      <header>
        <h1>Note graph<span>.</span></h1>
        <label className="picker calendar">
          <CalendarDays />{period}<ChevronDown />
          <select aria-label="Date range" value={period} onChange={(e) => {
            setPeriod(e.target.value);
            setSelection(null);
          }}>
            {PERIODS.map(value => <option key={value}>{value}</option>)}
          </select>
        </label>
      </header>
      <div className="graph-toolbar">
        <div className="graph-modes">
          {["Knowledge", "Shared keywords", "Categories"].map((text) => (
            <button key={text} aria-pressed={mode === text}
              onClick={() => { setMode(text); setSelection(null); }}>{text}</button>
          ))}
        </div>
        <p aria-live="polite">{filtered.length} {filtered.length === 1 ? "note" : "notes"} · {shared} {knowledge ? (shared === 1 ? "entity" : "entities") : byCategory
          ? shared === 1 ? "category" : "categories"
          : shared === 1 ? "shared keyword" : "shared keywords"}</p>
      </div>
      {knowledge && filtered.length > 0 && !filtered.some(n => n.processingStatus === "completed") ? (
        <p className="graph-tip" role="status">No indexed notes in this selection yet. Check indexing status in All notes.</p>
      ) : knowledge && ready && error ? (
        <p role="alert">Knowledge graph unavailable. <button className="link" onClick={() => setRetry(n => n + 1)}>Try again</button></p>
      ) : knowledge && ready && !data ? <p role="status">Drawing connections…</p> : graph ? (
        <>
          <MapCanvas graph={graph} selected={selected} onSelect={select} />
          {knowledge ? <KnowledgeInspector graph={graph} item={selected} onSelect={select} /> : !shared && !selected ? (
            <p className="graph-tip">Use the same #tag in two notes to connect them. <button className="link" onClick={() => setMode("Categories")}>
              Group by category
            </button></p>
          ) : <Inspector node={selected} onSelect={select} byCategory={byCategory} />}
        </>
      ) : (
        <div className="empty">
          <Network />
          <h2>{searching ? "No matching notes" : notes.length ? "No notes in this period" : "Start your graph"}</h2>
          {searching || notes.length
            ? <button className="link" onClick={() => { setPeriod("All time"); clearSearch(); }}>Show all notes</button>
            : <button className="link" onClick={onWrite}>Write your first note</button>}
        </div>
      )}
    </section>
  );
}
