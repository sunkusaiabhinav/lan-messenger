
import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import ChatWindow from "./components/ChatWindow";
import AuthPage from "./components/AuthPage";
import PasswordResetPage from "./components/PasswordResetPage";
import { useAuth } from "./context/auth-context";
import {
  createDirectConversation,
  createGroup,
  getConversations,
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  searchUsers,
} from "./api/conversations";
import "./App.css";

function MessengerApp() {
  const { token, user, logout } = useAuth();
  const [conversations, setConversations] = useState([]);
  const [selectedChat, setSelectedChat] = useState(null);
  const [conversationLoading, setConversationLoading] = useState(true);
  const [conversationError, setConversationError] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [notifications, setNotifications] = useState([]);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const [notificationError, setNotificationError] = useState("");
  const [browserNotificationsEnabled, setBrowserNotificationsEnabled] =
    useState(
      () =>
        window.localStorage.getItem(
          "lan-messenger-browser-notifications"
        ) === "enabled"
    );
  const searchRequestId = useRef(0);
  const notificationIds = useRef(new Set());
  const notificationListLoaded = useRef(false);

  useEffect(() => {
    let active = true;

    async function refreshConversations() {
      try {
        const { conversations: loadedConversations } =
          await getConversations(token);
        if (!active) return;
        setConversations(loadedConversations);
        setSelectedChat(
          (current) =>
            loadedConversations.find((item) => item.id === current?.id) ||
            loadedConversations[0] ||
            null
        );
        setConversationError("");
      } catch (error) {
        if (active) setConversationError(error.message);
      } finally {
        if (active) setConversationLoading(false);
      }
    }

    refreshConversations();
    const intervalId = window.setInterval(refreshConversations, 30000);

    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [token]);

  useEffect(() => {
    let active = true;

    async function refreshNotifications() {
      try {
        const result = await getNotifications(token);
        if (!active) return;

        if (notificationListLoaded.current) {
          const newlyReceived = result.notifications.filter(
            (notification) =>
              !notification.read_at &&
              !notificationIds.current.has(notification.id)
          );
          if (
            window.localStorage.getItem(
              "lan-messenger-browser-notifications"
            ) === "enabled" &&
            "Notification" in window &&
            window.Notification.permission === "granted"
          ) {
            newlyReceived.forEach((notification) => {
              new window.Notification("LAN Messenger", {
                body: notification.summary,
                tag: `lan-message-${notification.id}`,
              });
            });
          }
        }

        notificationIds.current = new Set(
          result.notifications.map((notification) => notification.id)
        );
        notificationListLoaded.current = true;
        setNotifications(result.notifications);
        setUnreadNotificationCount(result.unread_count);
        setNotificationError("");
      } catch (error) {
        if (active) setNotificationError(error.message);
      }
    }

    refreshNotifications();
    const intervalId = window.setInterval(refreshNotifications, 30000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [token]);

  const handleSearchUsers = useCallback(
    async (query) => {
      const requestId = ++searchRequestId.current;
      if (!query) {
        setSearchResults([]);
        setSearchError("");
        setSearchLoading(false);
        return;
      }

      setSearchLoading(true);
      setSearchError("");
      try {
        const results = await searchUsers(token, query);
        if (requestId === searchRequestId.current) {
          setSearchResults(results);
        }
      } catch (error) {
        if (requestId === searchRequestId.current) {
          setSearchError(error.message);
          setSearchResults([]);
        }
      } finally {
        if (requestId === searchRequestId.current) {
          setSearchLoading(false);
        }
      }
    },
    [token]
  );

  async function handleStartConversation(user) {
    setSearchError("");
    try {
      const conversation = await createDirectConversation(token, user.id);
      const { conversations: loadedConversations } =
        await getConversations(token);
      setConversations(loadedConversations);
      const selected =
        loadedConversations.find((item) => item.id === conversation.id) ||
        conversation;
      setSelectedChat(selected);
      setSearchResults([]);
      return true;
    } catch (error) {
      setSearchError(error.message);
      return false;
    }
  }

  async function handleCreateGroup(name, userIds) {
    setSearchError("");
    try {
      const group = await createGroup(token, name, userIds);
      const { conversations: loadedConversations } =
        await getConversations(token);
      setConversations(loadedConversations);
      setSelectedChat(
        loadedConversations.find((item) => item.id === group.id) || group
      );
      return true;
    } catch (error) {
      setSearchError(error.message);
      return false;
    }
  }

  async function handleOpenNotification(notification) {
    try {
      await markNotificationRead(token, notification.id);
      setNotifications((current) =>
        current.map((item) =>
          item.id === notification.id
            ? { ...item, read_at: item.read_at || new Date().toISOString() }
            : item
        )
      );
      setUnreadNotificationCount((count) =>
        Math.max(0, count - (notification.read_at ? 0 : 1))
      );
      if (notification.conversation_id) {
        const { conversations: loadedConversations } =
          await getConversations(token);
        setConversations(loadedConversations);
        const selected = loadedConversations.find(
          (item) => item.id === notification.conversation_id
        );
        if (selected) setSelectedChat(selected);
      }
    } catch (error) {
      setNotificationError(error.message);
    }
  }

  async function handleEnableBrowserNotifications() {
    if (browserNotificationsEnabled) {
      window.localStorage.removeItem(
        "lan-messenger-browser-notifications"
      );
      setBrowserNotificationsEnabled(false);
      setNotificationError("");
      return;
    }
    if (!("Notification" in window)) {
      setNotificationError("This browser does not support desktop notifications.");
      return;
    }
    const permission = await window.Notification.requestPermission();
    if (permission === "granted") {
      window.localStorage.setItem(
        "lan-messenger-browser-notifications",
        "enabled"
      );
      setBrowserNotificationsEnabled(true);
      setNotificationError("");
    } else {
      window.localStorage.removeItem(
        "lan-messenger-browser-notifications"
      );
      setBrowserNotificationsEnabled(false);
      setNotificationError("Browser notifications were not enabled.");
    }
  }

  async function handleMarkAllNotificationsRead() {
    try {
      await markAllNotificationsRead(token);
      const readAt = new Date().toISOString();
      setNotifications((current) =>
        current.map((notification) => ({
          ...notification,
          read_at: notification.read_at || readAt,
        }))
      );
      setUnreadNotificationCount(0);
    } catch (error) {
      setNotificationError(error.message);
    }
  }

  async function handleRefreshConversations() {
    const { conversations: loadedConversations } =
      await getConversations(token);
    setConversations(loadedConversations);
    setSelectedChat((current) =>
      loadedConversations.find((item) => item.id === current?.id) || null
    );
  }

  return (
    <div className={`messenger${selectedChat ? " has-selected-chat" : ""}`}>
      <Sidebar
        conversations={conversations}
        currentUser={user}
        selectedChat={selectedChat}
        onSelectChat={setSelectedChat}
        onLogout={logout}
        onSearchUsers={handleSearchUsers}
        searchResults={searchResults}
        searchLoading={searchLoading}
        searchError={searchError}
        onStartConversation={handleStartConversation}
        onCreateGroup={handleCreateGroup}
        notifications={notifications}
        unreadNotificationCount={unreadNotificationCount}
        notificationError={notificationError}
        onOpenNotification={handleOpenNotification}
        onEnableBrowserNotifications={handleEnableBrowserNotifications}
        browserNotificationsEnabled={browserNotificationsEnabled}
        onMarkAllNotificationsRead={handleMarkAllNotificationsRead}
        conversationLoading={conversationLoading}
        conversationError={conversationError}
      />

      <ChatWindow
        selectedChat={
          selectedChat
            ? {
                ...selectedChat,
                name:
                  selectedChat.conversation_type === "group"
                    ? selectedChat.name
                    : selectedChat.other_user?.username,
              }
            : null
        }
        conversations={conversations}
        token={token}
        currentUserId={user.id}
        onRefreshConversations={handleRefreshConversations}
        onBackToConversations={() => setSelectedChat(null)}
      />
    </div>
  );
}

function ProtectedMessenger() {
  const { user, loading } = useAuth();

  if (loading) {
    return <div className="auth-loading">Loading...</div>;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <MessengerApp />;
}

function PublicAuthPage({ mode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return <div className="auth-loading">Loading...</div>;
  }

  if (user) {
    return <Navigate to="/" replace />;
  }

  return <AuthPage mode={mode} />;
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<ProtectedMessenger />} />
      <Route
        path="/login"
        element={<PublicAuthPage mode="login" />}
      />
      <Route
        path="/register"
        element={<PublicAuthPage mode="register" />}
      />
      <Route
        path="/forgot-password"
        element={<PasswordResetPage mode="request" />}
      />
      <Route
        path="/reset-password"
        element={<PasswordResetPage mode="confirm" />}
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
