const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  `${window.location.protocol}//${window.location.hostname}:8000`;

async function request(path, token, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...options.headers,
    },
  });

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : "Request failed";

    throw new Error(detail);
  }

  return data;
}

export function getConversations(token) {
  return request("/api/v1/conversations", token);
}

export function searchUsers(token, query) {
  return request(
    `/api/v1/users/search?q=${encodeURIComponent(query)}`,
    token
  );
}

export function createDirectConversation(token, userId) {
  return request("/api/v1/conversations/direct", token, {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export function createGroup(token, name, userIds) {
  return request("/api/v1/conversations/groups", token, {
    method: "POST",
    body: JSON.stringify({ name, user_ids: userIds }),
  });
}

export function getGroupMembers(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/members`,
    token
  );
}

export function inviteGroupMember(token, conversationId, userId) {
  return request(
    `/api/v1/conversations/${conversationId}/members`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }
  );
}

export function removeGroupMember(token, conversationId, userId) {
  return request(
    `/api/v1/conversations/${conversationId}/members/${userId}`,
    token,
    { method: "DELETE" }
  );
}

export function leaveGroup(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/leave`,
    token,
    { method: "POST" }
  );
}

export function getNotifications(token) {
  return request("/api/v1/notifications?limit=50", token);
}

export function markNotificationRead(token, notificationId) {
  return request(
    `/api/v1/notifications/${notificationId}/read`,
    token,
    { method: "POST" }
  );
}

export function markAllNotificationsRead(token) {
  return request("/api/v1/notifications/read-all", token, {
    method: "POST",
  });
}

export function getMessages(
  token,
  conversationId,
  { beforeId, search, startAt, endAt } = {}
) {
  const params = new URLSearchParams();
  if (beforeId) params.set("before_id", beforeId);
  if (search) params.set("search", search);
  if (startAt) params.set("start_at", startAt);
  if (endAt) params.set("end_at", endAt);
  const query = params.size > 0 ? `?${params.toString()}` : "";
  return request(
    `/api/v1/conversations/${conversationId}/messages${query}`,
    token
  );
}

export function getScheduledMessages(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/scheduled-messages`,
    token
  );
}

export function scheduleMessage(token, conversationId, content, scheduledFor) {
  return request(
    `/api/v1/conversations/${conversationId}/scheduled-messages`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ content, scheduled_for: scheduledFor }),
    }
  );
}

export function cancelScheduledMessage(
  token,
  conversationId,
  scheduledMessageId
) {
  return request(
    `/api/v1/conversations/${conversationId}/scheduled-messages/${scheduledMessageId}`,
    token,
    { method: "DELETE" }
  );
}

export function getTimelineEvents(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/events`,
    token
  );
}

export function createTimelineEvent(token, conversationId, event) {
  return request(
    `/api/v1/conversations/${conversationId}/events`,
    token,
    {
      method: "POST",
      body: JSON.stringify(event),
    }
  );
}

export function deleteTimelineEvent(token, conversationId, eventId) {
  return request(
    `/api/v1/conversations/${conversationId}/events/${eventId}`,
    token,
    { method: "DELETE" }
  );
}

export function getPinnedMessages(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/pinned-messages`,
    token
  );
}

export function pinMessage(token, conversationId, messageId) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/pin`,
    token,
    { method: "POST" }
  );
}

export function unpinMessage(token, conversationId, messageId) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/pin`,
    token,
    { method: "DELETE" }
  );
}

export function sendMessage(
  token,
  conversationId,
  content,
  replyToMessageId,
  expiresInSeconds
) {
  return request(
    `/api/v1/conversations/${conversationId}/messages`,
    token,
    {
      method: "POST",
      body: JSON.stringify({
        content,
        reply_to_message_id: replyToMessageId || null,
        expires_in_seconds: expiresInSeconds || null,
      }),
    }
  );
}

export function editMessage(token, conversationId, messageId, content) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify({ content }),
    }
  );
}

export function forwardMessage(
  token,
  sourceConversationId,
  messageId,
  targetConversationId
) {
  return request(
    `/api/v1/conversations/${sourceConversationId}/messages/${messageId}/forward`,
    token,
    {
      method: "POST",
      body: JSON.stringify({
        target_conversation_id: targetConversationId,
      }),
    }
  );
}

export function toggleMessageReaction(
  token,
  conversationId,
  messageId,
  emoji
) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/reactions`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ emoji }),
    }
  );
}

export function uploadMessageAttachment(
  token,
  conversationId,
  file,
  expiresInSeconds
) {
  const filename = encodeURIComponent(file.name);
  const expiryQuery = expiresInSeconds
    ? `&expires_in_seconds=${expiresInSeconds}`
    : "";
  return request(
    `/api/v1/conversations/${conversationId}/messages/attachments?filename=${filename}${expiryQuery}`,
    token,
    {
      method: "POST",
      body: file,
      headers: {
        "Content-Type": file.type || "application/octet-stream",
      },
    }
  );
}

export async function fetchMessageAttachment(token, downloadUrl) {
  const response = await fetch(`${API_BASE_URL}${downloadUrl}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const detail =
      typeof data?.detail === "string" ? data.detail : "Download failed";
    throw new Error(detail);
  }

  return response.blob();
}

export function deleteMessageForEveryone(token, conversationId, messageId) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}`,
    token,
    { method: "DELETE" }
  );
}

export function undoMessageDeletion(token, conversationId, messageId) {
  return request(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/undo-delete`,
    token,
    { method: "POST" }
  );
}

export function connectToConversation(token, conversationId, onEvent) {
  const websocketBase = API_BASE_URL.replace(/^http/, "ws");
  const socket = new WebSocket(
    `${websocketBase}/api/v1/conversations/${conversationId}/live`
  );

  socket.addEventListener("open", () => {
    socket.send(
      JSON.stringify({
        type: "authenticate",
        token,
      })
    );
  });

  socket.addEventListener("message", (event) => {
    try {
      onEvent(JSON.parse(event.data));
    } catch {
      onEvent({
        type: "error",
        message: "Received an invalid live-message response",
      });
    }
  });

  socket.addEventListener("error", () => {
    onEvent({ type: "connection_error" });
  });

  socket.addEventListener("close", () => {
    onEvent({ type: "disconnected" });
  });

  return socket;
}
