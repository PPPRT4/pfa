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
