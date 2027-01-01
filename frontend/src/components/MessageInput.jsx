
import { useRef, useState } from "react";
import { CalendarClock, Clock3, Paperclip, Send } from "lucide-react";

function minimumScheduleTime() {
  const minimum = new Date(Date.now() + 60_000);
  const localDate = new Date(
    minimum.getTime() - minimum.getTimezoneOffset() * 60_000
  );
  return localDate.toISOString().slice(0, 16);
}

function MessageInput({
  onSendMessage,
  onScheduleMessage,
  onSendAttachment,
  onTyping,
  replyTo,
  onCancelReply,
  isSending,
  expiresInSeconds,
  onExpiresInSecondsChange,
}) {
  const [text, setText] = useState("");
  const [scheduleMode, setScheduleMode] = useState(false);
  const [scheduledAt, setScheduledAt] = useState("");
  const [scheduleError, setScheduleError] = useState("");
  const attachmentInput = useRef(null);
  const minimumScheduleAt = minimumScheduleTime();

  async function handleSubmit(event) {
    event.preventDefault();

    const message = text.trim();

    if (!message || isSending) return;

    let sent;
    if (scheduleMode) {
      if (replyTo) {
        setScheduleError("Scheduled replies are not available yet.");
        return;
      }
      const scheduledDate = new Date(scheduledAt);
      if (!scheduledAt || scheduledDate <= new Date()) {
        setScheduleError("Choose a future date and time.");
        return;
      }
      sent = await onScheduleMessage(message, scheduledDate.toISOString());
    } else {
      sent = await onSendMessage(message);
    }

    if (sent) {
      setText("");
      setScheduledAt("");
      setScheduleMode(false);
      setScheduleError("");
      onTyping(false);
    }
  }

  function openScheduleMode() {
    const minimum = new Date(Date.now() + 60_000);
    const localDate = new Date(
      minimum.getTime() - minimum.getTimezoneOffset() * 60_000
    );
    setScheduledAt(localDate.toISOString().slice(0, 16));
    setScheduleError("");
    setScheduleMode(true);
  }

  async function handleAttachmentChange(event) {
    const file = event.target.files?.[0];
    if (!file || isSending) return;

    await onSendAttachment(file);
    if (attachmentInput.current) {
      attachmentInput.current.value = "";
    }
  }

  return (
    <>
      {replyTo && (
        <div className="reply-composer">
          <div>
            <strong>Replying to {replyTo.sender_username}</strong>
            <span>{replyTo.content || "Attachment"}</span>
          </div>
          <button
            type="button"
            onClick={onCancelReply}
            aria-label="Cancel reply"
          >
            ×
          </button>
        </div>
      )}
      <form className="message-input" onSubmit={handleSubmit}>
        <input
          ref={attachmentInput}
          className="attachment-input"
          type="file"
          onChange={handleAttachmentChange}
          aria-label="Attach a file or image"
        />
        {!scheduleMode && (
          <>
            <button
              type="button"
              className="attachment-button"
              onClick={() => attachmentInput.current?.click()}
              disabled={isSending}
              title="Attach a file or image (max 10 MB)"
              aria-label="Attach a file or image"
            >
              <Paperclip size={19} />
            </button>
            <label
              className="disappearing-control"
              title="Disappearing message timer"
            >
              <Clock3 size={15} />
              <select
                value={expiresInSeconds}
                onChange={(event) =>
                  onExpiresInSecondsChange(
                    event.target.value ? Number(event.target.value) : null
                  )
                }
                aria-label="Disappearing message timer"
              >
                <option value="">Never</option>
                <option value="30">30 seconds</option>
                <option value="300">5 minutes</option>
                <option value="3600">1 hour</option>
                <option value="86400">24 hours</option>
                <option value="604800">7 days</option>
              </select>
            </label>
          </>
        )}
        <input
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            onTyping(Boolean(event.target.value.trim()));
          }}
          onBlur={() => onTyping(false)}
          placeholder="Type a message..."
          aria-label="Message"
          maxLength={4000}
        />
        {scheduleMode && (
          <label className="schedule-time-control">
            Send at
            <input
              type="datetime-local"
              value={scheduledAt}
              min={minimumScheduleAt}
              onChange={(event) => setScheduledAt(event.target.value)}
              required
            />
          </label>
        )}
        {!scheduleMode ? (
          <button
            type="button"
            className="schedule-toggle"
            onClick={openScheduleMode}
            disabled={Boolean(replyTo) || isSending}
            title={replyTo ? "Scheduled replies are not available" : "Schedule message"}
            aria-label="Schedule message"
          >
            <CalendarClock size={17} />
          </button>
        ) : (
          <button
            type="button"
            className="schedule-toggle"
            onClick={() => {
              setScheduleMode(false);
              setScheduleError("");
            }}
            aria-label="Cancel scheduling"
            title="Cancel scheduling"
          >
            ×
          </button>
        )}

        <button
          type="submit"
          className="send-button"
          title={scheduleMode ? "Schedule message" : "Send message"}
          aria-label={scheduleMode ? "Schedule message" : "Send message"}
          disabled={isSending || !text.trim()}
        >
          {scheduleMode ? <CalendarClock size={18} /> : <Send />}
        </button>
      </form>
      {scheduleError && (
        <p className="schedule-error" role="alert">{scheduleError}</p>
      )}
    </>
  );
}

export default MessageInput;
