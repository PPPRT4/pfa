import React, { useState } from "react";
import { Moon, Sun } from "lucide-react";

export function Brand() {
  return <div className="brand"><img src="/boat.svg" alt="" />Second Brain</div>;
}

export function ThemeButton() {
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const label = dark ? "Use light mode" : "Use dark mode";
  const toggle = () => {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("sb_theme", theme);
    setDark(!dark);
  };
  return (
    <button className="icon-button" onClick={toggle} aria-label={label} title={label}>
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}
