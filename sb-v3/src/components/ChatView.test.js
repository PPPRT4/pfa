import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { Simulate } from "react-dom/test-utils";
import ChatView from "./ChatView";
import { askNotes } from "../utils/api";

jest.mock("../utils/api", () => ({ askNotes: jest.fn() }));

test("keeps failed questions editable and preserves replies across view changes", async () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  const show = (active) => act(() => root.render(<ChatView active={active} notes={[{ topic: "Task" }]} />));
  show(true);
  const input = container.querySelector("textarea");
  const send = () => Simulate.keyDown(input, { key: "Enter" });
  act(() => Simulate.change(input, { target: { value: "Any tasks?" } }));
  askNotes.mockRejectedValueOnce(new Error("Indexing pending"));
  await act(async () => send());
  expect(container.querySelector('[role="alert"]').textContent).toBe("Indexing pending");
  expect(input.value).toBe("Any tasks?");
  askNotes.mockResolvedValueOnce({ answer: "Pick up the prints.", status: "supported", sources: [] });
  await act(async () => send());
  show(false);
  show(true);
  expect(container.textContent).toContain("Pick up the prints.");
  expect(container.querySelector('[role="alert"]')).toBeNull();
  act(() => root.unmount());
});

test("accepts a fact without saved notes and shows its message citation", async () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(<ChatView active notes={[]} />));
  const input = container.querySelector("textarea");
  expect(input.disabled).toBe(false);
  act(() => Simulate.change(input, { target: { value: "Mom likes tea. What gift?" } }));
  askNotes.mockResolvedValueOnce({ answer: "Tea", status: "supported",
    sources: [{ type: "message", evidence: "Mom likes tea." }] });
  await act(async () => Simulate.keyDown(input, { key: "Enter" }));
  expect(container.querySelector("summary").textContent).toBe("Your message");
  expect(container.querySelector("details p").textContent).toBe("Mom likes tea.");
  act(() => root.unmount());
});

test("expands the right revision and highlights partial supporting evidence", async () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  const show = revision => act(() => root.render(<ChatView active notes={[
    { id: 7, revision, content: "Monday. Mom likes gardening." }]} />));
  show(2);
  const input = container.querySelector("textarea");
  act(() => Simulate.change(input, { target: { value: "What should I buy Mom?" } }));
  askNotes.mockResolvedValueOnce({ answer: "No specific gift recorded.", status: "partial",
    sources: [{ type: "note", noteId: 7, revision: 2, title: "Family", evidence: "Mom likes gardening." }] });
  await act(async () => Simulate.keyDown(input, { key: "Enter" }));
  expect(container.textContent).toContain("Partial answer");
  act(() => container.querySelector("summary").click());
  expect(container.querySelector("details").open).toBe(true);
  expect(container.querySelector("mark").textContent).toBe("Mom likes gardening.");
  expect(container.querySelector("details p").textContent).toBe("Monday. Mom likes gardening.");
  show(3);
  expect(container.querySelector("details small").textContent).toContain("changed");
  act(() => root.unmount());
});

test("distinguishes two excerpts from the same note in answer order", async () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  const facts = ["Atlas uses FastAPI.", "Call Sara on Friday."];
  const note = { id: 42, title: "Planning", content: facts.join(" "), revision: 1 };
  act(() => root.render(<ChatView active notes={[note]} />));
  const input = container.querySelector("textarea");
  act(() => Simulate.change(input, { target: { value: "What framework and who should I call?" } }));
  askNotes.mockResolvedValueOnce({ answer: facts.join("\n\n"), status: "supported",
    sources: facts.map(evidence => ({ type: "note", title: "Planning", noteId: 42, revision: 1, evidence })) });
  await act(async () => Simulate.keyDown(input, { key: "Enter" }));
  expect(Array.from(container.querySelectorAll("summary"), el => el.textContent))
    .toEqual(["1. Planning", "2. Planning"]);
  expect(Array.from(container.querySelectorAll("mark"), el => el.textContent)).toEqual(facts);
  act(() => root.unmount());
});

test("offers questions about the starter notes", () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(<ChatView active notes={[{ content: "Mom’s birthday picnic is at Belvedere Park on May 16 at noon." }]} />));
  expect(container.textContent).toContain("When and where is Mom’s birthday picnic?");
  expect(container.textContent).toContain("Where am I meeting the person bringing the lemon cake?");
  expect(container.textContent).toContain("What gift did I plan for Mom, and where can I buy it?");
  act(() => root.unmount());
});

test("shows graph-only evidence and reopens a saved thread within the same guest tab", async () => {
  sessionStorage.setItem("sb_guest_id", "83");
  const container = document.createElement("div");
  const root = createRoot(container);
  const explore = jest.fn();
  const note = { id: 5, revision: 1, title: "Errand", content: "Meet at noon.",
    aiResult: { atoms: [{ id: "5:1:0", evidence: "Meet at noon.", relationships: [], entities: [] }] } };
  const render = () => act(() => root.render(<ChatView active notes={[note]} onExplore={explore} />));
  render();
  const input = container.querySelector("textarea");
  act(() => Simulate.change(input, { target: { value: "When?" } }));
  askNotes.mockResolvedValueOnce({ answer: note.content, status: "supported",
    sources: [{ type:"note", noteId:5, revision:1, title:"Errand", evidence:note.content }],
    trace: { documents: [{noteId:5, revision:1, vector:[], graph:["5:1:0"], rank:1}], steps:[], ms:55 } });
  await act(async () => Simulate.keyDown(input, { key: "Enter" }));
  expect(container.textContent).toContain("Graph retrieval");
  act(() => container.querySelector(".locate").click());
  expect(explore).toHaveBeenCalledWith("note-5", undefined);
  act(() => root.render(null));
  render();
  expect(container.textContent).toContain("Meet at noon.");
  act(() => root.render(null));
  sessionStorage.setItem("sb_guest_id", "84");
  render();
  expect(container.textContent).not.toContain("Meet at noon.");
  act(() => root.unmount());
  sessionStorage.clear();
});
