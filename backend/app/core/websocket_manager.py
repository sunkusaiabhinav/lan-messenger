import logging

from fastapi import WebSocket, WebSocketDisconnect


logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, dict[int, set[WebSocket]]] = {}

    async def connect(
        self,
        conversation_id: int,
        user_id: int,
        websocket: WebSocket,
    ) -> None:
        conversation_connections = self._connections.setdefault(
            conversation_id,
            {},
        )
        user_connections = conversation_connections.setdefault(user_id, set())
        user_connections.add(websocket)

    async def disconnect(
        self,
        conversation_id: int,
        user_id: int,
        websocket: WebSocket,
    ) -> None:
        conversation_connections = self._connections.get(conversation_id)
        if conversation_connections is None:
            return

        user_connections = conversation_connections.get(user_id)
        if user_connections is not None:
            user_connections.discard(websocket)
            if not user_connections:
                conversation_connections.pop(user_id, None)

        if not conversation_connections:
            self._connections.pop(conversation_id, None)

    async def close_user_connections(self, user_id: int) -> None:
        targets = [
            (conversation_id, websocket)
            for conversation_id, users in tuple(self._connections.items())
            for websocket in tuple(users.get(user_id, ()))
        ]
        for conversation_id, websocket in targets:
            try:
                await websocket.close(
                    code=4401,
                    reason="Session revoked",
                )
            except (OSError, RuntimeError, WebSocketDisconnect):
                logger.warning(
                    "Failed to close revoked WebSocket. Conversation ID: %s, "
                    "user ID: %s",
                    conversation_id,
                    user_id,
                )
            finally:
                await self.disconnect(conversation_id, user_id, websocket)

    async def broadcast(
        self,
        conversation_id: int,
        payload: dict[str, object],
    ) -> None:
        conversation_connections = self._connections.get(conversation_id, {})
        failed_connections: list[tuple[int, WebSocket]] = []

        targets = [
            (user_id, websocket)
            for user_id, connections in tuple(conversation_connections.items())
            for websocket in tuple(connections)
        ]
        for user_id, websocket in targets:
            try:
                await websocket.send_json(payload)
            except (OSError, RuntimeError, WebSocketDisconnect):
                logger.warning(
                    "Removing disconnected WebSocket. Conversation ID: %s, "
                    "user ID: %s",
                    conversation_id,
                    user_id,
                )
                failed_connections.append((user_id, websocket))

        for user_id, websocket in failed_connections:
            await self.disconnect(conversation_id, user_id, websocket)


connection_manager = ConnectionManager()
