import { useState } from "react";
import { AssistantFab } from "./AssistantFab.jsx";
import { AssistantPanel } from "./AssistantPanel.jsx";

export function AssistantWidget() {
  const [open, setOpen] = useState(false);

  return (
    <div className="assistant-widget">
      <AssistantPanel isOpen={open} onClose={() => setOpen(false)} />
      <AssistantFab isOpen={open} onClick={() => setOpen((value) => !value)} />
    </div>
  );
}