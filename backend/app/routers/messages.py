import asyncio
import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketState

from app.core.jwt import verify_access_token
from app.core.websocket_manager import connection_manager
from app.database import SessionLocal, get_db
from app.models.conversation import ConversationMember
from app.models.message import Message
from app.models.user import User
from app.schemas.message import (
    MessageCreate,
    MessageListResponse,
    MessageResponse,
)
from app.core.dependencies import get_current_user
from app.services.message_service import (
    ConversationNotFound,
    create_conversation_message,
    get_conversation_messages,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations",
    tags=["Messages"],
)


def _message_response(
    message: Message,
    sender_username: str,
) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        sender_username=sender_username,
        content=message.content,
        created_at=message.created_at,
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListResponse,
)
def list_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, gt=0),
) -> MessageListResponse:
    try:
        messages = get_conversation_messages(
            db,
            conversation_id,
            current_user.id,
            limit,
            before_id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve messages. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve messages",
        )

    return MessageListResponse(
        messages=[
            _message_response(message, username)
            for message, username in messages
        ]
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: int,
    request: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username = create_conversation_message(
            db,
            conversation_id,
            current_user,
            request.content,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to send message",
        )

    response = _message_response(message, sender_username)
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.websocket("/{conversation_id}/live")
async def conversation_live(
    websocket: WebSocket,
    conversation_id: int,
) -> None:
    await websocket.accept()
    db = SessionLocal()
    user_id: int | None = None
    connected = False

    try:
        try:
            auth_message = await asyncio.wait_for(
                websocket.receive_json(),
                timeout=5,
            )
        except asyncio.TimeoutError:
            await websocket.close(code=4401, reason="Authentication required")
            return

        if not isinstance(auth_message, dict) or auth_message.get("type") != "authenticate":
            await websocket.close(code=4401, reason="Invalid authentication")
            return

        token = auth_message.get("token")
        if not isinstance(token, str):
            await websocket.close(code=4401, reason="Invalid authentication")
            return

        user_id = verify_access_token(token)
        if user_id is None:
            await websocket.close(code=4401, reason="Invalid or expired token")
            return

        user = db.scalar(
            select(User).where(
                User.id == user_id,
                User.is_active.is_(True),
            )
        )
        if user is None:
            await websocket.close(code=4401, reason="Invalid credentials")
            return

        membership = db.scalar(
            select(ConversationMember.conversation_id).where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user_id,
            )
        )
        if membership is None:
            await websocket.close(code=4403, reason="Not a conversation member")
            return

        await connection_manager.connect(conversation_id, user_id, websocket)
        connected = True
        logger.info(
            "WebSocket connected. Conversation ID: %s, user ID: %s",
            conversation_id,
            user_id,
        )
        await websocket.send_json({"type": "ready"})

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info(
            "WebSocket disconnected. Conversation ID: %s, user ID: %s",
            conversation_id,
            user_id,
        )
    except (SQLAlchemyError, ValueError):
        logger.exception(
            "WebSocket authentication or database error. Conversation ID: %s",
            conversation_id,
        )
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.close(code=1011, reason="Connection failed")
    finally:
        if connected and user_id is not None:
            await connection_manager.disconnect(
                conversation_id,
                user_id,
                websocket,
            )
        db.close()
