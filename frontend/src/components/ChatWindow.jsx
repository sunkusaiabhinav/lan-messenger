
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Phone, Video, MoreVertical } from "lucide-react";
import MessageBubble from "./MessageBubble";
import MessageInput from "./MessageInput";
import {
  connectToConversation,
  getMessages,
  sendMessage,
} from "../api/conversations";

function mergeMessages(currentMessages, incomingMessages) {
  const messagesById = new Map(
    currentMessages.map((message) => [message.id, message])
  );

  incomingMessages.forEach((message) => {
    messagesById.set(message.id, message);
  });

  return [...messagesById.values()].sort((first, second) => first.id - second.id);
}

function ChatWindow({
  selectedChat,
  token,
  currentUserId,
  onBackToConversations,
}) {
  if (!selectedChat) {
    return (
      <main className="chat-window empty-chat">
        <div>
          <h2>Your conversations</h2>
          <p>Choose a conversation or search for someone to start a chat.</p>
        </div>
      </main>
    );
  }

  return (
    <ConversationView
      key={selectedChat.id}
      selectedChat={selectedChat}
      token={token}
      currentUserId={currentUserId}
      onBackToConversations={onBackToConversations}
    />
  );
}

function ConversationView({
  selectedChat,
  token,
  currentUserId,
  onBackToConversations,
}) {
  const conversationId = selectedChat.id;
  const [messages, setMessages] = useState([]);
  const [messagesLoading, setMessagesLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [connectionStatus, setConnectionStatus] = useState("connecting");
  const messagesEnd = useRef(null);

  useEffect(() => {
    let active = true;

    getMessages(token, conversationId)
      .then(({ messages: history }) => {
        if (active) {
          setMessages((currentMessages) =>
            mergeMessages(currentMessages, history)
          );
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setMessagesLoading(false);
      });

    let socket;
    const socketTimer = window.setTimeout(() => {
      if (!active) return;

      socket = connectToConversation(
        token,
        conversationId,
        (event) => {
          if (!active) return;

          if (event.type === "ready") {
            setConnectionStatus("connected");
          } else if (event.type === "message" && event.message) {
            setMessages((currentMessages) =>
              mergeMessages(currentMessages, [event.message])
            );
          } else if (
            event.type === "disconnected" ||
            event.type === "connection_error"
          ) {
            setConnectionStatus("disconnected");
          } else if (event.type === "error") {
            setError(event.message);
          }
        }
      );
    }, 0);

    return () => {
      active = false;
      window.clearTimeout(socketTimer);
      socket?.close();
    };
  }, [conversationId, token]);

  useEffect(() => {
    messagesEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSendMessage(content) {
    setSending(true);
    setError("");
    try {
      const message = await sendMessage(token, conversationId, content);
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    } finally {
      setSending(false);
    }
  }

  return (
    <main className="chat-window">
      <header className="chat-header">
        <button
          type="button"
          className="mobile-back"
          aria-label="Back to conversations"
          onClick={onBackToConversations}
        >
          <ArrowLeft size={20} />
        </button>
        <div className="chat-user">
          <div className="avatar">{selectedChat.name[0]}</div>
          <div>
            <strong>{selectedChat.name}</strong>
            <p>Direct conversation</p>
          </div>
        </div>

        <div className="chat-actions">
          <span
            className={`live-status ${
              connectionStatus === "connected" ? "connected" : ""
            }`}
            role="status"
          >
            {connectionStatus === "connected"
              ? "Live"
              : connectionStatus === "connecting"
                ? "Connecting"
                : "Offline"}
          </span>
          <button type="button" title="Voice calls are coming soon" disabled>
            <Phone />
          </button>
          <button type="button" title="Video calls are coming soon" disabled>
            <Video />
          </button>
          <button type="button" title="More actions are coming soon" disabled>
            <MoreVertical />
          </button>
        </div>
      </header>

      <div className="messages-area">
        {error && (
          <div className="message-error" role="alert">
            {error}
          </div>
        )}
        {messagesLoading && (
          <p className="messages-status">Loading messages...</p>
        )}
        {!messagesLoading && messages.length === 0 && (
          <div className="conversation-placeholder">
            <h2>No messages yet</h2>
            <p>Send a message to start this conversation.</p>
          </div>
        )}
        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            text={message.content}
            time={new Date(message.created_at).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
            received={message.sender_id !== currentUserId}
          />
        ))}
        <div ref={messagesEnd} />
      </div>
      <MessageInput
        onSendMessage={handleSendMessage}
        isSending={sending}
      />
    </main>
  );
}

export default ChatWindow;
