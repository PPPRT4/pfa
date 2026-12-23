import React, { lazy, Suspense, useEffect, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import Demo from "./demo/Demo";
import { openGuest } from "./utils/api";

const Architecture = lazy(() => import("./demo/Architecture"));
const Benchmark = lazy(() => import("./demo/Benchmark"));
const Notes = lazy(() => import("./pages/Notes"));

function GuestWorkspace() {
  const [error, setError] = useState("");
  const [status, setStatus] = useState("opening");

  useEffect(() => {
    if (status !== "opening") return;
    let cancelled = false;
    openGuest().then(
      () => { if (!cancelled) setStatus("ready"); },
      err => {
        if (cancelled) return;
        setError(err.status === 429 ? err.message : "Couldn’t open Second Brain. Check your connection and try again.");
        setStatus("error");
      }
    );
    return () => { cancelled = true; };
  }, [status]);

  if (status === "error") {
    return (
      <main className="guest-status">
        <p role="alert">{error}</p>
        <button className="btn-primary" onClick={() => setStatus("opening")}>Try again</button>
        <Link className="link" to="/">Back to demo</Link>
      </main>
    );
  }
  const loading = <p className="guest-status" role="status">Opening Second Brain…</p>;
  if (status === "opening") return loading;
  return <Suspense fallback={loading}><Notes /></Suspense>;
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/" element={<Demo />} />
        <Route path="/architecture" element={<Suspense fallback={<p className="guest-status">Opening architecture…</p>}><Architecture /></Suspense>} />
        <Route path="/benchmark" element={
          <Suspense fallback={<p className="guest-status" role="status">Loading benchmark…</p>}>
            <Benchmark />
          </Suspense>
        } />
        <Route path="/evaluation" element={<Navigate to="/benchmark" replace />} />
        <Route path="/notes" element={<GuestWorkspace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
