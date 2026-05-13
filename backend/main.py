from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.assistant_engine import AssistantEngine
from backend.models.assistant_message import AssistantResponse, UserMessage
from backend.storage.history_store import HistoryStore

app = FastAPI()
engine = AssistantEngine()
history_store = HistoryStore()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/message")
def message(body: UserMessage):
    reply_text, intent_type = engine.process_message(body.text)
    history_store.save_interaction(body.text, reply_text, intent_type)
    return AssistantResponse(text=reply_text, type="assistant")


@app.get("/history")
def history():
    return history_store.get_history()
