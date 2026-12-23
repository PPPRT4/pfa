import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import Demo from "./Demo";
import examples from "./examples.json";

test("the public walkthrough switches recorded answers and citations without login", () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(<MemoryRouter future={{v7_startTransition:true, v7_relativeSplatPath:true}}><Demo /></MemoryRouter>));
  expect(container.querySelector('a[href="/login"]')).toBeTruthy();
  const choices = container.querySelectorAll(".tour-options button");
  expect(choices).toHaveLength(5);
  choices.forEach((button, i) => {
    act(() => button.click());
    const panel = container.querySelector("#tour-answer");
    expect(panel.textContent).toContain(examples[i].answer);
    expect(panel.querySelectorAll("details")).toHaveLength(examples[i].notes.length);
  });
  expect(container.querySelector("#results").textContent).toContain("20 calibration questions");
  act(() => root.unmount());
});
