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

export function getMessages(token, conversationId) {
  return request(
    `/api/v1/conversations/${conversationId}/messages`,
    token
  );
}

export function sendMessage(token, conversationId, content) {
  return request(
    `/api/v1/conversations/${conversationId}/messages`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ content }),
    }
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
