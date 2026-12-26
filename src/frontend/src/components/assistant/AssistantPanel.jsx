import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../../api/client.js";
import { useActingAs } from "../../context/ActingAsContext.jsx";
import { getErrorMessage } from "../../utils/errors.js";
import { formatDateTime } from "../../utils/format.js";
import { FormattedMessage } from "./formatMessage.jsx";

const SUGGESTIONS = [
  "What is your SLA policy?",
  "Status of ticket #1",
  "Create a ticket for login issues",
];

function mapMessagesFromApi(apiMessages) {
  return apiMessages.map((msg) => ({
    role: msg.role,
    content: msg.content,
    sources: msg.sources ?? [],
  }));
}

export function AssistantPanel({ isOpen, onClose }) {
  const { actingAsUserId } = useActingAs();
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [loadingConversations, setLoadingConversations] = useState(false);
  const [loadingThread, setLoadingThread] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const listRef = useRef(null);
  const inputRef = useRef(null);

  const loadConversationList = useCallback(async () => {
    if (!actingAsUserId) {
      setConversations([]);
      return;
    }
    setLoadingConversations(true);
    try {
      const data = await apiClient.getAssistantConversations(actingAsUserId);
      setConversations(data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load conversations."));
    } finally {
      setLoadingConversations(false);
    }
  }, [actingAsUserId]);

  const startNewChat = useCallback(() => {
    setConversationId(null);
    setMessages([]);
    setError("");
  }, []);

  const openConversation = useCallback(
    async (id) => {
      if (!actingAsUserId || loadingThread) {
        return;
      }
      setLoadingThread(true);
      setError("");
      try {
        const detail = await apiClient.getAssistantConversation(actingAsUserId, id);
        setConversationId(detail.conversationId);
        setMessages(mapMessagesFromApi(detail.messages));
      } catch (err) {
        setError(getErrorMessage(err, "Failed to load conversation."));
      } finally {
        setLoadingThread(false);
      }
    },
    [actingAsUserId, loadingThread],
  );

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    startNewChat();
    loadConversationList();
  }, [actingAsUserId, isOpen, loadConversationList, startNewChat]);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, loading, isOpen]);

  useEffect(() => {
    if (isOpen && inputRef.current) {
      inputRef.current.focus();
    }
  }, [isOpen]);

  const sendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || loading || loadingThread) {
      return;
    }
    if (!actingAsUserId) {
      setError("Select an Acting-as user before using the assistant.");
      return;
    }

    setError("");
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setLoading(true);
    try {
      const data = await apiClient.postAssistantChat({
        message: trimmed,
        actingUserId: actingAsUserId,
        conversationId,
      });
      setConversationId(data.conversationId);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.reply, sources: data.sources },
      ]);
      await loadConversationList();
    } catch (err) {
      setError(getErrorMessage(err, "Assistant request failed."));
    } finally {
      setLoading(false);
    }
  };

  const send = () => sendMessage(input);

  if (!isOpen) {
    return null;
  }

  return (
    <div className="assistant-panel" role="dialog" aria-label="Support assistant">
      <header className="assistant-panel-header">
        <div className="assistant-panel-title">
          <span className="assistant-panel-icon" aria-hidden="true" />
          <div>
            <h2>Support assistant</h2>
            <p className="assistant-panel-subtitle">Policies, tickets &amp; requests</p>
          </div>
        </div>
        <button type="button" className="assistant-panel-close" onClick={onClose}>
          Close
        </button>
      </header>

      <div className="assistant-panel-main">
        <aside className="assistant-conversation-sidebar" aria-label="Past conversations">
          <button
            type="button"
            className="assistant-new-chat"
            onClick={startNewChat}
            disabled={!actingAsUserId || loadingThread}
          >
            New chat
          </button>
          {loadingConversations ? (
            <p className="assistant-sidebar-muted">Loading…</p>
          ) : null}
          <ul className="assistant-conversation-list">
            {conversations.map((conv) => (
              <li key={conv.conversationId}>
                <button
                  type="button"
                  className={
                    conversationId === conv.conversationId
                      ? "assistant-conversation-item is-active"
                      : "assistant-conversation-item"
                  }
                  onClick={() => openConversation(conv.conversationId)}
                  disabled={loadingThread}
                >
                  <span className="assistant-conversation-preview">{conv.preview}</span>
                  <span className="assistant-conversation-meta">
                    {formatDateTime(conv.updatedAt)}
                    {conv.pendingConfirmation ? " · Pending" : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <div className="assistant-chat-column">
          <div className="assistant-panel-body">
            {!actingAsUserId ? (
              <p className="assistant-gate">Select who you are acting as in the header to chat.</p>
            ) : null}
            {error ? <p className="assistant-error">{error}</p> : null}
            {loadingThread ? <p className="assistant-sidebar-muted">Loading conversation…</p> : null}

            <div className="assistant-messages" ref={listRef}>
              {messages.length === 0 && !loadingThread ? (
                <div className="assistant-empty">
                  <p className="assistant-placeholder">
                    Ask about policies, ticket status, or creating a request.
                  </p>
                  {actingAsUserId ? (
                    <div className="assistant-suggestions">
                      {SUGGESTIONS.map((suggestion) => (
                        <button
                          key={suggestion}
                          type="button"
                          className="assistant-suggestion-chip"
                          onClick={() => sendMessage(suggestion)}
                          disabled={loading}
                        >
                          {suggestion}
                        </button>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : (
                messages.map((msg, index) => (
                  <div
                    key={index}
                    className={`assistant-turn assistant-turn-${msg.role}`}
                  >
                    <div className="assistant-turn-meta">
                      <span className="assistant-avatar" aria-hidden="true">
                        {msg.role === "user" ? "You" : "AI"}
                      </span>
                      <span className="assistant-turn-label">
                        {msg.role === "user" ? "You" : "Assistant"}
                      </span>
                    </div>
                    <div className={`assistant-bubble assistant-bubble-${msg.role}`}>
                      {msg.role === "assistant" ? (
                        <FormattedMessage content={msg.content} />
                      ) : (
                        <p className="assistant-user-text">{msg.content}</p>
                      )}
                      {msg.sources?.length ? (
                        <div className="assistant-sources">
                          <span className="assistant-sources-label">Sources</span>
                          <ul>
                            {msg.sources.map((src) => (
                              <li key={`${src.sourceFile}-${src.heading}`}>
                                {src.sourceFile}
                                {src.heading ? ` · ${src.heading}` : ""}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </div>
                  </div>
                ))
              )}
              {loading ? (
                <div className="assistant-turn assistant-turn-assistant">
                  <div className="assistant-turn-meta">
                    <span className="assistant-avatar" aria-hidden="true">
                      AI
                    </span>
                    <span className="assistant-turn-label">Assistant</span>
                  </div>
                  <div className="assistant-bubble assistant-bubble-assistant assistant-thinking">
                    <span className="assistant-dot" />
                    <span className="assistant-dot" />
                    <span className="assistant-dot" />
                  </div>
                </div>
              ) : null}
            </div>
          </div>

          <footer className="assistant-composer">
            <div className="assistant-composer-inner">
              <textarea
                ref={inputRef}
                rows={1}
                value={input}
                placeholder="Message the assistant…"
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send();
                  }
                }}
                disabled={loading || loadingThread || !actingAsUserId}
              />
              <button
                type="button"
                className="assistant-send"
                onClick={send}
                disabled={loading || loadingThread || !input.trim() || !actingAsUserId}
                aria-label="Send message"
              >
                ↑
              </button>
            </div>
            <p className="assistant-composer-hint">Enter to send · Shift+Enter for new line</p>
          </footer>
        </div>
      </div>
    </div>
  );
}