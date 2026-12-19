"""Read-only knowledge lookup through an existing DYCLAW/DSH session."""

import asyncio
from dataclasses import dataclass, field
import os
from pathlib import Path
import ssl
from threading import Lock
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx


class DyclawError(Exception):
    pass


class DyclawBusy(DyclawError):
    pass


@dataclass(frozen=True)
class DyclawSettings:
    url: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    session_id: str = field(repr=False)
    ca_cert: Path | None = None
    timeout_seconds: int = 25

    @classmethod
    def from_agent_config(cls, config, data_dir: Path):
        if not isinstance(config, dict):
            raise ValueError("Invalid DYCLAW settings")

        def required_text(key):
            value = config.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Missing or invalid DYCLAW {key}")
            return value

        url = _https_origin(required_text("url"))
        allowed = os.environ.get("XIAOZHI_DYCLAW_ALLOWED_ORIGINS", "").split(",")
        if url not in {_https_origin(entry) for entry in allowed if entry.strip()}:
            raise ValueError("DYCLAW URL is not approved")

        ca_cert = os.environ.get("XIAOZHI_DYCLAW_CA_CERT", "").strip()
        return cls(
            url=url,
            username=required_text("username").strip(),
            password=required_text("password"),
            session_id=str(UUID(required_text("knowledge_session_id").strip())),
            ca_cert=(data_dir / ca_cert) if ca_cert else None,
        )


def _https_origin(value):
    url = value.strip()
    parsed = urlsplit(url)
    if (
        not url.startswith("https://")
        or not parsed.hostname
        or parsed.username is not None
        or any(char in url for char in "?#\\%")
        or any(char.isspace() or ord(char) < 32 for char in url)
        or parsed.path not in ("", "/")
        or parsed.netloc.endswith(":")
        or (parsed.port is not None and parsed.port == 0)
    ):
        raise ValueError("DYCLAW URL must be an HTTPS origin")
    return url.removesuffix("/")


class _Reply:
    def __init__(self, cursor, request_id):
        self.cursor = cursor
        self.request_id = request_id
        self.active_turn = None
        self.answer_turn = None
        self.text = ""

    def read(self, records):
        for record in records:
            event = record["event"]
            if event["seq"] <= self.cursor:
                continue
            self.cursor = event["seq"]
            kind, data = event["type"], event["data"]
            if kind == "turn/start":
                self.active_turn = data["turn"]
            elif kind == "user/message" and (data.get("source") or {}).get("rpcId") == self.request_id:
                self.answer_turn = self.active_turn
            elif self.answer_turn is not None and data.get("turn") == self.answer_turn:
                if kind == "assistant/message":
                    content = data.get("message", data).get("content", [])
                    text = "".join(
                        part["text"] for part in content
                        if part.get("type") == "text" and isinstance(part.get("text"), str)
                    ).strip()
                    self.text = text or self.text
                elif kind == "turn/end":
                    if not self.text:
                        raise DyclawError("DYCLAW returned no answer text")
                    return self.text
            if kind == "turn/end":
                self.active_turn = None
        return None


class DyclawClient:
    def __init__(self, http):
        self.http = http

    async def post(self, path, body):
        response = await self.http.post(path, json=body)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise DyclawError("Invalid DYCLAW response")
        return data

    async def login(self, username, password):
        data = await self.post("/api/login", {"username": username, "password": password})
        if data.get("error") or not self.http.cookies:
            raise DyclawError("DYCLAW login failed")

    async def session(self, action, request):
        method = f"session/{action}"
        rpc_id = str(uuid4())
        data = await self.post(f"/api/{method}", {
            "type": "client-request",
            "rpcId": rpc_id,
            "method": method,
            "payload": {"args": {"request": request}},
        })
        if data.get("type") != "server-response" or data.get("rpcId") != rpc_id:
            raise DyclawError("DYCLAW RPC response did not match the request")
        result = data["result"]
        if result.get("ok") is not True:
            raise DyclawError(f"DYCLAW session/{action} failed")
        return result["value"]

    async def ask(self, session_id, question):
        page_request = {
            "address": {"kind": "session", "sessionId": session_id},
            "maxMessages": 30,
        }
        page = await self.session("page", page_request)
        for record in reversed(page["records"]):
            kind = record["event"]["type"]
            if kind == "turn/start":
                raise DyclawBusy("DYCLAW session is busy")
            if kind == "turn/end":
                break

        request_id = str(uuid4())
        reply = _Reply(page["cursor"], request_id)
        receipt = await self.session("prompt", {
            "sessionId": session_id,
            "requestId": request_id,
            "mode": "queue",
            "content": [{"type": "text", "text": question}],
        })
        if receipt.get("accepted") is not True:
            raise DyclawError("DYCLAW did not accept the question")
        while True:
            page = await self.session("page", page_request)
            answer = reply.read(page["records"])
            if answer is not None:
                return answer
            await asyncio.sleep(1)


_knowledge_lock = Lock()
_active_sessions = set()


async def query_knowledge(settings: DyclawSettings, question: str, timeout: int) -> str:
    session = (str(httpx.URL(settings.url)), settings.session_id)
    with _knowledge_lock:
        if session in _active_sessions:
            raise DyclawBusy("DYCLAW session is busy")
        _active_sessions.add(session)

    async def run():
        tls = ssl.create_default_context()
        if settings.ca_cert is not None:
            tls.load_verify_locations(cafile=str(settings.ca_cert))
        async with httpx.AsyncClient(
            base_url=settings.url,
            headers={"Origin": settings.url, "Referer": settings.url + "/", "Accept": "application/json"},
            verify=tls,
            timeout=10.0,
            trust_env=False,
            follow_redirects=False,
        ) as http:
            client = DyclawClient(http)
            await client.login(settings.username, settings.password)
            return await client.ask(settings.session_id, question)

    try:
        return await asyncio.wait_for(run(), timeout=timeout)
    finally:
        with _knowledge_lock:
            _active_sessions.remove(session)
