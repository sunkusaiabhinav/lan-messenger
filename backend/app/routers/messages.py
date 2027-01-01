import asyncio
import logging
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased
from starlette.websockets import WebSocketState

from app.core.jwt import verify_access_token
from app.core.websocket_manager import connection_manager
from app.database import SessionLocal, get_db
from app.models.conversation import ConversationMember
from app.models.message import (
    Message,
    MessageAttachment,
    MessageDeletion,
    MessageEdit,
    MessageReceipt,
    MessageReaction,
    MessageReference,
)
from app.models.user import User
from app.schemas.message import (
    MessageAttachmentResponse,
    MessageCreate,
    MessageEditRequest,
    MessageForwardRequest,
    MessageListResponse,
    MessageReactionRequest,
    MessageReactionResponse,
    MessageReceiptResponse,
    MessageReferenceResponse,
    MessageResponse,
    PinnedMessageListResponse,
    PinnedMessageResponse,
)
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.services.message_service import (
    AttachmentFileMissing,
    AttachmentNotFound,
    ConversationNotFound,
    create_conversation_message,
    create_message_attachment,
    delete_conversation_message,
    edit_conversation_message,
    expire_deleted_message_backups,
    expire_disappearing_messages,
    forward_conversation_message,
    get_conversation_attachment,
    get_conversation_messages,
    mark_message_receipts,
    get_conversation_pins,
    pin_conversation_message,
    MessageActionForbidden,
    MessageAlreadyDeleted,
    MessageHasNoText,
    MessagePinPermissionDenied,
    MessageNotDeleted,
    MessageNotFound,
    MessageUndoExpired,
    toggle_message_reaction,
    unpin_conversation_message,
    undo_conversation_message_deletion,
)
from app.services.notification_service import (
    mark_conversation_notifications_read,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations",
    tags=["Messages"],
)


def _message_response(
    message: Message,
    sender_username: str,
    deletion: MessageDeletion | None = None,
    attachments: list[MessageAttachment] | None = None,
    edited_at: datetime | None = None,
    reference: MessageReferenceResponse | None = None,
    reactions: list[MessageReactionResponse] | None = None,
    receipts: list[MessageReceiptResponse] | None = None,
) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        sender_username=sender_username,
        content=message.content,
        created_at=message.created_at,
        expires_at=message.expires_at,
        is_deleted=deletion is not None,
        undo_until=(
            deletion.undo_until
            if deletion is not None and deletion.original_content is not None
            else None
        ),
        edited_at=edited_at,
        reference=reference,
        reactions=reactions or [],
        receipts=receipts or [],
        attachments=[
            MessageAttachmentResponse(
                id=attachment.id,
                filename=attachment.filename,
                media_type=attachment.media_type,
                size_bytes=attachment.size_bytes,
                download_url=(
                    f"/api/v1/conversations/{message.conversation_id}/messages/"
                    f"{message.id}/attachments/{attachment.id}"
                ),
            )
            for attachment in attachments or []
        ]
        if deletion is None
        else [],
    )


def _attachments_by_message_id(
    db: Session,
    messages: list[Message],
) -> dict[int, list[MessageAttachment]]:
    if not messages:
        return {}

    message_ids = [message.id for message in messages]
    attachments = db.scalars(
        select(MessageAttachment)
        .where(MessageAttachment.message_id.in_(message_ids))
        .order_by(MessageAttachment.id)
    ).all()

    grouped: dict[int, list[MessageAttachment]] = {}
    for attachment in attachments:
        grouped.setdefault(attachment.message_id, []).append(attachment)
    return grouped


