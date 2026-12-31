"""HTTP adapter for the broker service.

The adapter is a thin translation layer: JSON in, broker calls, JSON
out, with broker errors mapped onto status codes. All tenant and
cursor decisions stay inside the broker modules so the HTTP surface
can never widen what the in process API allows.
"""

from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from broker.broker import Broker
from broker.config import BrokerConfig
from broker.errors import BrokerError, ValidationError, error_body, status_for

MAX_BODY_BYTES = 262144


def _require(body: dict[str, Any], name: str) -> Any:
    """Return one required JSON field or raise a validation error."""
    if name not in body:
        raise ValidationError("missing field: " + name)
    return body[name]


def dispatch(broker: Broker, method: str, path: str,
             query: dict[str, list[str]],
             body: dict[str, Any]) -> tuple[int, dict[str, object]]:
    """Route one request onto the broker and return status plus body."""
    if method == "GET" and path == "/health":
        health = broker.health()
        return (200 if health["ok"] else 503), health
    if method == "GET" and path == "/snapshot":
        return 200, broker.snapshot()
    if method == "GET" and path == "/topics":
        return 200, {"items": broker.registry.summary()}
    if method == "GET" and path == "/fetch":
        tenant = (query.get("tenant") or [""])[0]
        pattern = (query.get("pattern") or [""])[0]
        if not tenant or not pattern:
            raise ValidationError("tenant and pattern query values are required")
        fetched = broker.fetch(tenant, pattern)
        return 200, {"items": [message.to_dict() for message in fetched]}
    if method == "GET" and path == "/dead-letters":
        items = broker.delivery.dead_letters()
        return 200, {"items": [message.to_dict() for message in items]}
    if method == "GET" and path == "/metrics":
        return 200, broker.metrics.snapshot()
    if method == "GET" and path == "/audit":
        return 200, {"items": broker.audit_trail.export(),
                     "offset_attempts": broker.offsets.audit}
    if method == "POST" and path == "/publish":
        message = broker.publish(
            _require(body, "topic"), _require(body, "payload"),
            body.get("headers"))
        return 201, message.to_dict()
    if method == "POST" and path == "/subscriptions":
        created = broker.register_subscription(
            str(_require(body, "tenant")), str(_require(body, "pattern")),
            str(_require(body, "group")))
        return 201, created
    if method == "POST" and path == "/groups":
        group = str(_require(body, "group"))
        tenant = str(_require(body, "tenant"))
        broker.register_group(group, tenant, str(_require(body, "secret")))
        return 201, {"group": group, "tenant": tenant, "offset": 0}
    if method == "POST" and path == "/commit":
        cursor = broker.commit_offset(
            str(_require(body, "group")), str(_require(body, "tenant")),
            _require(body, "offset"), body.get("signature"))
        return 200, {"group": body["group"], "offset": cursor}
    if method == "POST" and path == "/ack":
        seq = int(_require(body, "seq"))
        broker.ack(seq)
        return 200, {"seq": seq, "acknowledged": True}
    if method == "POST" and path == "/nack":
        seq = int(_require(body, "seq"))
        dead = broker.nack(seq)
        return 200, {"seq": seq, "dead_lettered": dead}
    return 404, {"error": "not_found", "message": "unknown route " + path}


def make_handler(broker: Broker) -> type[BaseHTTPRequestHandler]:
    """Build a request handler class bound to one broker instance."""

    class BrokerHandler(BaseHTTPRequestHandler):
        """JSON request handler with bounded bodies and quiet logging."""

        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: object) -> None:
            """Keep container logs free of per request noise."""

        def _send(self, status: int, payload: dict[str, object]) -> None:
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _handle(self, method: str) -> None:
            started = time.perf_counter()
            parsed = urlparse(self.path)
            body: dict[str, Any] = {}
            try:
                length = int(self.headers.get("content-length") or 0)
                if length > MAX_BODY_BYTES:
                    raise ValidationError("request body too large")
                if length:
                    decoded = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(decoded, dict):
                        raise ValidationError("request body must be an object")
                    body = decoded
                status, payload = dispatch(
                    broker, method, parsed.path, parse_qs(parsed.query), body)
            except BrokerError as error:
                status, payload = error.status, error_body(error)
            except (PermissionError, KeyError, ValueError) as error:
                status = status_for(error)
                payload = {"error": type(error).__name__, "message": str(error)}
            except Exception as error:  # pragma: no cover - defensive guard
                status = 500
                payload = {"error": "internal", "message": str(error)}
            broker.metrics.observe_latency((time.perf_counter() - started) * 1000)
            broker.metrics.increment("http_requests")
            self._send(status, payload)

        def do_GET(self) -> None:
            """Serve one GET request through the dispatcher."""
            self._handle("GET")

        def do_POST(self) -> None:
            """Serve one POST request through the dispatcher."""
            self._handle("POST")

    return BrokerHandler


def serve(config: BrokerConfig | None = None) -> None:
    """Run the broker HTTP service until interrupted."""
    settings = (config or BrokerConfig.from_env()).validate()
    broker = Broker(config=settings)
    server = ThreadingHTTPServer((settings.host, settings.port), make_handler(broker))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
