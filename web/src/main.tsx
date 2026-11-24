import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/tokens.css";
import "./styles/shell.css";
import "./styles/prep.css";
import "./styles/plan.css";
import "./styles/studio.css";
import "./styles/draft.css";
import "./styles/screens.css";
import "./styles/room.css";
import "./styles/console.css";

const root = document.getElementById("root");
if (root) createRoot(root).render(<StrictMode><App /></StrictMode>);
