import React, { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownToLine, ArrowRight, ChartNoAxesColumn, CirclePlay, Github, Play } from "lucide-react";
import { Brand, ThemeButton } from "../components/Brand";
import notebook from "../art/notebook.webp";
import "./Demo.css";

const film = process.env.PUBLIC_URL + "/second-brain";
const chapters = [
  { start: 0, title: "Write and save a note" },
  { start: 7.58, title: "Explore the note graph" },
  { start: 12.54, title: "Ask a question" },
  { start: 20.45, title: "Check the source" },
];

export default function Demo() {
  const video = useRef(null);
  const [started, setStarted] = useState(false);
  const [chapter, setChapter] = useState(-1);
  const [failed, setFailed] = useState(false);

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
    <div className="showcase">
      <header>
        <Brand />
        <a className="icon-button" href={film + ".mp4"} download aria-label="Download video" title="Download video"><ArrowDownToLine /></a>
        <ThemeButton />
        <a className="source-link" href="https://github.com/PPPRT4/pfa/tree/main-dev"
          target="_blank" rel="noopener noreferrer" aria-label="View Second Brain on GitHub (opens in a new tab)">
          <Github aria-hidden="true" /> GitHub
        </a>
      </header>
      <main>
        <section>
          <h1>Write it down.<br /><em>Find it later<span>.</span></em></h1>
          <p>Second Brain connects your notes and answers questions using what you’ve written.</p>
          <div className="launch">
            <Link className="btn-primary" to="/notes">Open Second Brain <ArrowRight /></Link>
            <Link className="btn-ghost bench-link" to="/benchmark"><ChartNoAxesColumn /> Benchmark</Link>
            <small>No sign-in needed</small>
          </div>
          <nav aria-label="Video chapters">
            {chapters.map(({ start, title }, i) => (
              <button key={title} onClick={() => playAt(start)} disabled={failed}
                aria-controls="walkthrough" aria-current={chapter === i ? "step" : undefined}>
                <CirclePlay />{title}
                <time dateTime={`PT${start}S`}>0:{String(Math.round(start)).padStart(2, "0")}</time>
              </button>
            ))}
          </nav>
        </section>
        <div className="screen">
          <video id="walkthrough" ref={video} src={film + ".mp4"} playsInline
            aria-label="Second Brain walkthrough with sample notes" aria-describedby="description"
            preload="metadata" controls={started} onTimeUpdate={syncChapter}
            onError={() => setFailed(true)} onEnded={() => { setStarted(false); setChapter(-1); }}>
            <track kind="descriptions" src={film + ".vtt"} srcLang="en" label="English" />
          </video>
          <p hidden id="description">Save a note about a photo show. Select the event in Note graph to see related notes. In Ask notes, ask when and where it opens. Expand the citation to verify May 16 at the Old Port.</p>
          {failed ? (
            <a className="cover" href={film + ".mp4"} download>Download the walkthrough</a>
          ) : !started && (
            <button className="cover" onClick={() => playAt(0)} aria-label="Play 24-second demo">
              <img src={notebook} alt="" />
              <span><Play fill="currentColor" />Play demo <small>0:24</small></span>
            </button>
          )}
        </div>
      </main>
    </div>
  );
}
