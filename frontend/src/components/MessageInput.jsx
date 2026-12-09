
import { useState } from "react";
import { Send } from "lucide-react";

function MessageInput({ onSendMessage, isSending }) {
  const [text, setText] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();

    const message = text.trim();

    if (!message || isSending) return;

    if (await onSendMessage(message)) {
      setText("");
    }
  }

  return (
    <form className="message-input" onSubmit={handleSubmit}>
      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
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
  );
}

export default MessageInput;
