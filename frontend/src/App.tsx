import { useEffect } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { Toaster } from "./components/ui";
import { startEvents } from "./lib/events";
import { Activity } from "./pages/Activity";
import { Create } from "./pages/Create";
import { Workflows } from "./pages/Workflows";
import { Library } from "./pages/Library";

import { RunView } from "./pages/RunView";

export function App() {
  useEffect(() => startEvents(), []);
  return (
    <BrowserRouter>
      <Shell>
        <Routes>
          <Route path="/" element={<Create />} />
          <Route path="/runs/:id" element={<RunView />} />
          <Route path="/workflows" element={<Workflows />} />
          <Route path="/activity" element={<Activity />} />
          <Route path="/library" element={<Library />} />
          <Route path="*" element={<Create />} />
        </Routes>
      </Shell>
      <Toaster />
    </BrowserRouter>
  );
}
