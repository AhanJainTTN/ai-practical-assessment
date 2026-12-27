export function AssistantFab({ onClick, isOpen }) {
  return (
    <button
      type="button"
      className="assistant-fab"
      onClick={onClick}
      aria-label={isOpen ? "Close support assistant" : "Open support assistant"}
      aria-expanded={isOpen}
    >
      {isOpen ? "×" : "✦"}
    </button>
  );
}