
import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import inspect, text

from app.core.exception_handlers import (
    handle_unexpected_error,
    handle_validation_error,
)
from app.core.logging_config import setup_logging, get_logger
from app.core.websocket_manager import connection_manager
from app.database import Base, SessionLocal, engine
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message, MessageAttachment, MessageDeletion
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.routers.auth import router as auth_router
from app.routers.conversations import router as conversations_router
from app.routers.messages import router as messages_router
from app.routers.notifications import router as notifications_router
from app.routers.users import router as users_router
from app.services.message_service import (
    expire_deleted_message_backups,
    expire_disappearing_messages,
)

setup_logging()

logger = get_logger(__name__)

def _expire_message_backups() -> int:
    db = SessionLocal()
    try:
        return expire_deleted_message_backups(db)
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()


def _expire_disappearing_messages() -> list[tuple[int, int]]:
    db = SessionLocal()
    try:
        return expire_disappearing_messages(db)
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()


async def _message_deletion_cleanup_loop() -> None:
    while True:
        try:
            expired_count = await asyncio.to_thread(_expire_message_backups)
            if expired_count:
                logger.info(
                    "Expired undo data for %s deleted messages",
                    expired_count,
                )
            expired_messages = await asyncio.to_thread(_expire_disappearing_messages)
            for conversation_id, message_id in expired_messages:
                await connection_manager.broadcast(
                    conversation_id,
                    {"type": "message_expired", "message_id": message_id},
                )
        except SQLAlchemyError:
            logger.exception("Failed to expire deleted-message undo data")
        except Exception:
            logger.exception("Unexpected error in deleted-message cleanup")

        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    cleanup_task = asyncio.create_task(_message_deletion_cleanup_loop())
    logger.info("LAN Messenger API started successfully")
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="LAN Messenger API", lifespan=lifespan)

app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_exception_handler(Exception, handle_unexpected_error)


@app.middleware("http")
async def log_request_outcome(request: Request, call_next):
    started_at = perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        response = await handle_unexpected_error(request, exc)

    elapsed_ms = (perf_counter() - started_at) * 1000
    log_message = "Request completed: %s %s returned %s in %.2f ms"
    log_values = (
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    if response.status_code >= 500:
        logger.error(log_message, *log_values)
    elif response.status_code >= 400:
        logger.warning(log_message, *log_values)
    else:
        logger.info(log_message, *log_values)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"http://(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):5173",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

try:
    Base.metadata.create_all(bind=engine)
    message_columns = {
        column["name"]
        for column in inspect(engine).get_columns("messages")
    }
    if "expires_at" not in message_columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE messages "
                    "ADD COLUMN expires_at DATETIME"
                )
            )
    user_columns = {
        column["name"]
        for column in inspect(engine).get_columns("users")
    }
    if "session_version" not in user_columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE users "
                    "ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0"
                )
            )
except SQLAlchemyError:
    logger.exception("Database initialization failed")
    raise

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(notifications_router)

@app.get("/")
def home():
    logger.info("Home endpoint accessed")
    return {"message": "LAN Messenger API is running"}
