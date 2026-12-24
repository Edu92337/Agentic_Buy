"""Agentic Buy api (127.0.0.1:8000). See docs/MVP.md §4 for the route contract."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from webauthn import generate_authentication_options, options_to_json
from webauthn.helpers.structs import PublicKeyCredentialDescriptor, UserVerificationRequirement

from agent import llm_capture
from agent.llm import offers_summary
from agent.orchestrator import Agent, SessionState
from api import repo, vault_client
from api.auth_routes import router as auth_router
from api.security import ApiError, Principal, SecurityMiddleware, current, error_response, require_step_up
from common.events import CanaryTripped, EventSink
from common.logs import setup_logging
from common.settings import get_settings
from common.svcclient import ServiceError
from db.pool import DatabaseUnavailable

log = setup_logging("api")
_agent: Agent | None = None
_tasks: set[asyncio.Task[None]] = set()


def agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = Agent()
    return _agent


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    log.info("api starting (env=%s, llm=%s, capture=%s)", s.env, s.llm_mode, s.capture_enabled)
    if not s.canary:
        log.warning("AB_CANARY not set: run `python -m scripts.gen_secrets`")
    if s.real_sources:
        task = asyncio.create_task(agent().check_sources())  # robots.txt / AI opt-out, once per start
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    yield
    if _agent is not None:
        await _agent.browsers.shutdown()


app = FastAPI(title="Agentic Buy API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SecurityMiddleware)
app.include_router(auth_router)


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()})[:10]
    return error_response(422, "invalid_request", "Dados inválidos: " + ", ".join(f for f in fields if f))


@app.exception_handler(StarletteHTTPException)
async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return error_response(exc.status_code, "not_found" if exc.status_code == 404 else "http_error",
                          "Rota não encontrada." if exc.status_code == 404 else "Erro na requisição.")


@app.exception_handler(DatabaseUnavailable)
async def _nodb(_: Request, exc: DatabaseUnavailable) -> JSONResponse:
    return error_response(503, "db_unavailable", "Banco de dados indisponível.")


@app.exception_handler(ServiceError)
async def _svc(_: Request, exc: ServiceError) -> JSONResponse:
    log.warning("internal service error %s %s", exc.status, exc.code)
    return error_response(502, "service_unavailable", "Serviço interno indisponível.")


@app.exception_handler(Exception)
async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled %s", type(exc).__name__)
    return error_response(500, "internal_error", "Erro interno.")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MessageIn(_Strict):
    text: str = Field(min_length=1, max_length=2000)


class SelectIn(_Strict):
    product_id: str = Field(pattern=r"^p_[A-Za-z0-9]{6,32}$")


class AssertionIn(_Strict):
    assertion: dict[str, Any]


class AddressIn(_Strict):
    label: str = Field(min_length=1, max_length=40)
    recipient: str = Field(min_length=2, max_length=80)
    street: str = Field(min_length=2, max_length=120)
    number: str = Field(min_length=1, max_length=10)
    complement: str = Field(default="", max_length=60)
    district: str = Field(default="", max_length=60)
    city: str = Field(min_length=2, max_length=60)
    state: str = Field(pattern=r"^[A-Z]{2}$")
    postal_code: str = Field(pattern=r"^\d{5}-?\d{3}$")
    cpf: str = Field(default="", pattern=r"^(\d{3}\.?\d{3}\.?\d{3}-?\d{2})?$")


class FundingIn(_Strict):
    token: str = Field(pattern=r"^tok_test_[a-z]+$")


class PoliciesIn(_Strict):
    per_purchase_cents: int = Field(ge=0, le=10_000_000)
    daily_cents: int = Field(ge=0, le=10_000_000)
    min_trust_score: int = Field(ge=0, le=100)
    min_domain_age_days: int = Field(ge=0, le=36500)
    max_price_drift_bps: int = Field(ge=0, le=2000)


# ---------------------------------------------------------------- SSE plumbing
def sse(st: SessionState, work: Callable[[EventSink], Awaitable[None]]) -> Response:
    if st.lock.locked():
        return error_response(409, "busy", "O agente ainda está trabalhando nesta sessão.")
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    sink = EventSink(queue.put_nowait, get_settings().canary)

    async def runner() -> None:
        async with st.lock:
            try:
                sink.emit("session", session_id=st.id, phase=st.phase)
                await work(sink)
            except CanaryTripped:
                log.error("canary tripped in session %s", st.id)
                with contextlib.suppress(Exception):
                    await agent().close_session(st)
                agent().sessions.pop(st.id, None)
            except DatabaseUnavailable:
                sink.emit("error", message="Banco de dados indisponível.")
            except Exception as exc:
                log.error("agent turn failed: %s", type(exc).__name__)
                log.debug("agent turn failure detail", exc_info=True)
                with contextlib.suppress(Exception):
                    sink.emit("error", message="Erro interno no agente.")
            finally:
                with contextlib.suppress(Exception):
                    sink.emit("done")
                queue.put_nowait(None)

    task = asyncio.create_task(runner())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)

    async def stream() -> AsyncIterator[bytes]:
        while True:
            ev = await queue.get()
            if ev is None:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def _session(p: Principal, sid: str) -> SessionState:
    st = agent().get_session(p.user_id, sid)
    if st is None or not repo.chat_session_exists(p.user_id, sid):
        raise ApiError(404, "session_not_found", "Sessão de chat não encontrada.")
    if st.ended:
        raise ApiError(409, "session_ended", "Esta sessão terminou. Inicie uma nova conversa.")
    return st


def _session_for_intent(p: Principal, intent_id: str) -> SessionState:
    row = repo.get_intent(p.user_id, intent_id)
    if row is None:
        raise ApiError(404, "intent_not_found", "Aprovação não encontrada.")
    return _session(p, str(row["session_id"]))


# ---------------------------------------------------------------- routes
@app.get("/healthz")
def healthz() -> dict[str, Any]:
    s = get_settings()
    return {"status": "ok", "env": s.env, "llm": s.llm_mode, "db": repo.db().ping()}


@app.get("/me")
def me(request: Request) -> dict[str, Any]:
    p = current(request)
    user = repo.get_user(p.user_id)
    if user is None:
        raise ApiError(401, "unauthenticated", "Sessão inválida.")
    return {**user, "stepped_up": p.stepped_up()}


@app.post("/chat/sessions")
async def create_chat(request: Request) -> dict[str, str]:
    p = current(request)
    st = agent().new_session(p.user_id)
    repo.create_chat_session(p.user_id, st.id)
    return {"session_id": st.id}


@app.post("/chat/sessions/{sid}/messages")
async def chat_message(sid: str, body: MessageIn, request: Request) -> Response:
    p = current(request)
    st = _session(p, sid)
    a = agent()

    async def work(sink: EventSink) -> None:
        await a.safe_run(st, sink, a.user_kickoff(st, body.text))

    return sse(st, work)


@app.post("/chat/sessions/{sid}/select")
async def chat_select(sid: str, body: SelectIn, request: Request) -> Response:
    p = current(request)
    st = _session(p, sid)
    a = agent()

    async def work(sink: EventSink) -> None:
        kickoff = a.select(st, sink, body.product_id)
        if kickoff:
            sink.emit("session", session_id=st.id, phase=st.phase)
            await a.safe_run(st, sink, kickoff)

    return sse(st, work)


@app.post("/chat/sessions/{sid}/offers")
async def chat_offers(sid: str, body: SelectIn, request: Request) -> Response:
    """UI action "comparar ofertas": deterministic, no LLM turn (the same function backs the compare_offers tool)."""
    p = current(request)
    st = _session(p, sid)
    a = agent()

    async def work(sink: EventSink) -> None:
        res = await a.compare_offers(st, sink, body.product_id)
        if res is not None:
            sink.emit("message", text=offers_summary(res))

    return sse(st, work)


@app.post("/approvals/{intent_id}/options")
def approval_options(intent_id: str, request: Request) -> JSONResponse:
    p = current(request)
    row = repo.get_intent(p.user_id, intent_id)
    if row is None or row["status"] != "pending":
        raise ApiError(404, "intent_not_found", "Aprovação não encontrada ou já usada.")
    creds = repo.list_credentials(p.user_id)
    if not creds:
        raise ApiError(409, "passkey_required", "Cadastre uma passkey para aprovar compras.")
    options = generate_authentication_options(
        rp_id=get_settings().rp_id, challenge=bytes.fromhex(str(row["intent_hash"])),
        allow_credentials=[PublicKeyCredentialDescriptor(id=bytes(c["id"])) for c in creds],
        user_verification=UserVerificationRequirement.REQUIRED, timeout=120_000)
    return JSONResponse(json.loads(options_to_json(options)))


@app.post("/approvals/{intent_id}/verify")
async def approval_verify(intent_id: str, body: AssertionIn, request: Request) -> Response:
    p = current(request)
    st = _session_for_intent(p, intent_id)
    a = agent()

    async def work(sink: EventSink) -> None:
        if await a.approve(st, sink, intent_id, body.assertion):
            await a.safe_run(st, sink, a.pay_kickoff(st))

    return sse(st, work)


@app.post("/approvals/{intent_id}/reject")
async def approval_reject(intent_id: str, request: Request) -> Response:
    p = current(request)
    st = _session_for_intent(p, intent_id)
    a = agent()

    async def work(sink: EventSink) -> None:
        a.reject(st, sink, intent_id)

    return sse(st, work)


@app.get("/orders")
def orders(request: Request) -> dict[str, Any]:
    return {"orders": repo.list_orders(current(request).user_id)}


@app.get("/audit")
def audit(request: Request) -> dict[str, Any]:
    p = current(request)
    events = repo.list_audit(p.user_id)
    return {"events": events, "chain_valid": repo.verify_chain(p.user_id, events),
            "algorithm": "hash = SHA-256(prev_hash || canonical_json({user_id, ts, type, payload}))",
            "genesis": "0" * 64}


@app.get("/vault/summary")
async def vault_summary(request: Request) -> dict[str, Any]:
    p = current(request)
    return await vault_client.summary(p.user_id)


@app.post("/vault/addresses")
async def vault_address(body: AddressIn, request: Request) -> dict[str, Any]:
    p = current(request)
    res = await vault_client.put_address(p.user_id, body.model_dump())
    repo.audit(p.user_id, "address_saved", {"ref": res["ref"], "label": res["label"]})
    return res


@app.post("/vault/funding")
async def vault_funding(body: FundingIn, request: Request) -> dict[str, Any]:
    p = current(request)
    try:
        res = await vault_client.put_funding(p.user_id, body.token)
    except ServiceError as exc:
        raise ApiError(400, "funding_rejected", "Token de cartão de teste não reconhecido pelo emissor.") from exc
    repo.audit(p.user_id, "funding_saved", {"ref": res["ref"], "network": res["network"], "last4": res["last4"]})
    return res


@app.get("/policies")
def get_policies(request: Request) -> dict[str, Any]:
    return repo.get_policies(current(request).user_id)


@app.put("/policies")
def put_policies(body: PoliciesIn, request: Request) -> dict[str, Any]:
    p = current(request)
    require_step_up(p)
    repo.put_policies(p.user_id, body.model_dump())
    repo.audit(p.user_id, "policies_updated", body.model_dump())
    return repo.get_policies(p.user_id)


@app.get("/memory")
def memory(request: Request) -> dict[str, Any]:
    return {"items": repo.list_memory(current(request).user_id)}


@app.delete("/memory/{mem_id}")
def delete_memory(mem_id: str, request: Request) -> dict[str, Any]:
    p = current(request)
    if not repo.delete_memory(p.user_id, mem_id[:40]):
        raise ApiError(404, "not_found", "Item não encontrado.")
    repo.audit(p.user_id, "memory_deleted", {"memory_id": mem_id[:40]})
    return {"ok": True}


@app.get("/frames/{frame}")
def frame(frame: str, request: Request) -> Response:
    p = current(request)
    if not frame.endswith(".png"):
        raise ApiError(404, "not_found", "Frame não encontrado.")
    png = agent().frames.get(frame[:-4], p.user_id)
    if png is None:
        raise ApiError(404, "not_found", "Frame não encontrado.")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


# ---------------------------------------------------------------- test hook (never in prod)
@app.get("/_test/llm-captures")
def test_captures() -> Any:
    if not llm_capture.enabled():
        raise ApiError(404, "not_found", "Rota não encontrada.")
    return {"captures": llm_capture.snapshot()}


@app.delete("/_test/llm-captures")
def test_captures_clear() -> Any:
    if not llm_capture.enabled():
        raise ApiError(404, "not_found", "Rota não encontrada.")
    llm_capture.clear()
    return {"ok": True}


logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
