"""Validate JSON-compatible requests and responses at the provider boundary."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Protocol

from jsonschema import Draft202012Validator, FormatChecker


def read_json(name):
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


CONTRACT = read_json("contract.json")
PAGES = read_json("pages.json")
VERSION = CONTRACT["version"]
CHECKER = FormatChecker()


class Transport(Protocol):
    def __call__(self, request: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class ServiceError(Exception):
    code: str
    message_key: str
    message_args: dict
    retryable: bool = False


def validate(schema, value):
    error = next(Draft202012Validator(schema, format_checker=CHECKER).iter_errors(value), None)
    if error is not None:
        # Schema diagnostics may contain password or verification values.
        path = ".".join(map(str, error.absolute_path)) or "root"
        raise ServiceError("contract_error", "error.contract", {"field": path})


def success(data):
    return {"ok": True, "data": data}


def failure(code, message_key, message_args=None, retryable=False):
    return {"ok": False, "error": {
        "code": code, "message_key": message_key, "message_args": message_args or {},
        "retryable": retryable,
    }}


def receipt(item_id=None, *, status="completed", message_key="result.completed", **options):
    return {
        "id": item_id, "status": status, "message_key": message_key, "message_args": {},
        "challenge_id": None, "challenge_kind": None, "challenge_image": None, "masked_destination": None,
        "link": None, "job_id": None, **options,
    }


class Gateway:
    def __init__(self, transport: Transport):
        self.transport = transport

    def call(self, operation, params, *, locale="en", active_account_id=None):
        spec = CONTRACT["operations"].get(operation)
        if spec is None:
            raise ServiceError("unknown_operation", "error.unknown_operation", {"operation": operation})
        context = {"locale": locale, "active_account_id": active_account_id}
        validate(CONTRACT["context"], context)
        validate(spec["request"], params)
        request = {"version": VERSION, "operation": operation, "context": context, "params": params}
        try:
            response = self.transport(request)
        except ServiceError:
            raise
        except Exception:
            raise ServiceError("unavailable", "error.unavailable", {}, True) from None
        if isinstance(response, dict) and response.get("ok") is True and set(response) == {"ok", "data"}:
            validate(spec["response"], response["data"])
            return response["data"]
        if isinstance(response, dict) and response.get("ok") is False and set(response) == {"ok", "error"}:
            validate(CONTRACT["error"], response["error"])
            raise ServiceError(**response["error"])
        raise ServiceError("contract_error", "error.contract", {"field": "response"})


class OperationRouter:
    """Dispatch stable operation names to private host callables."""

    def __init__(self, handlers):
        self.handlers = dict(handlers)

    def __call__(self, request):
        operation = request["operation"]
        handler = self.handlers.get(operation)
        if handler is None:
            return failure("not_configured", "error.not_configured", {"operation": operation})
        return handler(request["params"], request["context"])