def _message_details(
    db: Session,
    messages: list[Message],
    current_user_id: int,
) -> tuple[
    dict[int, datetime],
    dict[int, MessageReferenceResponse],
    dict[int, list[MessageReactionResponse]],
    dict[int, list[MessageReceiptResponse]],
]:
    if not messages:
        return {}, {}, {}, {}

    message_ids = [message.id for message in messages]
    edits = db.scalars(
        select(MessageEdit).where(MessageEdit.message_id.in_(message_ids))
    ).all()
    edited_at_by_id = {edit.message_id: edit.edited_at for edit in edits}

    source_message = aliased(Message)
    source_user = aliased(User)
    reference_rows = db.execute(
        select(
            MessageReference.message_id,
            MessageReference.reference_type,
            source_message.id,
            source_message.content,
            source_user.username,
            MessageDeletion.message_id,
        )
        .join(
            source_message,
            source_message.id == MessageReference.source_message_id,
        )
        .join(source_user, source_user.id == source_message.sender_id)
        .outerjoin(
            MessageDeletion,
            MessageDeletion.message_id == source_message.id,
        )
        .where(MessageReference.message_id.in_(message_ids))
    ).all()
    reference_by_id = {
        row[0]: MessageReferenceResponse(
            id=row[2],
            sender_username=row[4],
            content="" if row[5] is not None else row[3],
            is_deleted=row[5] is not None,
            reference_type=row[1],
        )
        for row in reference_rows
    }

    reaction_rows = db.execute(
        select(
            MessageReaction.message_id,
            MessageReaction.emoji,
            func.count(MessageReaction.id),
            func.sum(
                case(
                    (MessageReaction.user_id == current_user_id, 1),
                    else_=0,
                )
            ),
        )
        .where(MessageReaction.message_id.in_(message_ids))
        .group_by(MessageReaction.message_id, MessageReaction.emoji)
        .order_by(MessageReaction.emoji)
    ).all()
    reactions_by_id: dict[int, list[MessageReactionResponse]] = {}
    for row in reaction_rows:
        reactions_by_id.setdefault(row[0], []).append(
            MessageReactionResponse(
                emoji=row[1],
                count=row[2],
                reacted_by_me=bool(row[3]),
            )
        )

    receipt_rows = db.execute(
        select(
            MessageReceipt.message_id,
            MessageReceipt.user_id,
            User.username,
            MessageReceipt.status,
            MessageReceipt.read_at,
        )
        .join(User, User.id == MessageReceipt.user_id)
        .where(MessageReceipt.message_id.in_(message_ids))
        .order_by(MessageReceipt.user_id)
    ).all()
    receipts_by_id: dict[int, list[MessageReceiptResponse]] = {}
    for row in receipt_rows:
        receipts_by_id.setdefault(row[0], []).append(
            MessageReceiptResponse(
                user_id=row[1],
                username=row[2],
                status=row[3],
                read_at=row[4],
            )
        )

    return (
        edited_at_by_id,
        reference_by_id,
        reactions_by_id,
        receipts_by_id,
    )


