import { useEffect, useState } from "react";
import {
  getGroupMembers,
  inviteGroupMember,
  leaveGroup,
  removeGroupMember,
  searchUsers,
} from "../api/conversations";

function GroupManagement({
  conversation,
  token,
  currentUserId,
  onClose,
  onConversationChanged,
}) {
  const [members, setMembers] = useState([]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyUserId, setBusyUserId] = useState(null);
  const [error, setError] = useState("");
  const currentMember = members.find((member) => member.id === currentUserId);
  const isAdmin = currentMember?.is_admin || false;

  async function refreshMembers() {
    const response = await getGroupMembers(token, conversation.id);
    setMembers(response.members);
  }

  useEffect(() => {
    let active = true;
    getGroupMembers(token, conversation.id)
      .then(({ members: groupMembers }) => {
        if (active) setMembers(groupMembers);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [conversation.id, token]);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      return undefined;
    }

    let active = true;
    const timeoutId = window.setTimeout(() => {
      searchUsers(token, trimmed)
        .then((users) => {
          if (active) {
            setResults(
              users.filter(
                (user) => !members.some((member) => member.id === user.id)
              )
            );
          }
        })
        .catch((requestError) => {
          if (active) setError(requestError.message);
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timeoutId);
    };
  }, [members, query, token]);

  async function handleInvite(userId) {
    setBusyUserId(userId);
    setError("");
    try {
      await inviteGroupMember(token, conversation.id, userId);
      setQuery("");
      setResults([]);
      await refreshMembers();
      await onConversationChanged();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleRemove(userId) {
    setBusyUserId(userId);
    setError("");
    try {
      await removeGroupMember(token, conversation.id, userId);
      await refreshMembers();
      await onConversationChanged();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleLeave() {
    setError("");
    try {
      await leaveGroup(token, conversation.id);
      await onConversationChanged();
      onClose();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  function handleSearchChange(value) {
    setQuery(value);
    if (value.trim().length < 2) {
      setResults([]);
    }
  }

  return (
    <div className="group-manager-backdrop" role="presentation">
      <section
        className="group-manager"
        role="dialog"
        aria-modal="true"
        aria-labelledby="group-manager-title"
      >
        <header>
          <div>
            <h2 id="group-manager-title">{conversation.name}</h2>
            <span>{members.length} members</span>
          </div>
          <button type="button" onClick={onClose} aria-label="Close group settings">
            ×
          </button>
        </header>
        {error && <p className="group-manager-error" role="alert">{error}</p>}
        {isAdmin && (
          <div className="group-invite">
            <label htmlFor="group-invite-search">Invite people</label>
            <input
              id="group-invite-search"
              value={query}
              onChange={(event) => handleSearchChange(event.target.value)}
              placeholder="Search by username"
            />
            {results.map((user) => (
              <button
                type="button"
                key={user.id}
                onClick={() => handleInvite(user.id)}
                disabled={busyUserId === user.id}
              >
                Add {user.username}
              </button>
            ))}
          </div>
        )}
        <h3>Members</h3>
        <div className="group-member-list">
          {loading && <p>Loading members...</p>}
          {members.map((member) => (
            <div className="group-member" key={member.id}>
              <span>
                {member.username}
                {member.is_admin && <small>Admin</small>}
              </span>
              {isAdmin && !member.is_admin && (
                <button
                  type="button"
                  onClick={() => handleRemove(member.id)}
                  disabled={busyUserId === member.id}
                >
                  Remove
                </button>
              )}
            </div>
          ))}
        </div>
        <footer>
          <button type="button" className="group-leave" onClick={handleLeave}>
            Leave group
          </button>
        </footer>
      </section>
    </div>
  );
}

export default GroupManagement;
