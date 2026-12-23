import React, { useState } from "react";
import { ArrowUpRight, CakeSlice, ChevronLeft, ChevronRight, Coffee, FileText, MapPin, Network, Sprout, Store, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import records from "./connections.json";

const examples = [
  ["Where am I meeting the person bringing the lemon cake?", "Cake duty", "Saturday errand", CakeSlice, UserRound, Store],
  ["Where can I buy the gift I picked for Mom?", "Gift idea", "Where to buy it", UserRound, Sprout, Store],
  ["Where should the person bringing mint tea save a spot?", "Drinks", "Picnic spot", Coffee, UserRound, MapPin],
];

// Each card uses two real starter notes with one entity in common.
export default function Connections() {
  const [index, setIndex] = useState(0);
  const [question, first, second, Left, Center, Right] = examples[index];
  const pair = [first, second].map(title => records.find(item => item.title === title));
  const names = pair.map(row => [row.source, row.target]);
  const shared = names[0].find(name => names[1].includes(name));
  const [a, b] = names.map(items => items.find(name => name !== shared));
  const move = delta => setIndex((index + examples.length + delta) % examples.length);
  return <section className="connection-print" aria-label="Examples from the starter notes">
    <div className="print-head">
      <Network /><span>Sample connections</span>
      <button aria-label="Previous connection" onClick={() => move(-1)}><ChevronLeft /></button>
      <span>{index + 1} / {examples.length}</span>
      <button aria-label="Next connection" onClick={() => move(1)}><ChevronRight /></button>
    </div>
    <div key={index} aria-live="polite">
      <h2>{question}</h2>
      <div className="thread">
        <svg viewBox="0 0 600 100" preserveAspectRatio="none" aria-hidden="true">
          <path d="M100 75 C180 75 212 25 300 25 S420 75 500 75" />
        </svg>
        <div><Left /><b>{a}</b></div><div><Center /><b>{shared}</b></div><div><Right /><b>{b}</b></div>
      </div>
      <div className="leaves">
        {pair.map(row => <article key={row.title}>
          <strong><FileText />{row.title}</strong>
          <p>{row.text}</p>
        </article>)}
      </div>
    </div>
    <Link to="/notes?view=graph" state={{ pathLabels: [a, b] }}>Explore the graph <ArrowUpRight /></Link>
  </section>;
}
