import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { Simulate } from "react-dom/test-utils";
import Notes from "./Notes";

jest.mock("../utils/api", () => ({ getNotes: async () => [] }));
jest.mock("../components/NoteGraph", () => () => <div>Knowledge graph</div>);

beforeEach(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  global.crypto = { randomUUID: () => "new-draft" };
  jest.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  jest.restoreAllMocks();
  sessionStorage.clear();
});

async function openWorkspace(path) {
  const container = document.createElement("div");
  const root = createRoot(container);
  await act(async () => root.render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Notes />
    </MemoryRouter>
  ));
  container.querySelector("dialog").close = jest.fn();
  const get = selector => container.querySelector(selector);
  const navigate = async label => {
    const buttons = container.querySelectorAll(".workspace > .rail nav button");
    await act(async () => [...buttons].find(b => b.textContent.startsWith(label)).click());
  };
  return { get, navigate, close: () => act(() => root.unmount()) };
}

test("the workspace opens in Ask notes and keeps both drafts when switching pages", async () => {
  const { get, navigate, close } = await openWorkspace("/notes");
  expect(get("main #ask-notes").hidden).toBe(false);
  expect(get(".library").hidden).toBe(true);
  expect(get("nav [aria-current=page]").textContent).toBe("Ask notes");
  const question = get(".ask textarea");
  act(() => Simulate.change(question, { target: { value: "What was the plan?" } }));
  await navigate("Add note");
  expect(get("#ask-notes").hidden).toBe(true);
  expect(get(".library").hidden).toBe(false);
  const note = get(".editor textarea");
  act(() => Simulate.change(note, { target: { value: "Meet at noon" } }));
  await navigate("Ask notes");
  await navigate("Ask notes");
  expect(get("#ask-notes").hidden).toBe(false);
  expect(get(".ask textarea").value).toBe("What was the plan?");
  act(() => get('[title="Browse notes"]').click());
  expect(get(".library").hidden).toBe(false);
  expect(get(".editor textarea").value).toBe("Meet at noon");
  close();
});

test("a graph deep link still opens the graph directly", async () => {
  const { get, navigate, close } = await openWorkspace("/notes?view=graph");
  expect(get("#ask-notes").hidden).toBe(true);
  expect(get("nav [aria-current=page]").textContent).toBe("Note graph");
  await navigate("Ask notes");
  expect(get("#ask-notes").hidden).toBe(false);
  close();
});
