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
  askNotes.mockResolvedValueOnce("Pick up the prints.");
  await act(async () => send());
  show(false);
  show(true);
  expect(container.textContent).toContain("Pick up the prints.");
  expect(container.querySelector('[role="alert"]')).toBeNull();
  act(() => root.unmount());
});
