
import { useEffect, useRef, useState } from "react";
import {
  MessageCircle,
  Search,
  LogOut,
  Plus,
} from "lucide-react";

function Sidebar({
  conversations,
  currentUser,
  selectedChat,
  onSelectChat,
  onLogout,
  onSearchUsers,
  searchResults,
  searchLoading,
  searchError,
  onStartConversation,
  conversationLoading,
  conversationError,
}) {
  const [query, setQuery] = useState("");
  const [newChatMode, setNewChatMode] = useState(false);
  const searchInput = useRef(null);
  const normalizedQuery = query.trim();

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      onSearchUsers(
        normalizedQuery.length >= 2 ? normalizedQuery : ""
      );
    }, 250);

    return () => window.clearTimeout(timeoutId);
  }, [normalizedQuery, onSearchUsers]);

  async function startConversation(user) {
    const started = await onStartConversation(user);
    if (!started) return;
    setQuery("");
    setNewChatMode(false);
  }

  const showingSearchResults = normalizedQuery.length >= 2;

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="brand">
          <MessageCircle size={27} />
          <h2>Messenger</h2>
        </div>
      </div>

      <div className="search-box">
        <Search size={18} />
        <input
          ref={searchInput}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onFocus={() => setNewChatMode(true)}
          placeholder="Search people to chat..."
          aria-label="Search users"
        />
        <button
          type="button"
          title="Start a new chat"
          aria-label="Start a new chat"
          onClick={() => {
            setNewChatMode(true);
            searchInput.current?.focus();
          }}
        >
          <Plus size={19} />
        </button>
      </div>

      <h3 className="section-title">
        {showingSearchResults || newChatMode ? "FIND PEOPLE" : "MESSAGES"}
      </h3>

      <div className="contact-list">
        {showingSearchResults ? (
          <>
            {searchLoading && (
              <p className="sidebar-message">Searching users...</p>
            )}
            {searchError && (
              <p className="sidebar-message sidebar-error" role="alert">
                {searchError}
              </p>
            )}
            {!searchLoading &&
              !searchError &&
              searchResults.length === 0 && (
                <p className="sidebar-message">No users found.</p>
              )}
            {searchResults.map((user) => (
              <button
                type="button"
                key={user.id}
                className="contact search-result"
                onClick={() => startConversation(user)}
              >
                <span className="avatar">{user.username[0]}</span>
                <span className="contact-info">
                  <strong>{user.username}</strong>
                  <span className="contact-subtitle">Start a conversation</span>
                </span>
              </button>
            ))}
          </>
        ) : (
          <>
            {conversationLoading && (
              <p className="sidebar-message">Loading conversations...</p>
            )}
            {conversationError && (
              <p className="sidebar-message sidebar-error" role="alert">
                {conversationError}
              </p>
            )}
            {!conversationLoading &&
              !conversationError &&
              conversations.length === 0 && (
                <p className="sidebar-message">
                  No conversations yet. Search for someone to start a chat.
                </p>
              )}
            {conversations.map((conversation) => {
              const name = conversation.other_user.username;

              return (
                <button
                  type="button"
                  key={conversation.id}
                  className={`contact ${
                    selectedChat?.id === conversation.id ? "active" : ""
                  }`}
                  onClick={() => onSelectChat(conversation)}
                >
                  <span className="avatar">{name[0]}</span>
                  <span className="contact-info">
                    <strong>{name}</strong>
                    <span className="contact-subtitle">Direct message</span>
                  </span>
                </button>
              );
            })}
          </>
        )}
      </div>

      <footer className="account-panel">
        <div className="avatar account-avatar" aria-hidden="true">
          {currentUser.username[0].toUpperCase()}
        </div>
        <div className="account-details">
          <strong title={currentUser.username}>{currentUser.username}</strong>
          <span title={currentUser.email}>{currentUser.email}</span>
          <small>
            <span className="session-dot" />
            Signed in
          </small>
        </div>
        <button
          type="button"
          className="account-signout"
          title="Sign out"
          aria-label={`Sign out ${currentUser.username}`}
          onClick={onLogout}
        >
          <LogOut size={18} />
        </button>
      </footer>
    </aside>
  );
}

export default Sidebar;
