import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers.chat import router as chat_router  # NEW: the chat router

load_dotenv()

app = FastAPI(title="IntelliDesk API")

origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)  # NEW: registers POST /api/chat


@app.get("/health")
def health():
    return {"status": "ok", "service": "intellidesk-backend"}