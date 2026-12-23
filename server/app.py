"""FastAPI app: login, Coach chat (streamed), static PWA. Run: python -m server.main"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from contextlib import asynccontextmanager

from .auth import COOKIE, PasswordFile, Throttle
from .checkins import Checkins
from .atelier import AtelierService, pauses_router
from .atelier import router as atelier_router
from .agenda import AgendaService, agenda_router, alerts_loop, sync_loop
from .briefing import ArgosClient, BriefingService
from .briefing import router as briefing_router
from .iris import MailService, mail_router
from .settings import StateSessions, settings_router
from .themis import ThemisClient
from . import athena
from .gym import GymService, gym_router
from .finance import FinanceService, finance_router
from .health import health_router
from .sport import apple_router, sport_router
from .watches import WatchService, watch_loop, watches_router
from .life import LifeService, life_router
from .notes import mnemosyne_prompt, notes_router
from .nutrition import nutrition_router
from .push import Push
from .coach import CoachClient, CoachError, session_id
from .store import SESSION_DAYS, WebStore
from .system import RunJournal, system_router
from .heimdall import Heimdall
from .qg import QGService, athena_runner, qg_router
from core.qg import Memory, QGStore
from core.review import current_day
from core.system import Monitor

log = logging.getLogger("eterland.web")

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "app" / "dist"

SECURITY_HEADERS = {
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                                "form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
}


class LoginBody(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class ChatBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class StudioChat(ChatBody):
    images: list[str] = Field(default=[], max_length=12)


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class SubscriptionBody(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    keys: SubscriptionKeys | None = None


def create_app(store: WebStore, passwords: PasswordFile, coach: CoachClient, dist: Path = DIST,
               push: Push | None = None, checkins: Checkins | None = None,
               life: LifeService | None = None, themis: ThemisClient | None = None,
               monitor: Monitor | None = None, studio: AtelierService | None = None,
               money: FinanceService | None = None, mail: MailService | None = None,
               memory: Memory | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loops = [asyncio.create_task(checkins.loop())] if checkins else []
        if agenda_service is not None and push is not None:
            loops.append(asyncio.create_task(alerts_loop(agenda_service, push)))
        if agenda_service is not None and os.environ.get("AGENDA_SYNC_LOOP", "on") != "off":
            loops.append(asyncio.create_task(sync_loop(agenda_service)))
        if briefing_service is not None and os.environ.get("BRIEFING_LOOP", "on") != "off":
            loops.append(asyncio.create_task(briefing_service.loop()))
        if mail_service is not None and os.environ.get("MAIL_LOOP", "on") != "off":
            loops.append(asyncio.create_task(mail_service.loop()))
        if watch_service is not None and os.environ.get("WATCH_LOOP", "on") != "off":
            loops.append(asyncio.create_task(watch_loop(watch_service)))
        if studio is not None and os.environ.get("ATELIER_LOOP", "on") != "off":
            loops += [asyncio.create_task(studio.loop()), asyncio.create_task(studio.outside())]
        if monitor is not None and os.environ.get("SYSTEM_LOOP", "on") != "off":
            loops += [asyncio.create_task(monitor.loop()), asyncio.create_task(monitor.backup_loop()),
                      asyncio.create_task(heimdall.loop())]
            monitor.watchman = lambda: heimdall.on_duty
        yield
        for loop in loops:
            loop.cancel()

    agenda_service = AgendaService(life) if life is not None else None
    watch_service = WatchService(life) if life is not None else None
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    throttle = Throttle()
    journal = RunJournal(monitor.store) if monitor is not None else None
    briefing_service = BriefingService(life, ArgosClient(coach=coach), push, journal,
                                       refuse=studio.refuse if studio else None) if life is not None else None
    refuse = studio.refuse if studio is not None else (lambda agent: None)
    heimdall = Heimdall(monitor, coach, journal, refuse) if monitor is not None else None
    if memory is None and life is not None:
        memory = Memory(QGStore(store.path))
    recall = memory.wrap if memory is not None else (lambda agent, text, sid: text)
    mail_service = None
    if life is not None:
        mail_service = mail or MailService(life)
        mail_service.push, mail_service.journal, mail_service.recall = push, journal, recall
        if studio is not None:
            mail_service.refuse, mail_service.paused = studio.refuse, studio.paused
        briefing_service.mail_line = mail_service.line
    tasks: set[asyncio.Task] = set()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # CSRF: state-changing calls must come from our own page (cookie is also SameSite=Strict).
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            host = request.headers.get("host", "")
            if origin is not None and origin.split("://", 1)[-1] != host:
                return JSONResponse({"detail": "origine refusée"}, status_code=403)
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def user(request: Request) -> None:
        if not store.session_valid(request.cookies.get(COOKIE)):
            raise HTTPException(401, "non connecté")

    # ------------------------------------------------------------------ auth
    @app.get("/api/me")
    def me(request: Request):
        return {"logged_in": store.session_valid(request.cookies.get(COOKIE)),
                "configured": passwords.configured()}

    @app.post("/api/login")
    def login(body: LoginBody, request: Request, response: Response):
        ip = request.client.host if request.client else "?"
        wait = throttle.locked(ip)
        if wait:
            raise HTTPException(429, f"trop d'essais, réessaie dans {wait // 60 + 1} min")
        if not passwords.verify(body.password):
            throttle.fail(ip)
            log.warning("web login failed ip=%s", ip)
            raise HTTPException(401, "mot de passe incorrect")
        throttle.success(ip)
        token = store.create_session(request.headers.get("user-agent", ""))
        response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, secure=True,
                            samesite="strict", path="/")
        log.info("web login ok ip=%s", ip)
        return {"ok": True}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        store.delete_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    # ------------------------------------------------------------------ chat
    @app.get("/api/chat/{agent}", dependencies=[Depends(user)])
    def history(agent: str, before: int | None = None):
        if agent not in ("coach", "themis", "athena", "calliope", "joseph", "mnemosyne", "iris"):
            raise HTTPException(404)
        return {"messages": store.messages(agent, before=before)}

    @app.post("/api/chat/coach", dependencies=[Depends(user)])
    async def send_coach(body: ChatBody):
        return await stream_coach(body.text, body.text, [])

    @app.post("/api/chat/athena", dependencies=[Depends(user)])
    async def send_athena(body: ChatBody):
        sid = session_id().replace("eterland-web-", "athena-")
        return await stream_agent("athena", lambda: coach.stream(athena.wrap(recall("athena", body.text, sid)), sid),
                                  body.text, sid)

    @app.post("/api/chat/calliope", dependencies=[Depends(user)])
    async def send_calliope(body: StudioChat):
        if studio is None:
            raise HTTPException(404)
        sid, week, shown = session_id().replace("eterland-web-", "calliope-"), f"{studio.now():%G-%V}", body.text
        if body.images:
            studio.store.put("stats_week", week)
            shown += f"\n\n({len(body.images)} capture{'s' if len(body.images) > 1 else ''})"
        return await stream_agent("calliope", lambda: studio.chat(recall("calliope", body.text, sid), body.images, week), shown, sid)

    async def stream_coach(prompt: str, shown: str, images: list[str], finish=None,
                           temporary: bool = False) -> StreamingResponse:
        """Sends `prompt` (and images) to Coach in the day's session, stores `shown` as the user's message
        and streams the answer as server-sent events. Used by the chat and by the Life page.
        temporary: a one-off exchange (the Nutrition scan) in its own Hermes session, kept out of the chat
        and of the day's conversation; only what the page then saves (the meal) reaches Coach's data."""
        sid = f"scan-{uuid.uuid4().hex[:16]}" if temporary else session_id()
        return await stream_agent("coach", lambda: coach.stream(prompt if temporary else recall("coach", prompt, sid), sid, images), shown, sid, finish=finish,
                                  keep=not temporary, kind="scan" if temporary else "chat")

    async def stream_agent(agent: str, produce, shown: str, sid: str = "", finish=None,
                           keep: bool = True, kind: str = "chat") -> StreamingResponse:
        """Stores `shown` as the user's message in `agent`'s conversation, streams what `produce()` yields
        (delta / tool events) as server-sent events, and stores the answer. `finish(text)`, when given, turns
        the answer into data for the page (the `done` event carries it as `result`, or `result_error`)."""
        refused = refuse(agent)
        if refused:
            raise HTTPException(423, refused)
        sid = sid or session_id()
        now = datetime.now().isoformat(timespec="seconds")
        sent = store.add_message(agent, "user", shown, sid) if keep else {"id": None, "created_at": now}
        queue: asyncio.Queue = asyncio.Queue()

        run_id = journal.start(agent, kind, shown, sid) if journal else None
        usage = {"tools": 0, "cost": None}

        async def run() -> None:
            # Runs to the end even if the phone drops the connection: the answer is stored either way.
            parts: list[str] = []
            error = ""
            try:
                async for event in produce():
                    if event["type"] == "usage":       # cost reported by the engine (claude -p), not for the page
                        usage["cost"] = event.get("cost_usd")
                        continue
                    if event["type"] == "delta":
                        parts.append(event["text"])
                    elif event["type"] == "tool":
                        usage["tools"] += 1
                    await queue.put(event)
                text = "".join(parts).strip() or "(pas de réponse)"
                saved = (store.add_message(agent, "assistant", text, sid) if keep
                         else {"id": None, "created_at": datetime.now().isoformat(timespec="seconds")})
                done = {"type": "done", "id": saved["id"], "text": text, "created_at": saved["created_at"]}
                if finish is not None:
                    try:
                        done["result"] = finish(text)
                    except ValueError as exc:
                        done["result_error"] = str(exc)
                await queue.put(done)
            except CoachError as exc:
                log.warning("%s: %s", agent, exc)
                error = str(exc)
                await queue.put({"type": "error", "text": str(exc)})
            except Exception as exc:  # noqa: BLE001 - never leak details to the page
                log.exception("%s failed", agent)
                error = f"erreur interne ({type(exc).__name__})"
                await queue.put({"type": "error", "text": "erreur interne"})
            finally:
                if journal:
                    journal.end(run_id, not error, error, usage["tools"], usage["cost"])

        task = asyncio.create_task(run())
        tasks.add(task)
        task.add_done_callback(tasks.discard)

        async def events():
            yield _sse({"type": "accepted", "id": sent["id"], "created_at": sent["created_at"]})
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield _sse(event)
                if event["type"] in ("done", "error"):
                    return

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------ Life page
    if life is not None:
        app.include_router(life_router(life, user, stream_coach))
        gym_service = GymService(life)
        app.include_router(gym_router(gym_service, user, stream_coach))
        app.include_router(nutrition_router(life, user, stream_coach))
        app.include_router(health_router(life, user, gym_service))
        finance_service = money or FinanceService(life)
        finance_service.joseph.memory = memory
        app.include_router(finance_router(finance_service, user, stream_agent))
        app.include_router(notes_router(life, coach, user, stream_agent, recall))
        app.include_router(watches_router(watch_service, user))
        app.include_router(sport_router(life, user, stream_coach))
        app.include_router(apple_router(life, user))
        app.include_router(agenda_router(agenda_service, user, stream_coach))
        app.include_router(briefing_router(briefing_service, user))
        app.include_router(mail_router(mail_service, user, stream_agent))
        themis = themis or ThemisClient(sessions=StateSessions(life.db))
        themis.memory = memory
        app.include_router(settings_router(agenda_service, user, stream_agent, stream_coach, themis))

        # The QG: who Athéna can give a task to. An agent with a chat of its own = one line here.
        def day_session(name: str) -> str:
            return session_id().replace("eterland-web-", f"{name}-")

        def today() -> str:
            return current_day(life.now()).isoformat()

        runners = {
            "athena": athena_runner(coach, lambda: day_session("athena"), memory),
            "coach": lambda text: (session_id(), coach.stream(recall("coach", text, session_id()), session_id())),
            "mnemosyne": lambda text: (f"mnemosyne-{today()}", coach.stream(
                mnemosyne_prompt(life, recall("mnemosyne", text, f"mnemosyne-{today()}")), f"mnemosyne-{today()}")),
            "iris": lambda text: (f"iris-{life.now().date()}", mail_service.chat(text)),
            "joseph": lambda text: (f"joseph-{finance_service.today()}", finance_service.chat(text)),
        }
        if themis.available:
            runners["themis"] = lambda text: (f"themis-{today()}", themis.stream(text, today()))
        if studio is not None:
            runners["calliope"] = lambda text: (day_session("calliope"), studio.chat(recall("calliope", text, day_session("calliope"))))
        qg = QGService(memory.store, store, runners, journal, refuse, push)
        app.include_router(qg_router(qg, user, monitor))
    if monitor is not None:
        app.include_router(system_router(monitor, user))

    if studio is not None:
        app.include_router(atelier_router(studio, user))
        app.include_router(pauses_router(studio, user))

    # ------------------------------------------------------------------ push
    def need_push() -> Push:
        if push is None:
            raise HTTPException(503, "notifications non configurées")
        return push

    @app.get("/api/push/key", dependencies=[Depends(user)])
    def push_key():
        return {"key": need_push().public_key}

    @app.post("/api/push/subscribe", dependencies=[Depends(user)])
    def push_subscribe(body: SubscriptionBody, request: Request):
        if body.keys is None:
            raise HTTPException(422, "clés manquantes")
        try:
            need_push().subscribe(body.endpoint, body.keys.p256dh, body.keys.auth,
                                  request.headers.get("user-agent", ""))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @app.post("/api/push/unsubscribe", dependencies=[Depends(user)])
    def push_unsubscribe(body: SubscriptionBody):
        need_push().unsubscribe(body.endpoint)
        return {"ok": True}

    @app.post("/api/push/test", dependencies=[Depends(user)])
    async def push_test():
        sent = await asyncio.to_thread(need_push().notify, "Eterland", "Les notifications marchent ✅", "/#coach",
                                       "test")
        return {"sent": sent}

    # ------------------------------------------------------------------ PWA
    @app.get("/{path:path}", include_in_schema=False)
    def static(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        if not dist.exists():
            return JSONResponse({"detail": "front non construit (bun run build dans app/)"}, status_code=503)
        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist.resolve()):
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") \
                else {"Cache-Control": "no-cache"}
            if path == "sw.js":
                headers["Service-Worker-Allowed"] = "/"
            return FileResponse(target, headers=headers)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
