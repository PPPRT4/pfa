import React, { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownToLine, ArrowRight, ArrowUp, ChartNoAxesColumn, CirclePlay, Github, Play } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import Architecture from "./Architecture";
import Benchmark from "./Benchmark";
import Connections from "./Connections";
import notebook from "../art/notebook.webp";
import "./Demo.css";

const film = process.env.PUBLIC_URL + "/second-brain";
const chapters = [
  { start: 0, title: "Ask a question" },
  { start: 6.5, title: "Check citations and retrieval" },
  { start: 11.875, title: "Trace sources in the graph" },
  { start: 16.792, title: "Write and save a note" },
];

export default function Demo() {
  const video = useRef(null);
  const [started, setStarted] = useState(false);
  const [chapter, setChapter] = useState(-1);
  const [failed, setFailed] = useState(false);

  // Sidebar links and old page URLs can arrive before the sections are mounted.
  useLayoutEffect(() => {
    const id = window.location.hash.slice(1);
    if (id) document.getElementById(id)?.scrollIntoView();
  }, []);

  function playAt(time) {
    setStarted(true);
    video.current.currentTime = time;
    video.current.play().catch(error => {
      if (error.name === "NotSupportedError") setFailed(true);
    });
  }

  function syncChapter() {
    const time = video.current.currentTime;
    setChapter(chapters.filter(c => time >= c.start).length - 1);
  }

  return (
    <div className="showcase" id="top">
      <header>
        <Brand />
        <nav aria-label="Explore Second Brain">
          <a href="#tour">Demo</a>
          <a href="#architecture">Architecture</a>
          <a href="#benchmark">Benchmark</a>
        </nav>
        <ThemeButton />
        <a className="source-link" href="https://github.com/PPPRT4/pfa/tree/main-dev"
          target="_blank" rel="noopener noreferrer" aria-label="View Second Brain on GitHub (opens in a new tab)">
          <Github aria-hidden="true" /> GitHub
        </a>
      </header>
      <main>
        <div className="intro">
          <section className="pitch">
            <div className="edition">Personal knowledge graph</div>
            <h1>Your notes,<br /><em>connected<span>.</span></em></h1>
            <p>Ask a question across your notes. Check the original passages and explore the links between people, places and projects.</p>
            <div className="launch">
              <Link className="btn-primary" to="/notes">Open Second Brain <ArrowRight /></Link>
              <a className="btn-ghost bench-link" href="#benchmark"><ChartNoAxesColumn /> Benchmark</a>
              <small>No sign-in needed</small>
            </div>
          </section>
          <Connections />
        </div>
        <section className="walkthrough" id="tour" aria-labelledby="tour-title">
          <section>
            <div className="edition">24-second walkthrough</div>
            <h2 id="tour-title">See it in action<span>.</span></h2>
            <nav aria-label="Video chapters">
              {chapters.map(({ start, title }, i) => (
                <button key={title} onClick={() => playAt(start)} disabled={failed}
                  aria-controls="walkthrough" aria-current={chapter === i ? "step" : undefined}>
                  <CirclePlay />{title}
                  <time dateTime={`PT${start}S`}>0:{String(Math.round(start)).padStart(2, "0")}</time>
                </button>
              ))}
            </nav>
            <small className="film-note">Recorded in the app with shorter waits.</small>
            <a className="btn-ghost film-link" href={film + ".mp4"} download aria-label="Download video" title="Download video"><ArrowDownToLine /> Download video</a>
          </section>
          <div className="screen">
            <video id="walkthrough" ref={video} src={film + ".mp4"} playsInline
              aria-label="Second Brain walkthrough with sample notes" aria-describedby="description"
              preload="metadata" controls={started} onTimeUpdate={syncChapter}
              onError={() => setFailed(true)} onEnded={() => { setStarted(false); setChapter(-1); }}>
              <track kind="descriptions" src={film + ".vtt"} srcLang="en" label="English" />
            </video>
            <p hidden id="description">Ask where to meet the person bringing the lemon cake. Check the citations, trace the two notes through Lina in the graph, then save a picnic reminder. Waits are shortened.</p>
            {failed ? (
              <a className="cover" href={film + ".mp4"} download>Download the walkthrough</a>
            ) : !started && (
              <button className="cover" onClick={() => playAt(0)} aria-label="Play 24-second demo">
                <img src={notebook} alt="" />
                <span><Play fill="currentColor" />Play demo <small>0:24</small></span>
              </button>
            )}
          </div>
        </section>
        <Architecture />
        <Benchmark />
      </main>
      <footer>
        <a href="#top"><ArrowUp />Back to top</a>
        <Link to="/notes">Open Second Brain <ArrowRight /></Link>
      </footer>
    </div>
  );
}
