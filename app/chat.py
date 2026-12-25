"""POST /api/chat: the limits, the memory between messages, and the stream of events.

The events are described in docs/chat-events.md.
"""
import asyncio
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from . import agent, clock, llm
from .agent_tools import open_shop
from .auth import bearer, current_user, user_from_token
from .cart import lock_user
from .db import SessionLocal, get_db
from .limits import RateLimit, client_ip
from .models import ChatUsage, Order, StoredConversation, User

DEMO_MESSAGES = 20
messages_per_ip = RateLimit(calls=60, seconds=60 * 60)
BUSY_SECONDS = 180  # longer than any turn. After a crash, the conversation is free again by itself.

DEMO_LIMIT = ("That's all the messages this demo has. Your cart and your order still work, and with a free account "
              "we can keep talking.")
IP_LIMIT = "That's a lot of messages from one place. Please take a breather and come back in an hour."
STILL_BUSY = "I'm still working on your last message. One moment."
NO_MODEL = "Genie is not set up on this server yet."

log = logging.getLogger("genie")


class ChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=1000)]
    # Chosen by the browser, with crypto.randomUUID(). A new id starts a new conversation.
    conversation_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")]
    # Only for a spoken message: how sure the browser is about the words. 0 if it does not say. It only makes Genie more careful.
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None
    # The page was loaded again since the last message. Then a yes to the old preview orders nothing: Genie shows it once more.
    after_reload: bool = False


def _count_demo_message(db: Session, user: User) -> None:
    """The caller holds the user's lock, so two messages at once cannot both be number 20."""
    usage = db.get(ChatUsage, user.id)
    if usage is None:
        usage = ChatUsage(user_id=user.id, messages=0)
        db.add(usage)
    if usage.messages >= DEMO_MESSAGES:
        raise HTTPException(429, DEMO_LIMIT)
    usage.messages += 1


def begin(token: str | None, body: ChatRequest, ip: str) -> tuple[User, agent.Conversation]:
    """Everything that can refuse a message, before a model is asked. If we refuse, nothing is saved."""
    with SessionLocal() as db:
        user = user_from_token(db, token) if token else None
        if user is None:
            raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
        if not llm.MODELS:
            raise HTTPException(503, NO_MODEL)
        lock_user(db, user)

        # The user is part of the key. Somebody else's conversation id simply starts a new, empty conversation.
        stored = db.get(StoredConversation, (user.id, body.conversation_id))
        if stored is None:
            # The page was opened again: "where is my food?" should still work.
            latest_order = db.scalar(select(func.max(Order.id)).where(Order.user_id == user.id))
            stored = StoredConversation(user_id=user.id, id=body.conversation_id, history=[], busy_until=0,
                                        order_id=latest_order)
            db.add(stored)
        if stored.busy_until > clock.now():
            raise HTTPException(409, STILL_BUSY)
        stored.busy_until = clock.now() + BUSY_SECONDS

        # A yes to an open preview needs no model and is always free: nobody gets stuck one word before dinner.
        conversation = agent.Conversation(stored.history, stored.preview, stored.order_id, body.after_reload)
        if agent.simple_answer(body.message, conversation) is None:
            if user.is_demo:
                _count_demo_message(db, user)
            if not messages_per_ip.allow(ip):
                raise HTTPException(429, IP_LIMIT, headers={"Retry-After": "3600"})
        db.commit()
        return user, conversation


def finish(user: User, conversation_id: str, conversation: agent.Conversation) -> None:
    with SessionLocal() as db:
        db.execute(
            update(StoredConversation)
            .where(StoredConversation.user_id == user.id, StoredConversation.id == conversation_id)
            .values(history=agent.recent(conversation.history), preview=conversation.preview,
                    order_id=conversation.order_id, busy_until=0))
        db.commit()


async def _run(token: str, body: ChatRequest, user: User, conversation: agent.Conversation,
               events: asyncio.Queue) -> None:
    """One turn. It runs beside the response, so it finishes and is saved even if the browser goes away."""
    def emit(name: str, data: dict) -> None:
        events.put_nowait(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n")

    turn = None
    try:
        async with open_shop(token) as shop:
            turn = agent.Turn(conversation, user, shop, emit)
            await turn.run(body.message, body.confidence)
    except Exception:
        log.exception("A chat turn failed")
        emit("error", {"message": "Something went wrong on my side. Please try again.", "can_retry": True})
    try:
        await run_in_threadpool(finish, user, body.conversation_id, conversation)
    except Exception:
        log.exception("A conversation could not be saved")
    emit("done", {
        "tool_calls": turn.tool_calls if turn else 0,
        "input_tokens": turn.input_tokens if turn else 0,
        "output_tokens": turn.output_tokens if turn else 0,
    })
    events.put_nowait(None)  # the end


router = APIRouter(prefix="/api/chat", tags=["chat"])
_running: set[asyncio.Task] = set()  # Python may throw away a task that nobody holds on to


@router.delete("/{conversation_id}", status_code=204)
def forget(conversation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """For logging out: what was said, and an open preview, are gone. Orders and the cart stay."""
    db.execute(delete(StoredConversation).where(StoredConversation.user_id == user.id, StoredConversation.id == conversation_id))
    db.commit()


@router.post("")
async def chat(body: ChatRequest, request: Request,
               credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    token = credentials.credentials if credentials else None
    user, conversation = await run_in_threadpool(begin, token, body, client_ip(request))

    events: asyncio.Queue[str | None] = asyncio.Queue()
    task = asyncio.create_task(_run(token, body, user, conversation, events))
    _running.add(task)
    task.add_done_callback(_running.discard)

    async def stream():
        while (event := await events.get()) is not None:
            yield event

    # The headers stop proxies from collecting or compressing the events and sending them all at the end.
    # background: if the browser goes away, the request still lasts until the turn is saved. Otherwise Vercel
    # would see a finished request and could freeze us in the middle of the turn.
    return StreamingResponse(stream(), media_type="text/event-stream", background=BackgroundTask(asyncio.wait, [task]),
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
