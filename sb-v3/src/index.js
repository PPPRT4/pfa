import "@fontsource-variable/dm-sans";
import "@fontsource-variable/newsreader";
import React from "react";
import ReactDOM from "react-dom/client";
import "./index.css";
import App from "./App";

document.documentElement.dataset.theme = localStorage.getItem("sb_theme") || "light";
const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