def _detailed_message_response(
    db: Session,
    message: Message,
    sender_username: str,
    current_user_id: int,
    deletion: MessageDeletion | None = None,
    attachments: list[MessageAttachment] | None = None,
) -> MessageResponse:
    edited_at, references, reactions, receipts = _message_details(
        db,
        [message],
        current_user_id,
    )
    return _message_response(
        message,
        sender_username,
        deletion,
        attachments,
        edited_at.get(message.id),
        references.get(message.id),
        reactions.get(message.id),
        receipts.get(message.id),
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListResponse,
)
async def list_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, gt=0),
    search: str | None = Query(default=None, min_length=1, max_length=200),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> MessageListResponse:
    if any(
        value is not None and value.utcoffset() is None
        for value in (start_at, end_at)
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_at and end_at must include a timezone",
        )
    if (
        start_at is not None
        and end_at is not None
        and start_at > end_at
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_at must be earlier than or equal to end_at",
        )
    read_message_ids: list[int] = []
    try:
        expire_deleted_message_backups(db)
        expired_messages = expire_disappearing_messages(db)
        for conversation_id, message_id in expired_messages:
            await connection_manager.broadcast(
                conversation_id,
                {"type": "message_expired", "message_id": message_id},
            )
        messages = get_conversation_messages(
            db,
            conversation_id,
            current_user.id,
            limit,
            before_id,
            search,
            start_at,
            end_at,
        )
        read_message_ids = mark_message_receipts(
            db,
            conversation_id,
            current_user.id,
            [message.id for message, _, _ in messages],
            "read",
        )
        mark_conversation_notifications_read(
            db,
            conversation_id,
            current_user.id,
        )
        (
            edited_at_by_id,
            reference_by_id,
            reactions_by_id,
            receipts_by_id,
        ) = _message_details(
            db,
            [message for message, _, _ in messages],
            current_user.id,
        )
        attachments_by_id = _attachments_by_message_id(
            db,
            [message for message, _, deletion in messages if deletion is None],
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

    if read_message_ids:
        await connection_manager.broadcast(
            conversation_id,
            {
                "type": "message_receipt",
                "message_ids": read_message_ids,
                "user_id": current_user.id,
                "username": current_user.username,
                "status": "read",
                "read_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    return MessageListResponse(
        messages=[
            _message_response(
                message,
                username,
                deletion,
                attachments_by_id.get(message.id),
                edited_at_by_id.get(message.id),
                reference_by_id.get(message.id),
                reactions_by_id.get(message.id),
                receipts_by_id.get(message.id),
            )
            for message, username, deletion in messages
        ]
    )


@router.get(
    "/{conversation_id}/pinned-messages",
    response_model=PinnedMessageListResponse,
)
def list_pinned_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PinnedMessageListResponse:
    try:
        pins, can_pin = get_conversation_pins(
            db,
            conversation_id,
            current_user.id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve pinned messages. Conversation ID: %s, "
            "user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve pinned messages",
        )

    return PinnedMessageListResponse(
        can_pin=can_pin,
        pinned_messages=[
            PinnedMessageResponse(
                id=message.id,
                conversation_id=message.conversation_id,
                sender_id=message.sender_id,
                sender_username=sender_username,
                content=message.content,
                created_at=message.created_at,
                pinned_by_id=pin.pinned_by_id,
                pinned_by_username=pinner_username,
                pinned_at=pin.pinned_at,
            )
            for pin, message, sender_username, pinner_username in pins
        ],
    )


@router.post(
    "/{conversation_id}/messages/{message_id}/pin",
    response_model=PinnedMessageResponse,
)
async def pin_message(
    conversation_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PinnedMessageResponse:
    try:
        pin, message, sender_username, pinner_username = (
            pin_conversation_message(
                db,
                conversation_id,
                message_id,
                current_user,
            )
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deleted messages cannot be pinned",
        )
    except MessagePinPermissionDenied:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group admin can pin messages",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to pin message. Message ID: %s, conversation ID: %s, "
            "user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to pin message",
        )

    response = PinnedMessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        sender_username=sender_username,
        content=message.content,
        created_at=message.created_at,
        pinned_by_id=pin.pinned_by_id,
        pinned_by_username=pinner_username,
        pinned_at=pin.pinned_at,
    )
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message_pinned",
            "pin": response.model_dump(mode="json"),
        },
    )
    return response


