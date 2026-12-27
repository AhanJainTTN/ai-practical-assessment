/** Lightweight markdown for assistant replies (bold, lists, paragraphs). */

function formatInline(text) {
  const parts = [];
  const pattern = /\*\*(.+?)\*\*|\*(.+?)\*/g;
  let last = 0;
  let match;
  let key = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) {
      parts.push(text.slice(last, match.index));
    }
    if (match[1]) {
      parts.push(<strong key={key++}>{match[1]}</strong>);
    } else if (match[2]) {
      parts.push(<em key={key++}>{match[2]}</em>);
    }
    last = match.index + match[0].length;
  }
  if (last < text.length) {
    parts.push(text.slice(last));
  }
  return parts.length ? parts : [text];
}

function isBulletLine(line) {
  const trimmed = line.trim();
  return /^[-*•]\s+/.test(trimmed) || /^\d+\.\s+/.test(trimmed);
}

function bulletContent(line) {
  const trimmed = line.trim();
  if (/^\d+\.\s+/.test(trimmed)) {
    return trimmed.replace(/^\d+\.\s+/, "");
  }
  return trimmed.replace(/^[-*•]\s+/, "");
}

export function FormattedMessage({ content }) {
  if (!content) {
    return null;
  }

  const lines = content.split("\n");
  const blocks = [];
  let listItems = [];
  let listOrdered = false;
  let key = 0;

  const flushList = () => {
    if (listItems.length === 0) {
      return;
    }
    const ListTag = listOrdered ? "ol" : "ul";
    blocks.push(
      <ListTag key={key++} className="assistant-md-list">
        {listItems.map((item, index) => (
          <li key={`${listOrdered}-${index}`}>{formatInline(item)}</li>
        ))}
      </ListTag>,
    );
    listItems = [];
    listOrdered = false;
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      flushList();
      continue;
    }
    if (isBulletLine(line)) {
      const ordered = /^\s*\d+\.\s+/.test(line);
      if (listItems.length > 0 && ordered !== listOrdered) {
        flushList();
      }
      listOrdered = ordered;
      listItems.push(bulletContent(line));
      continue;
    }
    flushList();
    if (/^#{1,3}\s+/.test(trimmed)) {
      const heading = trimmed.replace(/^#{1,3}\s+/, "");
      blocks.push(
        <p key={key++} className="assistant-md-heading">
          {formatInline(heading)}
        </p>,
      );
    } else {
      blocks.push(
        <p key={key++} className="assistant-md-paragraph">
          {formatInline(line)}
        </p>,
      );
    }
  }
  flushList();

  return <div className="assistant-md">{blocks}</div>;
}