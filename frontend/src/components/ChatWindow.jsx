
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  CalendarDays,
  Clock3,
  Palette,
  Pin,
  PinOff,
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
  getPinnedMessages,
  getScheduledMessages,
  pinMessage,
  sendMessage,
  scheduleMessage,
  cancelScheduledMessage,
  toggleMessageReaction,
  unpinMessage,
  undoMessageDeletion,
  uploadMessageAttachment,
  getTimelineEvents,
  createTimelineEvent,
  deleteTimelineEvent,
} from "../api/conversations";
import AppearancePanel from "./AppearancePanel";
import {
  DEFAULT_APPEARANCE,
  getAppearanceStorageKey,
} from "./appearanceSettings";
import ScheduledMessagesPanel from "./ScheduledMessagesPanel";
import TimelinePanel from "./TimelinePanel";

function mergeMessages(currentMessages, incomingMessages) {
  const messagesById = new Map(
    currentMessages.map((message) => [message.id, message])
  );

  incomingMessages.forEach((message) => {
    messagesById.set(message.id, message);
  });

  return [...messagesById.values()].sort((first, second) => first.id - second.id);
}

function mergePinnedMessage(currentPins, incomingPin) {
  const pinsById = new Map(currentPins.map((pin) => [pin.id, pin]));
  pinsById.set(incomingPin.id, incomingPin);
  return [...pinsById.values()].sort(
    (first, second) =>
      new Date(second.pinned_at) - new Date(first.pinned_at) ||
      second.id - first.id
  );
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
  const [pinnedMessages, setPinnedMessages] = useState([]);
  const [canPinMessages, setCanPinMessages] = useState(false);
  const [messagesLoading, setMessagesLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [pendingMessageActionId, setPendingMessageActionId] = useState(null);
  const [replyTo, setReplyTo] = useState(null);
  const [groupManagerOpen, setGroupManagerOpen] = useState(false);
  const [pinnedMessagesOpen, setPinnedMessagesOpen] = useState(false);
  const [pendingJumpMessageId, setPendingJumpMessageId] = useState(null);
  const [highlightedMessageId, setHighlightedMessageId] = useState(null);
  const [typingUser, setTypingUser] = useState("");
  const [searchText, setSearchText] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const [scheduledMessages, setScheduledMessages] = useState([]);
  const [appearanceOpen, setAppearanceOpen] = useState(false);
  const [scheduledOpen, setScheduledOpen] = useState(false);
  const [timelineOpen, setTimelineOpen] = useState(false);
  const [appearance, setAppearance] = useState(() => {
    try {
      const saved = window.localStorage.getItem(
        getAppearanceStorageKey(currentUserId, conversationId)
      );
      return saved
        ? { ...DEFAULT_APPEARANCE, ...JSON.parse(saved) }
        : DEFAULT_APPEARANCE;
    } catch {
      return DEFAULT_APPEARANCE;
    }
  });
  const [historyLoading, setHistoryLoading] = useState(false);
  const [hasOlderMessages, setHasOlderMessages] = useState(true);
  const [error, setError] = useState("");
  const [connectionStatus, setConnectionStatus] = useState("connecting");
  const [expiresInSeconds, setExpiresInSeconds] = useState(null);
  const messagesArea = useRef(null);
  const messagesEnd = useRef(null);
  const socketRef = useRef(null);
  const typingTimer = useRef(null);
  const typingActive = useRef(false);
  const lastMessageId = useRef(null);
  const jumpHighlightTimer = useRef(null);

  useEffect(() => {
    let active = true;

    getPinnedMessages(token, conversationId)
      .then(({ pinned_messages: pins, can_pin: canPin }) => {
        if (!active) return;
        setPinnedMessages(pins);
        setCanPinMessages(canPin);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      });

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

    getScheduledMessages(token, conversationId)
      .then(({ scheduled_messages: scheduled }) => {
        if (active) setScheduledMessages(scheduled);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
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
            if (event.scheduled_message_id) {
              setScheduledMessages((current) =>
                current.filter(
                  (message) => message.id !== event.scheduled_message_id
                )
              );
            }
            if (event.type === "message_deleted") {
              setPinnedMessages((currentPins) =>
                currentPins.filter((pin) => pin.id !== event.message.id)
              );
            } else if (event.type === "message_updated") {
              setPinnedMessages((currentPins) =>
                currentPins.map((pin) =>
                  pin.id === event.message.id
                    ? { ...pin, content: event.message.content }
                    : pin
                )
              );
            }
          } else if (event.type === "message_expired") {
            setMessages((currentMessages) =>
              currentMessages.filter(
                (message) => message.id !== event.message_id
              )
            );
            setPinnedMessages((currentPins) =>
              currentPins.filter((pin) => pin.id !== event.message_id)
            );
          } else if (event.type === "message_pinned" && event.pin) {
            setPinnedMessages((currentPins) =>
              mergePinnedMessage(currentPins, event.pin)
            );
          } else if (event.type === "message_unpinned") {
            setPinnedMessages((currentPins) =>
              currentPins.filter((pin) => pin.id !== event.message_id)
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
      window.clearTimeout(jumpHighlightTimer.current);
      typingActive.current = false;
      socketRef.current = null;
      socket?.close();
    };
  }, [conversationId, currentUserId, token]);

  useEffect(() => {
    window.localStorage.setItem(
      getAppearanceStorageKey(currentUserId, conversationId),
      JSON.stringify(appearance)
    );
  }, [appearance, conversationId, currentUserId]);

  useEffect(() => {
    if (pendingJumpMessageId === null) return undefined;
    if (!messages.some((message) => message.id === pendingJumpMessageId)) {
      return undefined;
    }

    const frameId = window.requestAnimationFrame(() => {
      const target = document.getElementById(
        `message-${pendingJumpMessageId}`
      );
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "center" });
        setHighlightedMessageId(pendingJumpMessageId);
        window.clearTimeout(jumpHighlightTimer.current);
        jumpHighlightTimer.current = window.setTimeout(
          () => setHighlightedMessageId(null),
          2200
        );
      }
      setPendingJumpMessageId(null);
    });
    return () => window.cancelAnimationFrame(frameId);
  }, [messages, pendingJumpMessageId]);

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
    if (!search && !startDate && !endDate) return;
    if (startDate && endDate && startDate > endDate) {
      setError("The start date must be on or before the end date.");
      return;
    }

    setMessagesLoading(true);
    setError("");
    try {
      const startAt = startDate
        ? new Date(`${startDate}T00:00:00`).toISOString()
        : undefined;
      const endAt = endDate
        ? new Date(`${endDate}T23:59:59.999`).toISOString()
        : undefined;
      const { messages: results } = await getMessages(
        token,
        conversationId,
        { search: search || undefined, startAt, endAt }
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
    setStartDate("");
    setEndDate("");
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

  async function handleScheduleMessage(content, scheduledFor) {
    setSending(true);
    setError("");
    try {
      const scheduled = await scheduleMessage(
        token,
        conversationId,
        content,
        scheduledFor
      );
      setScheduledMessages((current) =>
        [...current, scheduled].sort(
          (first, second) =>
            new Date(first.scheduled_for) - new Date(second.scheduled_for)
        )
      );
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    } finally {
      setSending(false);
    }
  }

  async function handleCancelScheduledMessage(scheduledMessageId) {
    try {
      await cancelScheduledMessage(
        token,
        conversationId,
        scheduledMessageId
      );
      setScheduledMessages((current) =>
        current.filter((message) => message.id !== scheduledMessageId)
      );
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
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
        replyTo?.id,
        expiresInSeconds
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
        file,
        expiresInSeconds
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
      setPinnedMessages((currentPins) =>
        currentPins.filter((pin) => pin.id !== messageId)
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
      setPinnedMessages((currentPins) =>
        currentPins.map((pin) =>
          pin.id === messageId ? { ...pin, content: message.content } : pin
        )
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

  async function handlePinMessage(messageId) {
    setPendingMessageActionId(messageId);
    setError("");
    try {
      const pin = await pinMessage(token, conversationId, messageId);
      setPinnedMessages((currentPins) =>
        mergePinnedMessage(currentPins, pin)
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPendingMessageActionId(null);
    }
  }

  async function handleUnpinMessage(messageId) {
    setPendingMessageActionId(messageId);
    setError("");
    try {
      await unpinMessage(token, conversationId, messageId);
      setPinnedMessages((currentPins) =>
        currentPins.filter((pin) => pin.id !== messageId)
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPendingMessageActionId(null);
    }
  }

  async function handleJumpToPinnedMessage(messageId) {
    setPinnedMessagesOpen(false);
    setPendingJumpMessageId(messageId);
    if (messages.some((message) => message.id === messageId)) return;

    setSearchActive(false);
    setSearchText("");
    setMessagesLoading(true);
    setError("");
    try {
      const { messages: page } = await getMessages(
        token,
        conversationId,
        { beforeId: messageId + 1 }
      );
      if (!page.some((message) => message.id === messageId)) {
        throw new Error("Pinned message could not be found in conversation history.");
      }
      setMessages(page);
      setHasOlderMessages(page.length === 50);
    } catch (requestError) {
      setPendingJumpMessageId(null);
      setError(requestError.message);
    } finally {
      setMessagesLoading(false);
    }
  }

  return (
    <main
      className="chat-window"
      data-theme={appearance.theme}
      style={{
        "--chat-background": appearance.background,
        "--chat-font-family": appearance.fontFamily,
        "--chat-message-font-size": `${appearance.fontSize}px`,
      }}
    >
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
          <button
            type="button"
            className="chat-tool-button"
            title="Conversation timeline and reminders"
            aria-label="Conversation timeline and reminders"
            onClick={() => setTimelineOpen(true)}
          >
            <CalendarDays size={17} />
          </button>
          <button
            type="button"
            className="chat-tool-button"
            title={`Scheduled messages (${scheduledMessages.length})`}
            aria-label={`Scheduled messages, ${scheduledMessages.length}`}
            onClick={() => setScheduledOpen(true)}
          >
            <Clock3 size={17} />
          </button>
          <button
            type="button"
            className="chat-tool-button"
            title="Customize chat"
            aria-label="Customize chat appearance"
            onClick={() => setAppearanceOpen(true)}
          >
            <Palette size={17} />
          </button>
          <button
            type="button"
            className="pinned-messages-toggle"
            onClick={() => setPinnedMessagesOpen(true)}
            aria-label={`View pinned messages, ${pinnedMessages.length} pinned`}
            title="View pinned messages"
          >
            <Pin size={16} />
            <span>Pinned {pinnedMessages.length}</span>
          </button>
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
                disabled={!searchText.trim() && !startDate && !endDate}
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
      <form
        className="message-date-filters"
        onSubmit={handleSearchSubmit}
        aria-label="Filter messages by date"
      >
        <label>
          From
          <input
            type="date"
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
          />
        </label>
        <label>
          Through
          <input
            type="date"
            value={endDate}
            onChange={(event) => setEndDate(event.target.value)}
          />
        </label>
        <button type="submit" disabled={!startDate && !endDate && !searchText.trim()}>
          Filter
        </button>
      </form>

      {pinnedMessages.length > 0 && (
        <section className="pinned-messages-strip" aria-label="Pinned messages">
          <div className="pinned-messages-strip-heading">
            <Pin size={15} />
            <strong>Pinned messages</strong>
            <button
              type="button"
              onClick={() => setPinnedMessagesOpen(true)}
            >
              View all
            </button>
          </div>
          <div className="pinned-messages-strip-list">
            {pinnedMessages.slice(0, 3).map((pin) => (
              <button
                type="button"
                key={pin.id}
                className="pinned-message-preview"
                onClick={() => handleJumpToPinnedMessage(pin.id)}
              >
                <strong>{pin.sender_username}</strong>
                <span>{pin.content || "Attachment"}</span>
              </button>
            ))}
          </div>
        </section>
      )}
      {appearanceOpen && (
        <AppearancePanel
          appearance={appearance}
          onChange={setAppearance}
          onClose={() => setAppearanceOpen(false)}
        />
      )}
      {scheduledOpen && (
        <ScheduledMessagesPanel
          messages={scheduledMessages}
          onCancel={handleCancelScheduledMessage}
          onClose={() => setScheduledOpen(false)}
        />
      )}
      {timelineOpen && (
        <TimelinePanel
          token={token}
          conversationId={conversationId}
          currentUserId={currentUserId}
          getEvents={getTimelineEvents}
          createEvent={createTimelineEvent}
          deleteEvent={deleteTimelineEvent}
          onClose={() => setTimelineOpen(false)}
        />
      )}

      {pinnedMessagesOpen && (
        <div className="pinned-messages-backdrop">
          <section
            className="pinned-messages-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="pinned-messages-title"
          >
            <header>
              <div>
                <h2 id="pinned-messages-title">Pinned messages</h2>
                <span>{pinnedMessages.length} in this conversation</span>
              </div>
              <button
                type="button"
                onClick={() => setPinnedMessagesOpen(false)}
                aria-label="Close pinned messages"
              >
                <X size={19} />
              </button>
            </header>
            <div className="pinned-messages-list">
              {pinnedMessages.map((pin) => (
                <div className="pinned-message-item" key={pin.id}>
                  <button
                    type="button"
                    className="pinned-message-content"
                    onClick={() => handleJumpToPinnedMessage(pin.id)}
                  >
                    <strong>{pin.sender_username}</strong>
                    <span>{pin.content || "Attachment"}</span>
                    <small>
                      Pinned by {pin.pinned_by_username} ·{" "}
                      {new Date(pin.pinned_at).toLocaleString()}
                    </small>
                  </button>
                  {canPinMessages && (
                    <button
                      type="button"
                      className="pinned-message-unpin"
                      onClick={() => handleUnpinMessage(pin.id)}
                      disabled={pendingMessageActionId === pin.id}
                      aria-label={`Unpin message from ${pin.sender_username}`}
                      title="Unpin message"
                    >
                      <PinOff size={16} />
                    </button>
                  )}
                </div>
              ))}
              {pinnedMessages.length === 0 && (
                <p className="pinned-messages-empty">
                  No messages have been pinned yet.
                </p>
              )}
            </div>
          </section>
        </div>
      )}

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
            id={`message-${message.id}`}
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
            onPin={handlePinMessage}
            onUnpin={handleUnpinMessage}
            canPin={canPinMessages}
            isPinned={pinnedMessages.some((pin) => pin.id === message.id)}
            highlighted={highlightedMessageId === message.id}
            conversations={conversations}
            token={token}
            onError={setError}
          />
        ))}
        <div ref={messagesEnd} />
      </div>
      <MessageInput
        onSendMessage={handleSendMessage}
        onScheduleMessage={handleScheduleMessage}
        onSendAttachment={handleSendAttachment}
        onTyping={handleTyping}
        replyTo={replyTo}
        onCancelReply={() => setReplyTo(null)}
        isSending={sending}
        expiresInSeconds={expiresInSeconds}
        onExpiresInSecondsChange={setExpiresInSeconds}
      />
    </main>
  );
}

export default ChatWindow;