@router.delete(
    "/{conversation_id}/messages/{message_id}/pin",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unpin_message(
    conversation_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        removed = unpin_conversation_message(
            db,
            conversation_id,
            message_id,
            current_user,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessagePinPermissionDenied:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group admin can unpin messages",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to unpin message. Message ID: %s, conversation ID: %s, "
            "user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to unpin message",
        )

    if removed:
        await connection_manager.broadcast(
            conversation_id,
            {
                "type": "message_unpinned",
                "message_id": message_id,
            },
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
            request.reply_to_message_id,
            request.expires_in_seconds,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Reply target not found",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot reply to a deleted message",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to send message. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to send message",
        )

    response = _detailed_message_response(
        db,
        message,
        sender_username,
        current_user.id,
    )
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.patch(
    "/{conversation_id}/messages/{message_id}",
    response_model=MessageResponse,
)
async def edit_message(
    conversation_id: int,
    message_id: int,
    request: MessageEditRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username, _ = edit_conversation_message(
            db,
            conversation_id,
            message_id,
            current_user,
            request.content,
        )
        response = _detailed_message_response(
            db,
            message,
            sender_username,
            current_user.id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageActionForbidden:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own messages",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deleted messages cannot be edited",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to edit message. Message ID: %s, conversation ID: %s, "
            "user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to edit message",
        )

    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message_updated",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.post(
    "/{conversation_id}/messages/{message_id}/forward",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def forward_message(
    conversation_id: int,
    message_id: int,
    request: MessageForwardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username = forward_conversation_message(
            db,
            conversation_id,
            request.target_conversation_id,
            message_id,
            current_user,
        )
        attachments = _attachments_by_message_id(db, [message]).get(
            message.id,
            [],
        )
        response = _detailed_message_response(
            db,
            message,
            sender_username,
            current_user.id,
            attachments=attachments,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deleted messages cannot be forwarded",
        )
    except MessageHasNoText:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Messages without text cannot be forwarded",
        )
    except OSError:
        logger.exception(
            "Filesystem error while forwarding message. Message ID: %s, "
            "source conversation ID: %s, target conversation ID: %s, "
            "user ID: %s",
            message_id,
            conversation_id,
            request.target_conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to forward message",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to forward message. Message ID: %s, source conversation "
            "ID: %s, target conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            request.target_conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to forward message",
        )

    await connection_manager.broadcast(
        request.target_conversation_id,
        {
            "type": "message",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.post(
    "/{conversation_id}/messages/{message_id}/reactions",
    response_model=MessageResponse,
)
async def react_to_message(
    conversation_id: int,
    message_id: int,
    request: MessageReactionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username = toggle_message_reaction(
            db,
            conversation_id,
            message_id,
            current_user,
            request.emoji,
        )
        response = _detailed_message_response(
            db,
            message,
            sender_username,
            current_user.id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deleted messages cannot be reacted to",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to toggle message reaction. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update reaction",
        )

    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message_updated",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.post(
    "/{conversation_id}/messages/attachments",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_message_attachment(
    conversation_id: int,
    request: Request,
    filename: str = Query(min_length=1, max_length=255),
    expires_in_seconds: int | None = Query(default=None, ge=1, le=604800),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    max_size_mb = settings.MAX_ATTACHMENT_SIZE_BYTES / (1024 * 1024)
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_size = int(content_length)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid content length",
            )
        if declared_size > settings.MAX_ATTACHMENT_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Attachment exceeds the {max_size_mb:g} MB limit",
            )

    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > settings.MAX_ATTACHMENT_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Attachment exceeds the {max_size_mb:g} MB limit",
            )
        content.extend(chunk)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Attachment cannot be empty",
        )

    try:
        message, sender_username, attachment = create_message_attachment(
            db,
            conversation_id,
            current_user,
            filename,
            bytes(content),
            expires_in_seconds,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to save attachment. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save attachment",
        )
    except OSError:
        logger.exception(
            "Filesystem error while saving attachment. "
            "Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save attachment",
        )

    response = _message_response(
        message,
        sender_username,
        attachments=[attachment],
    )
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.delete(
    "/{conversation_id}/messages/{message_id}",
    response_model=MessageResponse,
)
async def delete_message(
    conversation_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username, deletion = delete_conversation_message(
            db,
            conversation_id,
            message_id,
            current_user,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageActionForbidden:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own messages",
        )
    except MessageAlreadyDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Message has already been deleted",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to delete message. Message ID: %s, conversation ID: %s, "
            "user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete message",
        )

    response = _message_response(message, sender_username, deletion)
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message_deleted",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.post(
    "/{conversation_id}/messages/{message_id}/undo-delete",
    response_model=MessageResponse,
)
async def undo_delete_message(
    conversation_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    try:
        message, sender_username = undo_conversation_message_deletion(
            db,
            conversation_id,
            message_id,
            current_user,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except MessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    except MessageActionForbidden:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the sender can undo this deletion",
        )
    except MessageNotDeleted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Message is not deleted",
        )
    except MessageUndoExpired:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="The 10-minute undo period has expired",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to undo message deletion. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to restore message",
        )

    try:
        attachments = _attachments_by_message_id(db, [message]).get(
            message.id,
            [],
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve restored message attachments. "
            "Message ID: %s, conversation ID: %s",
            message_id,
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to restore message",
        )

    response = _detailed_message_response(
        db,
        message,
        sender_username,
        current_user.id,
        attachments=attachments,
    )
    await connection_manager.broadcast(
        conversation_id,
        {
            "type": "message_restored",
            "message": response.model_dump(mode="json"),
        },
    )
    return response


@router.get(
    "/{conversation_id}/messages/{message_id}/attachments/{attachment_id}",
)
def download_message_attachment(
    conversation_id: int,
    message_id: int,
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    try:
        attachment, path = get_conversation_attachment(
            db,
            conversation_id,
            message_id,
            attachment_id,
            current_user.id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except AttachmentNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attachment not found",
        )
    except AttachmentFileMissing:
        logger.error(
            "Attachment metadata exists but its file is missing. "
            "Attachment ID: %s, conversation ID: %s",
            attachment_id,
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve attachment",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve attachment. Attachment ID: %s, "
            "conversation ID: %s, user ID: %s",
            attachment_id,
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve attachment",
        )
    except OSError:
        logger.exception(
            "Filesystem error while retrieving attachment. "
            "Attachment ID: %s, conversation ID: %s",
            attachment_id,
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve attachment",
        )

    return FileResponse(
        path,
        media_type=attachment.media_type,
        filename=attachment.filename,
        content_disposition_type=(
            "inline"
            if attachment.media_type.startswith("image/")
            else "attachment"
        ),
        headers={
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.websocket("/{conversation_id}/live")
async def conversation_live(
    websocket: WebSocket,
    conversation_id: int,
) -> None:
    await websocket.accept()
    db = SessionLocal()
    user_id: int | None = None
    username: str | None = None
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
        if verify_access_token(token, user.session_version) is None:
            await websocket.close(code=4401, reason="Invalid credentials")
            return
        username = user.username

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
            live_message = await websocket.receive_json()
            if not isinstance(live_message, dict):
                logger.warning(
                    "Ignoring invalid WebSocket event. Conversation ID: %s, "
                    "user ID: %s",
                    conversation_id,
                    user_id,
                )
                await websocket.send_json(
                    {"type": "error", "message": "Invalid live event"}
                )
                continue

            if live_message.get("type") == "typing":
                is_typing = live_message.get("is_typing")
                if not isinstance(is_typing, bool):
                    await websocket.send_json(
                        {"type": "error", "message": "Invalid typing event"}
                    )
                    continue
                await connection_manager.broadcast(
                    conversation_id,
                    {
                        "type": "typing",
                        "user_id": user_id,
                        "username": username,
                        "is_typing": is_typing,
                    },
                )
                continue

            if live_message.get("type") == "receipt":
                message_id = live_message.get("message_id")
                receipt_status = live_message.get("status")
                if (
                    not isinstance(message_id, int)
                    or isinstance(message_id, bool)
                    or message_id <= 0
                    or not isinstance(receipt_status, str)
                    or receipt_status not in {"delivered", "read"}
                ):
                    await websocket.send_json(
                        {"type": "error", "message": "Invalid receipt event"}
                    )
                    continue
                try:
                    updated_ids = mark_message_receipts(
                        db,
                        conversation_id,
                        user_id,
                        [message_id],
                        receipt_status,
                    )
                except SQLAlchemyError:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": "Unable to update message receipt",
                        }
                    )
                    continue

                if updated_ids:
                    await connection_manager.broadcast(
                        conversation_id,
                        {
                            "type": "message_receipt",
                            "message_ids": updated_ids,
                            "user_id": user_id,
                            "username": username,
                            "status": receipt_status,
                            "read_at": (
                                datetime.now(timezone.utc).isoformat()
                                if receipt_status == "read"
                                else None
                            ),
                        },
                    )
                continue

            await websocket.send_json(
                {"type": "error", "message": "Unsupported live event"}
            )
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
