import { useState } from "react";
import { Clock3, Trash2 } from "lucide-react";

function ScheduledMessagesPanel({ messages, onCancel, onClose }) {
  const [pendingId, setPendingId] = useState(null);
  const [error, setError] = useState("");

  async function cancelMessage(messageId) {
    setPendingId(messageId);
    setError("");
    const cancelled = await onCancel(messageId);
    if (!cancelled) setError("Could not cancel this scheduled message.");
    setPendingId(null);
  }

  return (
    <div className="feature-backdrop" onMouseDown={onClose}>
      <section
        className="feature-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="scheduled-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="feature-dialog-header">
          <div>
            <h2 id="scheduled-title">Scheduled messages</h2>
            <p>Messages send automatically at the selected time.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close scheduled messages">
            ×
          </button>
        </header>
        {error && <p className="feature-error" role="alert">{error}</p>}
        <div className="feature-list">
          {messages.map((message) => (
            <article className="feature-list-item" key={message.id}>
              <div>
                <strong>{new Date(message.scheduled_for).toLocaleString()}</strong>
                <p>{message.content}</p>
              </div>
              <button
                type="button"
                onClick={() => cancelMessage(message.id)}
                disabled={pendingId === message.id}
                aria-label="Cancel scheduled message"
                title="Cancel scheduled message"
              >
                {pendingId === message.id ? <Clock3 size={16} /> : <Trash2 size={16} />}
              </button>
            </article>
          ))}
          {messages.length === 0 && (
            <p className="feature-empty">No scheduled messages in this chat.</p>
          )}
        </div>
      </section>
    </div>
  );
}

export default ScheduledMessagesPanel;
