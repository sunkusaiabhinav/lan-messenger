
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message
from app.models.user import User
from app.routers.auth import router as auth_router
from app.routers.conversations import router as conversations_router
from app.routers.messages import router as messages_router
from app.routers.users import router as users_router
from app.core.logging_config import setup_logging, get_logger

setup_logging()

logger = get_logger(__name__)

app = FastAPI(title="LAN Messenger API")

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


@app.on_event("startup")
def startup_event():
    logger.info("LAN Messenger API started successfully")


@app.get("/")
def home():
    logger.info("Home endpoint accessed")
    return {"message": "LAN Messenger API is running"}
