import React, { act } from "react";
import { createRoot } from "react-dom/client";
import ImportText from "./ImportText";

test("resuming skips confirmed sections and reuses the unconfirmed request ID", async () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const key = "sb_import:123";
  sessionStorage.setItem("sb_guest_id", "123");
  sessionStorage.setItem(key, JSON.stringify({ name: "trip.md", saved: 0,
    parts: [{ content: "First", id: "a" }, { content: "Second", id: "b" }] }));
  const container = document.createElement("div");
  const root = createRoot(container);
  const save = jest.fn().mockResolvedValueOnce({}).mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce({});
  const show = count => act(() => root.render(<ImportText onAdd={save} count={count} />));
  const submit = () => act(async () => container.querySelector(".btn-primary").click());
  show(29);
  await submit();
  expect(save).not.toHaveBeenCalled();
  show(28);
  await submit();
  expect(JSON.parse(sessionStorage.getItem(key)).saved).toBe(1);
  act(() => root.render(null));
  show(29);
  container.querySelector("dialog").close = jest.fn();
  await submit();
  expect(save.mock.calls.map(c => c[1])).toEqual(["a", "b", "b"]);
  expect(save.mock.calls[2][2]).toEqual({ name: "trip.md", part: 2, total: 2 });
  expect(sessionStorage.getItem(key)).toBeNull();
  act(() => root.unmount());
  sessionStorage.clear();
});
