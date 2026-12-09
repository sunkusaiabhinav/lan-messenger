
import { useRef, useState } from "react";
import { Paperclip, Send } from "lucide-react";

function MessageInput({
  onSendMessage,
  onSendAttachment,
  onTyping,
  replyTo,
  onCancelReply,
  isSending,
}) {
  const [text, setText] = useState("");
  const attachmentInput = useRef(null);

  async function handleSubmit(event) {
    event.preventDefault();

    const message = text.trim();

    if (!message || isSending) return;

    if (await onSendMessage(message)) {
      setText("");
      onTyping(false);
    }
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

        <button
          type="submit"
          className="send-button"
          title="Send message"
          aria-label="Send message"
          disabled={isSending || !text.trim()}
        >
          <Send />
        </button>
      </form>
    </>
  );
}

export default MessageInput;
