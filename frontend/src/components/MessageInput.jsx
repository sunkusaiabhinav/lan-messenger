
import { useState } from "react";
import {
  Paperclip,
  Smile,
  Mic,
  Send,
} from "lucide-react";

function MessageInput({ onSendMessage }) {
  const [text, setText] = useState("");

  function handleSubmit(event) {
    event.preventDefault();

    const message = text.trim();

    if (!message) return;

    onSendMessage(message);
    setText("");
  }

  return (
    <form className="message-input" onSubmit={handleSubmit}>
      <button type="button" title="Attach file">
        <Paperclip />
      </button>

      <button type="button" title="Emoji">
        <Smile />
      </button>

      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Type a message..."
      />

      <button type="button" title="Record voice">
        <Mic />
      </button>

      <button
        type="submit"
        className="send-button"
        title="Send message"
      >
        <Send />
      </button>
    </form>
  );
}

export default MessageInput;
