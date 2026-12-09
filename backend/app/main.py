
import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.database import Base, SessionLocal, engine
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message, MessageAttachment, MessageDeletion
from app.models.user import User
from app.routers.auth import router as auth_router
from app.routers.conversations import router as conversations_router
from app.routers.messages import router as messages_router
from app.routers.notifications import router as notifications_router
from app.routers.users import router as users_router
from app.core.logging_config import setup_logging, get_logger
from app.services.message_service import expire_deleted_message_backups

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


async def _message_deletion_cleanup_loop() -> None:
    while True:
        try:
            expired_count = await asyncio.to_thread(_expire_message_backups)
            if expired_count:
                logger.info(
                    "Expired undo data for %s deleted messages",
                    expired_count,
                )
        except SQLAlchemyError:
            logger.exception("Failed to expire deleted-message undo data")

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

Base.metadata.create_all(bind=engine)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(notifications_router)

@app.get("/")
def home():
    logger.info("Home endpoint accessed")
    return {"message": "LAN Messenger API is running"}
