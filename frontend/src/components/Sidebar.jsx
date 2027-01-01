
import { useEffect, useRef, useState } from "react";
import {
  Bell,
  MessageCircle,
  Search,
  LogOut,
  Plus,
  Sparkles,
  UsersRound,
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
  onCreateGroup,
  notifications,
  unreadNotificationCount,
  notificationError,
  browserNotificationsEnabled,
  onOpenNotification,
  onEnableBrowserNotifications,
  onMarkAllNotificationsRead,
  conversationLoading,
  conversationError,
}) {
  const [query, setQuery] = useState("");
  const [newChatMode, setNewChatMode] = useState(false);
  const [groupMode, setGroupMode] = useState(false);
  const [groupName, setGroupName] = useState("");
  const [selectedUserIds, setSelectedUserIds] = useState([]);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [creatingGroup, setCreatingGroup] = useState(false);
  const [priorityFirst, setPriorityFirst] = useState(true);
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
    if (groupMode) {
      setSelectedUserIds((current) =>
        current.includes(user.id)
          ? current.filter((id) => id !== user.id)
          : [...current, user.id]
      );
      return;
    }
    const started = await onStartConversation(user);
    if (!started) return;
    setQuery("");
    setNewChatMode(false);
  }

  async function createGroup() {
    setCreatingGroup(true);
    const created = await onCreateGroup(groupName.trim(), selectedUserIds);
    setCreatingGroup(false);
    if (!created) return;
    setGroupName("");
    setSelectedUserIds([]);
    setGroupMode(false);
    setNewChatMode(false);
    setQuery("");
  }

  const showingSearchResults = normalizedQuery.length >= 2;
  const displayedConversations = [...conversations].sort((first, second) => {
    const activityDifference =
      new Date(second.last_activity_at || second.created_at) -
      new Date(first.last_activity_at || first.created_at);
    if (!priorityFirst) return activityDifference;
    return (
      Number(second.unread_count > 0) - Number(first.unread_count > 0) ||
      second.unread_count - first.unread_count ||
      activityDifference
    );
  });

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="brand">
          <MessageCircle size={27} />
          <h2>Messenger</h2>
        </div>
        <div className="sidebar-header-actions">
          <button
            type="button"
            className="sidebar-icon-button"
            aria-label="Create group"
            title="Create group"
            onClick={() => {
              setGroupMode((current) => !current);
              setNewChatMode(true);
              setNotificationsOpen(false);
              searchInput.current?.focus();
            }}
          >
            <UsersRound size={18} />
          </button>
          <button
            type="button"
            className="sidebar-icon-button notification-trigger"
            aria-label={`Notifications${unreadNotificationCount ? `, ${unreadNotificationCount} unread` : ""}`}
            title="Notifications"
            onClick={() => setNotificationsOpen((current) => !current)}
          >
            <Bell size={18} />
            {unreadNotificationCount > 0 && (
              <span>{unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}</span>
            )}
          </button>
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

      <div className="section-heading">
        <h3 className="section-title">
          {notificationsOpen
            ? "NOTIFICATIONS"
            : groupMode
              ? "CREATE A GROUP"
              : showingSearchResults || newChatMode
                ? "FIND PEOPLE"
                : priorityFirst
                  ? "PRIORITY INBOX"
                  : "ALL MESSAGES"}
        </h3>
        {!notificationsOpen && !groupMode && !showingSearchResults && !newChatMode && (
          <button
            type="button"
            className={`priority-toggle${priorityFirst ? " active" : ""}`}
            onClick={() => setPriorityFirst((current) => !current)}
            aria-pressed={priorityFirst}
            title="Prioritize unread conversations, then latest activity"
          >
            <Sparkles size={14} />
            {priorityFirst ? "Priority" : "Recent"}
          </button>
        )}
      </div>

      <div className="contact-list">
        {notificationsOpen ? (
          <section className="notification-panel">
            <div className="notification-panel-actions">
              <button type="button" onClick={onEnableBrowserNotifications}>
                {browserNotificationsEnabled
                  ? "Disable browser alerts"
                  : "Enable browser alerts"}
              </button>
              <button type="button" onClick={onMarkAllNotificationsRead}>
                Mark all read
              </button>
            </div>
            {notificationError && (
              <p className="sidebar-message sidebar-error" role="alert">
                {notificationError}
              </p>
            )}
            {notifications.map((notification) => (
              <button
                type="button"
                key={notification.id}
                className={`notification-item ${notification.read_at ? "read" : ""}`}
                onClick={() => {
                  onOpenNotification(notification);
                  setNotificationsOpen(false);
                }}
              >
                <strong>{notification.summary}</strong>
                <span>
                  {new Date(notification.created_at).toLocaleString()}
                </span>
              </button>
            ))}
            {notifications.length === 0 && (
              <p className="sidebar-message">You're all caught up.</p>
            )}
          </section>
        ) : (
          <>
            {groupMode && (
              <div className="group-create-panel">
                <input
                  value={groupName}
                  onChange={(event) => setGroupName(event.target.value)}
                  placeholder="Group name"
                  aria-label="Group name"
                  maxLength={80}
                />
                <p>{selectedUserIds.length} people selected</p>
                {searchError && (
                  <p className="sidebar-error" role="alert">
                    {searchError}
                  </p>
                )}
                <button
                  type="button"
                  onClick={createGroup}
                  disabled={
                    creatingGroup ||
                    !groupName.trim() ||
                    selectedUserIds.length === 0
                  }
                >
                  {creatingGroup ? "Creating..." : "Create group"}
                </button>
              </div>
            )}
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
                className={`contact search-result ${
                  selectedUserIds.includes(user.id) ? "active" : ""
                }`}
                onClick={() => startConversation(user)}
              >
                <span className="avatar">{user.username[0]}</span>
                <span className="contact-info">
                  <strong>{user.username}</strong>
                  <span className="contact-subtitle">
                    {groupMode
                      ? selectedUserIds.includes(user.id)
                        ? "Selected"
                        : "Add to group"
                      : "Start a conversation"}
                  </span>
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
            {displayedConversations.map((conversation) => {
              const name =
                conversation.conversation_type === "group"
                  ? conversation.name
                  : conversation.other_user?.username || "Conversation";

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
                    <span className="contact-subtitle">
                      {conversation.conversation_type === "group"
                        ? `Group · ${conversation.member_count} members`
                        : "Direct message"}
                    </span>
                  </span>
                  {conversation.unread_count > 0 && (
                    <span
                        className="conversation-unread-badge"
                        aria-label={`${conversation.unread_count} unread messages`}
                    >
                        {conversation.unread_count > 99
                          ? "99+"
                          : conversation.unread_count}
                    </span>
                  )}
                </button>
              );
            })}
          </>
            )}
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
