"""SpectraDeck MCP server over stdio. Requires Python 3.9+ only."""
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from uuid import uuid4


STRING = {"type": "string", "minLength": 1}
BOOL = {"type": "boolean"}


def tool(name, description, action, fields=None, required=(), upload=None, **options):
    return ({"name": name, "description": description,
             "inputSchema": {"type": "object", "properties": fields or {},
                             "required": list(required), "additionalProperties": False},
             "annotations": {"readOnlyHint": options.get("read_only", False),
                             "destructiveHint": options.get("destructive", False),
                             "openWorldHint": False}}, action, upload)


TOOLS = dict((entry[0]["name"], entry) for entry in (
    tool("host_capabilities", "Read the running desktop client’s development API contract.", None, read_only=True),
    tool("device_status", "Read the connected device and its screen details.", "device.status", read_only=True),
    tool("device_probe", "Probe for a device and retain its connection.", "device.probe"),
    tool("style_list", "Read the device screen style catalog.", "style.list", read_only=True),
    tool("style_upload", "Validate and upload a local Python screen style.", "style.upload",
         {"path": STRING, "overwrite": BOOL}, ("path",), ("style", (".py",)), destructive=True),
    tool("style_select", "Apply an installed screen style by name.", "settings.save", {"name": STRING}, ("name",)),
    tool("plugin_import", "Import a local ZIP data plugin into SpectraDeck.", "data.import",
         {"path": STRING, "overwrite": BOOL}, ("path",), ("data", (".zip",)), destructive=True),
    tool("plugin_enable", "Enable an installed data plugin.", "data.activate", {"name": STRING}, ("name",)),
    tool("plugin_sync_style", "Synchronize an installed plugin's screen style to the device.", "data.syncStyle",
         {"name": STRING, "overwrite": BOOL}, ("name",), destructive=True),
    tool("firmware_select", "Upload and validate a local merged SDK firmware image. Does not flash.", "device.sdk.select",
         {"path": STRING}, ("path",), ("sdk", (".bin",))),
    tool("firmware_ports", "Read available SDK firmware serial ports.", "device.sdk.ports", read_only=True),
    tool("firmware_flash", "Start flashing the selected SDK image. Confirm the image and target with the operator first.",
         "device.sdk.flash", {"port": STRING, "force": BOOL, "confirmed": {"type": "boolean", "const": True}},
         ("port", "confirmed"), destructive=True),
    tool("firmware_status", "Read SDK firmware flashing progress and result.", "device.sdk.status", read_only=True),
))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SpectraDeck:
    def __init__(self):
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, body, content_type):
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        settings = Path(os.environ.get("SPECTRADECK_SETTINGS") or root / "PicoMonitor/settings.json")
        try:
            config = json.loads(settings.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise RuntimeError("Cannot read SpectraDeck settings. Start the app and enable HTTP management.") from exc
        auth = config.get("http_auth")
        if not auth:
            raise RuntimeError("Enable HTTP management in SpectraDeck first.")
        port = int(config.get("http_port") or 9876)
        req = Request(f"http://127.0.0.1:{port}{path}", data=body, headers={
            "Authorization": "Bearer " + auth, "Content-Type": content_type,
        })
        try:
            with self.opener.open(req, timeout=100) as response:
                result = json.load(response)
        except HTTPError as exc:
            raise RuntimeError(f"SpectraDeck returned HTTP {exc.code}.") from exc
        except OSError as exc:
            raise RuntimeError("Cannot reach SpectraDeck. Check that the app and HTTP management are running.") from exc
        if path == "/api/agent/capabilities":
            return result
        if not result.get("ok"):
            raise RuntimeError(result.get("message") or "SpectraDeck rejected the operation.")
        return result.get("data")

    def upload(self, kind, suffixes, filename):
        path = Path(filename).expanduser()
        if path.suffix.lower() not in suffixes or not path.is_file():
            raise ValueError(f"Select an existing local {' or '.join(suffixes)} file.")
        limit = {"style": 20, "data": 50, "sdk": 100}[kind] * 1024 * 1024
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("File exceeds the SpectraDeck upload limit.")
        boundary = uuid4().hex
        header = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; '
                  f'filename="spectradeck{path.suffix.lower()}"\r\n'
                  'Content-Type: application/octet-stream\r\n\r\n')
        envelope = header.encode() + data + f"\r\n--{boundary}--\r\n".encode()
        return self.request("/api/uploads/" + kind, envelope, "multipart/form-data; boundary=" + boundary)["uploadId"]

    def call(self, name, arguments):
        if name not in TOOLS:
            raise ValueError("Unknown tool.")
        spec, action, upload = TOOLS[name]
        schema = spec["inputSchema"]
        fields = schema["properties"]
        if not isinstance(arguments, dict) or set(arguments) - fields.keys() or set(schema["required"]) - arguments.keys():
            raise ValueError("Missing required arguments or unexpected arguments.")
        for key, value in arguments.items():
            field = fields[key]
            valid = isinstance(value, str) and bool(value.strip()) if field["type"] == "string" else type(value) is bool
            if not valid or ("const" in field and value is not field["const"]):
                raise ValueError(f"Invalid argument: {key}.")
        if name == "host_capabilities":
            return self.request("/api/agent/capabilities", None, "application/json")
        payload = dict(arguments)
        if upload:
            payload["uploadId"] = self.upload(*upload, payload.pop("path"))
        if name == "firmware_flash":
            payload.pop("confirmed")
            if not payload.get("force"):
                current = self.call("device_status", {})
                if not current.get("connected") or current.get("address", "").casefold() != payload["port"].casefold():
                    raise ValueError("The current managed USB connection does not match the requested port.")
        if name == "style_select":
            payload = {"settings": {"lcd_style": payload["name"]}}
        return self.request("/api/invoke", json.dumps({"action": action, "payload": payload}).encode(), "application/json")


def handle(message, bridge):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    response = {"jsonrpc": "2.0", "id": message["id"]}
    method = message["method"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        response["error"] = {"code": -32602, "message": "Invalid params"}
        return response
    if method == "initialize":
        version = params.get("protocolVersion")
        response["result"] = {"protocolVersion": version if version in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25") else "2025-03-26",
                              "capabilities": {"tools": {}}, "serverInfo": {"name": "spectradeck", "version": "1.0.0"}}
    elif method == "ping":
        response["result"] = {}
    elif method == "tools/list":
        response["result"] = {"tools": [entry[0] for entry in TOOLS.values()]}
    elif method == "tools/call":
        try:
            name = params.get("name")
            if not isinstance(name, str):
                raise ValueError("Tool name must be a string.")
            result = bridge.call(name, params.get("arguments", {}))
            response["result"] = {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
        except (RuntimeError, OSError, ValueError, KeyError) as exc:
            response["result"] = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        response["error"] = {"code": -32601, "message": "Method not found"}
    return response


def main():
    bridge = SpectraDeck()
    for line in sys.stdin.buffer:
        try:
            response = handle(json.loads(line), bridge)
        except (UnicodeError, json.JSONDecodeError):
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if response is not None:
            sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
