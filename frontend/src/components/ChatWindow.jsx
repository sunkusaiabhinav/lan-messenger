
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Phone,
  Search,
  Video,
  MoreVertical,
  X,
} from "lucide-react";
import MessageBubble from "./MessageBubble";
import MessageInput from "./MessageInput";
import GroupManagement from "./GroupManagement";
import {
  connectToConversation,
  deleteMessageForEveryone,
  editMessage,
  forwardMessage,
  getMessages,
  sendMessage,
  toggleMessageReaction,
  undoMessageDeletion,
  uploadMessageAttachment,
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
  conversations,
  token,
  currentUserId,
  onRefreshConversations,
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
      conversations={conversations}
      token={token}
      currentUserId={currentUserId}
      onRefreshConversations={onRefreshConversations}
      onBackToConversations={onBackToConversations}
    />
  );
}

function ConversationView({
  selectedChat,
  conversations,
  token,
  currentUserId,
  onRefreshConversations,
  onBackToConversations,
}) {
  const conversationId = selectedChat.id;
  const [messages, setMessages] = useState([]);
  const [messagesLoading, setMessagesLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [pendingMessageActionId, setPendingMessageActionId] = useState(null);
  const [replyTo, setReplyTo] = useState(null);
  const [groupManagerOpen, setGroupManagerOpen] = useState(false);
  const [typingUser, setTypingUser] = useState("");
  const [searchText, setSearchText] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [hasOlderMessages, setHasOlderMessages] = useState(true);
  const [error, setError] = useState("");
  const [connectionStatus, setConnectionStatus] = useState("connecting");
  const messagesArea = useRef(null);
  const messagesEnd = useRef(null);
  const socketRef = useRef(null);
  const typingTimer = useRef(null);
  const typingActive = useRef(false);
  const lastMessageId = useRef(null);

  useEffect(() => {
    let active = true;

    getMessages(token, conversationId)
      .then(({ messages: history }) => {
        if (active) {
          setMessages(history);
          setHasOlderMessages(history.length === 50);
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
          } else if (
            [
              "message",
              "message_deleted",
              "message_restored",
              "message_updated",
            ].includes(event.type) &&
            event.message
          ) {
            if (
              event.type === "message" &&
              event.message.sender_id !== currentUserId &&
              socketRef.current?.readyState === WebSocket.OPEN
            ) {
              socketRef.current.send(
                JSON.stringify({
                  type: "receipt",
                  message_id: event.message.id,
                  status: "read",
                })
              );
            }
            setMessages((currentMessages) =>
              mergeMessages(currentMessages, [event.message])
            );
          } else if (
            event.type === "message_receipt" &&
            Array.isArray(event.message_ids)
          ) {
            setMessages((currentMessages) =>
              currentMessages.map((message) => {
                if (!event.message_ids.includes(message.id)) return message;
                const receipts = (message.receipts || []).filter(
                  (receipt) => receipt.user_id !== event.user_id
                );
                receipts.push({
                  user_id: event.user_id,
                  username: event.username,
                  status: event.status,
                  read_at: event.read_at,
                });
                return { ...message, receipts };
              })
            );
          } else if (
            event.type === "typing" &&
            event.user_id !== currentUserId
          ) {
            setTypingUser(event.is_typing ? event.username : "");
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
      socketRef.current = socket;
    }, 0);

    return () => {
      active = false;
      window.clearTimeout(socketTimer);
      window.clearTimeout(typingTimer.current);
      typingActive.current = false;
      socketRef.current = null;
      socket?.close();
    };
  }, [conversationId, currentUserId, token]);

  useEffect(() => {
    const area = messagesArea.current;
    const latestMessage = messages[messages.length - 1];
    if (!area || !latestMessage) return;

    const previousMessageId = lastMessageId.current;
    const nearBottom =
      area.scrollHeight - area.scrollTop - area.clientHeight < 160;
    if (previousMessageId === null || (latestMessage.id > previousMessageId && nearBottom)) {
      messagesEnd.current?.scrollIntoView({ behavior: "smooth" });
    }
    lastMessageId.current = latestMessage.id;
  }, [messages]);

  function handleTyping(isTyping) {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) return;

    if (isTyping) {
      if (!typingActive.current) {
        socket.send(JSON.stringify({ type: "typing", is_typing: true }));
        typingActive.current = true;
      }
      window.clearTimeout(typingTimer.current);
      typingTimer.current = window.setTimeout(() => {
        socket.send(JSON.stringify({ type: "typing", is_typing: false }));
        typingActive.current = false;
      }, 1200);
    } else if (typingActive.current) {
      window.clearTimeout(typingTimer.current);
      socket.send(JSON.stringify({ type: "typing", is_typing: false }));
      typingActive.current = false;
    }
  }

  async function handleLoadOlderMessages(event) {
    const area = event.currentTarget;
    if (
      area.scrollTop > 24 ||
      historyLoading ||
      !hasOlderMessages ||
      searchActive ||
      messages.length === 0
    ) {
      return;
    }

    setHistoryLoading(true);
    const previousHeight = area.scrollHeight;
    try {
      const { messages: olderMessages } = await getMessages(
        token,
        conversationId,
        { beforeId: messages[0].id }
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, olderMessages)
      );
      setHasOlderMessages(olderMessages.length === 50);
      window.requestAnimationFrame(() => {
        area.scrollTop = area.scrollHeight - previousHeight;
      });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setHistoryLoading(false);
    }
  }

  async function handleSearchSubmit(event) {
    event.preventDefault();
    const search = searchText.trim();
    if (!search) return;

    setMessagesLoading(true);
    setError("");
    try {
      const { messages: results } = await getMessages(
        token,
        conversationId,
        { search }
      );
      setMessages(results);
      setSearchActive(true);
      setHasOlderMessages(false);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMessagesLoading(false);
    }
  }

  async function handleClearSearch() {
    setSearchText("");
    setSearchActive(false);
    setMessagesLoading(true);
    try {
      const { messages: history } = await getMessages(token, conversationId);
      setMessages(history);
      setHasOlderMessages(history.length === 50);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setMessagesLoading(false);
    }
  }

  async function handleSendMessage(content) {
    setSending(true);
    setError("");
    try {
      const message = await sendMessage(
        token,
        conversationId,
        content,
        replyTo?.id
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
      setReplyTo(null);
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    } finally {
      setSending(false);
    }
  }

  async function handleSendAttachment(file) {
    if (file.size > 10 * 1024 * 1024) {
      setError("Attachments must be 10 MB or smaller.");
      return false;
    }

    setSending(true);
    setError("");
    try {
      const message = await uploadMessageAttachment(
        token,
        conversationId,
        file
      );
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

  async function handleDeleteMessage(messageId) {
    setPendingMessageActionId(messageId);
    setError("");
    try {
      const message = await deleteMessageForEveryone(
        token,
        conversationId,
        messageId
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPendingMessageActionId(null);
    }
  }

  async function handleUndoMessageDeletion(messageId) {
    setPendingMessageActionId(messageId);
    setError("");
    try {
      const message = await undoMessageDeletion(
        token,
        conversationId,
        messageId
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPendingMessageActionId(null);
    }
  }

  async function handleEditMessage(messageId, content) {
    setPendingMessageActionId(messageId);
    setError("");
    try {
      const message = await editMessage(
        token,
        conversationId,
        messageId,
        content
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    } finally {
      setPendingMessageActionId(null);
    }
  }

  async function handleForwardMessage(messageId, targetConversationId) {
    setError("");
    try {
      const message = await forwardMessage(
        token,
        conversationId,
        messageId,
        targetConversationId
      );
      if (targetConversationId === conversationId) {
        setMessages((currentMessages) =>
          mergeMessages(currentMessages, [message])
        );
      }
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function handleReactToMessage(messageId, emoji) {
    try {
      const message = await toggleMessageReaction(
        token,
        conversationId,
        messageId,
        emoji
      );
      setMessages((currentMessages) =>
        mergeMessages(currentMessages, [message])
      );
    } catch (requestError) {
      setError(requestError.message);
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
            <p>
              {selectedChat.conversation_type === "group"
                ? `Group · ${selectedChat.member_count} members`
                : "Direct conversation"}
            </p>
          </div>
        </div>

        <div className="chat-actions">
          <form className="conversation-search" onSubmit={handleSearchSubmit}>
            <input
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder="Search messages"
              aria-label="Search messages in this conversation"
            />
            {searchActive ? (
              <button
                type="button"
                aria-label="Clear message search"
                onClick={handleClearSearch}
              >
                <X size={17} />
              </button>
            ) : (
              <button
                type="submit"
                aria-label="Search messages"
                disabled={!searchText.trim()}
              >
                <Search size={17} />
              </button>
            )}
          </form>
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
          <button
            className="group-manage-button"
            type="button"
            title={
              selectedChat.conversation_type === "group"
                ? "Manage group"
                : "More actions are coming soon"
            }
            aria-label="Manage group"
            disabled={selectedChat.conversation_type !== "group"}
            onClick={() => setGroupManagerOpen(true)}
          >
            <MoreVertical />
          </button>
        </div>
      </header>

      {groupManagerOpen && (
        <GroupManagement
          conversation={selectedChat}
          token={token}
          currentUserId={currentUserId}
          onClose={() => setGroupManagerOpen(false)}
          onConversationChanged={onRefreshConversations}
        />
      )}

      <div
        className="messages-area"
        ref={messagesArea}
        onScroll={handleLoadOlderMessages}
      >
        {error && (
          <div className="message-error" role="alert">
            {error}
          </div>
        )}
        {messagesLoading && (
          <p className="messages-status">Loading messages...</p>
        )}
        {historyLoading && (
          <p className="messages-status">Loading older messages...</p>
        )}
        {typingUser && (
          <p className="typing-indicator" role="status">
            {typingUser} is typing...
          </p>
        )}
        {!messagesLoading && messages.length === 0 && (
          <div className="conversation-placeholder">
            <h2>No messages yet</h2>
            <p>Send a message to start this conversation.</p>
          </div>
        )}
        {messages.map((message) => (
          <MessageBubble
            key={`${message.id}-${message.undo_until || "active"}`}
            message={message}
            time={new Date(message.created_at).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
            received={message.sender_id !== currentUserId}
            pendingAction={pendingMessageActionId === message.id}
            onDelete={handleDeleteMessage}
            onUndo={handleUndoMessageDeletion}
            onEdit={handleEditMessage}
            onReply={setReplyTo}
            onForward={handleForwardMessage}
            onReact={handleReactToMessage}
            conversations={conversations}
            token={token}
            onError={setError}
          />
        ))}
        <div ref={messagesEnd} />
      </div>
      <MessageInput
        onSendMessage={handleSendMessage}
        onSendAttachment={handleSendAttachment}
        onTyping={handleTyping}
        replyTo={replyTo}
        onCancelReply={() => setReplyTo(null)}
        isSending={sending}
      />
    </main>
  );
}

export default ChatWindow;
