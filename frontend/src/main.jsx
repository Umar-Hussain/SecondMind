import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
// Fonts are bundled (no internet needed): Inter, Space Grotesk and JetBrains Mono.
import "@fontsource-variable/inter";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/600.css";
import "@fontsource/space-grotesk/700.css";
import "@fontsource/jetbrains-mono/500.css";
import "./tokens.css";
import "./styles.css";
import "./lichess.css";
import "./landing.css";
import "./pages.css";

// Theme: dark by default (Lichess style); the light theme is a saved per-browser preference.
try {
  if (localStorage.getItem("secondmind.theme") === "light") document.documentElement.dataset.theme = "light";
} catch {
  /* storage unavailable: stay dark */
}

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
