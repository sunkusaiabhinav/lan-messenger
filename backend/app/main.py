from fastapi import FastAPI

from app.database import Base, engine
from app.models.user import User

app = FastAPI(title="LAN Messenger API")


Base.metadata.create_all(bind=engine)


@app.get("/")
def home():
    return {"message": "LAN Messenger API is running"}