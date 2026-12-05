import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { AutopilotProvider } from "./components/Autopilot";
import { SessionProvider } from "./lib/session";
import "./index.css";

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <SessionProvider>
      <AutopilotProvider>
        <App />
      </AutopilotProvider>
    </SessionProvider>
  </StrictMode>,
);
