import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import Benchmark from "./Benchmark";
import results from "./benchmark.json";

test("every aggregate uses only the applicable measured cases", () => {
  for (const [key, length] of [["retrieval", 80], ["calibration", 20], ["graph", 6]]) {
    const { cases, scores } = results[key];
    expect(cases).toHaveLength(length);
    for (const [name, score] of Object.entries(scores)) {
      const values = cases.map(row => (row.scores || row)[name]).filter(value => value != null);
      expect(values).toHaveLength(score.n);
      expect(values.reduce((sum, value) => sum + value, 0) / values.length).toBeCloseTo(score.mean, 8);
    }
  }
  expect(results.retrieval.cases.every(row => !row.question && !row.answer)).toBe(true);
});

test("separates retrieval from graded answers and displays the recorded evidence", () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Benchmark />
    </MemoryRouter>
  ));
  const buttons = container.querySelectorAll("nav button");
  expect(container.querySelectorAll(".evidence-map i")).toHaveLength(80);
  expect(container.textContent).toContain("99.3%");
  expect(container.querySelector("blockquote")).toBeNull();
  act(() => buttons[1].click());
  expect(container.querySelectorAll("option")).toHaveLength(20);
  expect(container.textContent).toContain("Returned insufficient · Expected supported");
  act(() => container.querySelector('[aria-label="Previous question"]').click());
  expect(container.querySelector("select").value).toBe("19");
  act(() => buttons[2].click());
  expect(container.querySelectorAll("option")).toHaveLength(6);
  expect(container.textContent).toContain("6 / 6");
  expect(container.textContent).toContain(results.graph.cases[0].sources[1].evidence);
  const download = container.querySelector("a[download]").href.split(",")[1];
  expect(JSON.parse(decodeURIComponent(download))).toEqual(results);
  act(() => root.unmount());
});
