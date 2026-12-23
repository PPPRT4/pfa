import React, { act } from "react";
import { createRoot } from "react-dom/client";
import App from "../App";

test("the public demo plays locally, seeks by chapter and allows replay", () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(<App />));
  const video = container.querySelector("video");
  video.play = jest.fn().mockResolvedValue();
  expect(container.querySelector("form, a[href='/login']")).toBeNull();
  expect(container.querySelector('a[href="/notes"]').textContent).toContain("Open Second Brain");
  expect(container.querySelector('.launch a[href="/notes"] + a[href="#benchmark"]')).toBeTruthy();
  expect(container.textContent).not.toMatch(/notebook/i);
  expect(container.querySelector("a[download]").href).toBe(video.src);
  const source = container.querySelector("header .source-link");
  expect(source.href).toBe("https://github.com/PPPRT4/pfa/tree/main-dev");
  expect(source.target).toBe("_blank");
  expect(source.rel).toContain("noopener");
  expect(video.controls).toBe(false);
  act(() => container.querySelector(".cover").click());
  expect(video.controls).toBe(true);

  const buttons = container.querySelectorAll("#tour nav button");
  expect(buttons).toHaveLength(4);
  buttons.forEach((button, i) => {
    act(() => button.click());
    expect(video.currentTime).toBe([0, 6.5, 11.875, 16.792][i]);
    act(() => video.dispatchEvent(new Event("timeupdate")));
    expect(button.getAttribute("aria-current")).toBe("step");
  });
  expect(video.play).toHaveBeenCalledTimes(5);
  act(() => video.dispatchEvent(new Event("ended")));
  expect(container.querySelector(".cover")).toBeTruthy();
  expect(container.querySelector("[aria-current]")).toBeNull();
  act(() => root.unmount());
});

test("the landing page traces real starter connections and shows all three sections in order", () => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  act(() => root.render(<App />));
  const links = container.querySelectorAll("header nav a");
  expect(Array.from(links, a => [a.textContent, a.getAttribute("href")])).toEqual([
    ["Demo", "#tour"], ["Architecture", "#architecture"], ["Benchmark", "#benchmark"],
  ]);
  expect(container.querySelectorAll("main")).toHaveLength(1);
  expect(container.querySelectorAll("h1")).toHaveLength(1);
  expect(Array.from(container.querySelectorAll("main > section"), section => section.id))
    .toEqual(["tour", "architecture", "benchmark"]);
  expect(container.querySelector("#tour video")).toBeTruthy();
  act(() => container.querySelector("#architecture .flow-tabs button:last-child").click());
  expect(container.querySelector(".flow-info h3").textContent).toBe("Capture");
  act(() => container.querySelector("#benchmark nav button:last-child").click());
  expect(container.querySelector("#benchmark .score").textContent).toBe("6 / 6");
  expect(container.querySelector(".flow-info h3").textContent).toBe("Capture");
  const middle = () => container.querySelector(".thread div:nth-of-type(2)").textContent;
  expect(middle()).toBe("Lina");
  act(() => container.querySelector('[aria-label="Next connection"]').click());
  expect(middle()).toBe("Rosemary plant");
  expect(container.querySelector(".leaves").textContent).toContain("12 dinars");
  expect(container.querySelector('a[href="/notes?view=graph"]')).toBeTruthy();
  act(() => root.unmount());
});
