import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Final

PROTOCOL: Final = "tool-roundtrip-v1"
RESPONSES: Final = "responses-tool-roundtrip-v1"
MAX_RESPONSE: Final = 1024 * 1024


@dataclass(frozen=True, slots=True)
class ProbeOptions:
    api_key: str = ""
    protocol: str = PROTOCOL


class ProbeError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProbeError("The model endpoint redirected; configure its final address explicitly.")


def probe(endpoint: str, model: str, options: ProbeOptions = ProbeOptions()) -> str:
    parsed = urllib.parse.urlsplit(endpoint)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
        raise ProbeError("Use an HTTP(S) model endpoint without credentials, query or fragment.")
    if not model or len(model) > 80 or any(c.isspace() for c in model):
        raise ProbeError("Choose a configured model alias.")
    base = endpoint.rstrip("/")
    opener = urllib.request.build_opener(NoRedirect)

    def request(route: str, document=None):
        headers = {"Content-Type": "application/json"}
        if options.api_key:
            headers["Authorization"] = "Bearer " + options.api_key
        data = json.dumps(document).encode() if document is not None else None
        req = urllib.request.Request(base + route, data=data, headers=headers)
        try:
            with opener.open(req, timeout=30) as response:
                body = response.read(MAX_RESPONSE + 1)
            if len(body) > MAX_RESPONSE:
                raise ProbeError("The model endpoint returned an oversized response.")
            return json.loads(body)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            raise ProbeError("The model endpoint did not answer successfully; check its address, authorization and logs.") from error

    try:
        available = request("/models")
        if model not in [entry.get("id") for entry in available["data"]]:
            raise ProbeError("The requested model is absent from the endpoint's model list.")
        nonce = secrets.token_hex(12)
        messages = [{"role": "user", "content": "Call fleet_probe, then return only its nonce. Use nonce " + nonce}]
        tools = [{"type": "function", "function": {"name": "fleet_probe", "description": "Echo a test nonce; no external effects.",
                  "parameters": {"type": "object", "properties": {"nonce": {"type": "string", "const": nonce}},
                                 "required": ["nonce"], "additionalProperties": False}}}]
        if options.protocol == RESPONSES:
            first = request("/responses", {"model": model, "input": messages, "tools": [{"type": "function", **tools[0]["function"]}],
                            "tool_choice": {"type": "function", "name": "fleet_probe"}, "store": False})
            calls = [item for item in first["output"] if item.get("type") == "function_call"]
            if (len(calls) != 1 or not calls[0].get("call_id") or calls[0].get("name") != "fleet_probe"
                    or json.loads(calls[0]["arguments"]) != {"nonce": nonce}):
                raise ProbeError("The model did not return the requested Responses tool call.")
            continuation = messages + first["output"] + [{"type": "function_call_output", "call_id": calls[0]["call_id"],
                                                          "output": json.dumps({"nonce": nonce})}]
            final = request("/responses", {"model": model, "input": continuation, "store": False})
            content = "".join(part.get("text", "") for item in final["output"] if item.get("type") == "message"
                              for part in item.get("content", []) if part.get("type") == "output_text")
            if content.strip() != nonce:
                raise ProbeError("The model did not consume the Responses tool result correctly.")
            return RESPONSES
        if options.protocol != PROTOCOL:
            raise ProbeError("Unsupported model probe protocol.")
        first = request("/chat/completions", {"model": model, "messages": messages, "tools": tools,
                        "tool_choice": {"type": "function", "function": {"name": "fleet_probe"}}, "max_tokens": 256})
        message = first["choices"][0]["message"]
        calls = message.get("tool_calls", [])
        if (len(calls) != 1 or calls[0].get("type") != "function" or not calls[0].get("id")
                or calls[0]["function"]["name"] != "fleet_probe"
                or json.loads(calls[0]["function"]["arguments"]) != {"nonce": nonce}):
            raise ProbeError("The model did not return the requested structured tool call.")
        messages.extend([{"role": "assistant", "content": message.get("content"), "tool_calls": calls},
                         {"role": "tool", "tool_call_id": calls[0]["id"], "content": json.dumps({"nonce": nonce})}])
        final = request("/chat/completions", {"model": model, "messages": messages, "max_tokens": 256})
        if final["choices"][0]["message"].get("content", "").strip() != nonce:
            raise ProbeError("The model did not consume the tool result correctly.")
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as error:
        raise ProbeError("The model returned an invalid tool protocol response.") from error
    return PROTOCOL


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read(4096))
        protocol = probe(payload["endpoint"], payload["model"],
                         ProbeOptions(payload["api_key"], payload.get("protocol", PROTOCOL)))
        print(json.dumps({"ok": True, "protocol": protocol}))
        return 0
    except (ProbeError, ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, ProbeError) else "Invalid model probe request."
        print(json.dumps({"ok": False, "error": message}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
