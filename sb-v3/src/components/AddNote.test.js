import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { Simulate } from "react-dom/test-utils";
import AddNote from "./AddNote";

let root, container;
const text = () => container.querySelector("textarea");
const submit = () => Simulate.keyDown(text(), { key: "Enter", ctrlKey: true });

beforeEach(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  sessionStorage.clear();
  sessionStorage.setItem("sb_guest_id", "1");
  container = document.createElement("div");
  root = createRoot(container);
  Object.defineProperty(window, "crypto", {
    configurable: true, value: { randomUUID: () => "draft-id" },
  });
});

afterEach(() => {
  act(() => root.unmount());
  sessionStorage.clear();
});

test("a failed draft survives remount and retries with the same ID", async () => {
  const save = jest.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({});
  act(() => root.render(<AddNote onAdd={save} />));
  act(() => Simulate.change(text(), { target: { value: "keep this" } }));
  await act(async () => submit());
  expect(text().value).toBe("keep this");
  act(() => root.render(null));
  sessionStorage.setItem("sb_guest_id", "2");
  act(() => root.render(<AddNote onAdd={save} />));
  expect(text().value).toBe("");
  act(() => root.render(null));
  sessionStorage.setItem("sb_guest_id", "1");
  act(() => root.render(<AddNote onAdd={save} />));
  expect(text().value).toBe("keep this");
  await act(async () => submit());
  expect(save.mock.calls).toEqual([["keep this", "draft-id"], ["keep this", "draft-id"]]);
  expect(text().value).toBe("");
  expect(sessionStorage.getItem("sb_guest_draft:1")).toBeNull();
});

test("keyboard and button share one in-flight save", async () => {
  let resolve;
  const save = jest.fn(() => new Promise((done) => { resolve = done; }));
  act(() => root.render(<AddNote onAdd={save} />));
  act(() => Simulate.change(text(), { target: { value: "only once" } }));
  act(() => {
    submit();
    Simulate.click(container.querySelector("button.btn-primary"));
    submit();
  });
  expect(save).toHaveBeenCalledTimes(1);
  expect(text().disabled).toBe(true);
  await act(async () => resolve());
});

test("editing and cancelling keep the new note draft separate", async () => {
  const note = { id: 17, content: "original" };
  const cancel = jest.fn();
  act(() => root.render(<AddNote onAdd={jest.fn()} />));
  act(() => Simulate.change(text(), { target: { value: "new draft" } }));
  act(() => root.render(<AddNote key={17} note={note} onCancel={cancel} />));
  expect(text().value).toBe("original");
  act(() => Simulate.change(text(), { target: { value: "edit draft" } }));
  act(() => Simulate.click(container.querySelector("button.btn-ghost")));
  expect(cancel).toHaveBeenCalled();
  expect(sessionStorage.getItem("sb_guest_draft:1:17")).toBeNull();
  act(() => root.render(<AddNote onAdd={jest.fn()} />));
  expect(text().value).toBe("new draft");
});

test("a quota warning leaves the draft editable", async () => {
  const save = jest.fn().mockRejectedValue(Object.assign(new Error("Daily limit reached"), { status: 429 }));
  act(() => root.render(<AddNote onAdd={save} />));
  act(() => Simulate.change(text(), { target: { value: "keep for tomorrow" } }));
  await act(async () => submit());
  expect(container.querySelector('[role="alert"]').textContent).toBe("Daily limit reached");
  expect(text().value).toBe("keep for tomorrow");
  expect(text().disabled).toBe(false);
});
