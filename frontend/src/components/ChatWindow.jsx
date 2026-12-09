
import { useState } from "react";
import MessageBubble from "./MessageBubble";
import MessageInput from "./MessageInput";
import { Phone, Video, MoreVertical } from "lucide-react";

function ChatWindow({ selectedChat }) {
  const [messages, setMessages] = useState([
    {
      id: 1,
      text: "Hey! Welcome to our messenger.",
      time: "10:30 AM",
      received: true,
    },
    {
      id: 2,
      text: "Thank you! We are building something great.",
      time: "10:31 AM",
      received: false,
    },
    {
      id: 3,
      text: "Let's test our file sharing functionality next!",
      time: "10:32 AM",
      received: true,
    },
  ]);

  function handleSendMessage(text) {
    const newMessage = {
      id: Date.now(),
      text: text,
      time: new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      }),
      received: false,
    };

    setMessages((previousMessages) => [
      ...previousMessages,
      newMessage,
    ]);
  }

  return (
    <main className="chat-window">
      <header className="chat-header">
        <div className="chat-user">
          <div className="avatar">{selectedChat.name[0]}</div>
          <div>
            <strong>{selectedChat.name}</strong>
            <p>{selectedChat.online ? "Online" : "Offline"}</p>
          </div>
        </div>

        <div className="chat-actions">
          <Phone />
          <Video />
          <MoreVertical />
        </div>
      </header>

      <div className="messages-area">
        <div className="date-label">Today</div>

        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            text={message.text}
            time={message.time}
            received={message.received}
          />
        ))}
      </div>

      <MessageInput onSendMessage={handleSendMessage} />
    </main>
  );
}

export default ChatWindow;
