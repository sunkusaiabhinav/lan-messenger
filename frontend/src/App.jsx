
import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import ChatWindow from "./components/ChatWindow";
import AuthPage from "./components/AuthPage";
import { useAuth } from "./context/auth-context";
import {
  createDirectConversation,
  getConversations,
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
  const searchRequestId = useRef(0);

  useEffect(() => {
    let active = true;

    getConversations(token)
      .then(({ conversations: loadedConversations }) => {
        if (!active) return;
        setConversations(loadedConversations);
        setSelectedChat(
          (current) =>
            loadedConversations.find((item) => item.id === current?.id) ||
            loadedConversations[0] ||
            null
        );
        setConversationError("");
      })
      .catch((error) => {
        if (!active) return;
        setConversationError(error.message);
      })
      .finally(() => {
        if (active) setConversationLoading(false);
      });

    return () => {
      active = false;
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
        conversationLoading={conversationLoading}
        conversationError={conversationError}
      />

      <ChatWindow
        selectedChat={
          selectedChat
            ? {
                ...selectedChat,
                name: selectedChat.other_user.username,
              }
            : null
        }
        token={token}
        currentUserId={user.id}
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
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
