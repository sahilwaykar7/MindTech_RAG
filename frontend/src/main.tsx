/**
 * React application entry point.
 *
 * Mounts the root component in StrictMode (double-invokes effects in dev
 * to surface side-effect bugs). Global styles are loaded once here.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "katex/dist/katex.min.css";
import App from "./App";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
