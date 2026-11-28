from collections import deque
from datetime import datetime
from urllib.parse import urlparse
import asyncio
import hmac
import json
import os
import re
import secrets
import shlex
import subprocess
import threading
import time

from dotenv import load_dotenv
from fastapi import (
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Request,
    Response,
    WebSocket,
)
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

load_dotenv()
LUCIUS_PIN = os.getenv("LUCIUS_PIN")
if not LUCIUS_PIN:
    raise ValueError(
        "CRITICAL: LUCIUS_PIN environment variable is not set. Refusing to start."
    )
# Optional dedicated token for headless/API clients (Zepp OS, webhooks, scripts); falls back to LUCIUS_PIN
LUCIUS_API_TOKEN = os.getenv("LUCIUS_API_TOKEN") or LUCIUS_PIN
ENABLE_DOCS = os.getenv("LUCIUS_ENABLE_DOCS", "").strip().lower() in (
    "1",
    "true",
    "yes",
)

MAX_SESSIONS = 20
ACTIVE_SESSIONS: deque[str] = deque(maxlen=MAX_SESSIONS)
AUTH_LOCK = threading.Lock()
FAILED_ATTEMPTS_BY_IP: dict[str, tuple[int, float]] = {}
MAX_TRACKED_IPS = 256
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

app = FastAPI(
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


def _normalize_host(netloc: str, scheme: str = "") -> str:
    netloc = (netloc or "").strip().lower()
    if scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]
    return netloc


def _expected_hosts(headers) -> set[str]:
    hosts: set[str] = set()
    for header_name in ("host", "x-forwarded-host"):
        raw = headers.get(header_name, "")
        if raw:
            first = raw.split(",")[0].strip().lower()
            hosts.add(first)
            hosts.add(_normalize_host(first, "http"))
            hosts.add(_normalize_host(first, "https"))
    return {h for h in hosts if h}


def is_same_origin(headers, require_origin: bool = False) -> bool:
    """Validate browser Origin/Referer/Sec-Fetch-Site headers against Host to prevent CSRF & CSWSH."""
    expected = _expected_hosts(headers)
    if not expected:
        return not require_origin

    sec_fetch_site = headers.get("sec-fetch-site", "").strip().lower()
    if sec_fetch_site == "cross-site":
        return False

    origin = headers.get("origin", "").strip()
    if origin:
        if origin == "null":
            return False
        parsed = urlparse(origin)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        return _normalize_host(parsed.netloc, parsed.scheme) in expected

    if require_origin:
        return False

    referer = headers.get("referer", "").strip()
    if referer:
        parsed = urlparse(referer)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        return _normalize_host(parsed.netloc, parsed.scheme) in expected

    return True


def is_https_request(request: Request) -> bool:
    forwarded_proto = (
        request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    )
    return request.url.scheme == "https" or forwarded_proto == "https"


def create_session() -> str:
    token = secrets.token_urlsafe(32)
    with AUTH_LOCK:
        ACTIVE_SESSIONS.append(token)
    return token


def is_valid_session(cookie_val: str | None) -> bool:
    if not cookie_val:
        return False
    with AUTH_LOCK:
        tokens = list(ACTIVE_SESSIONS)
    matched = False
    for token in tokens:
        if hmac.compare_digest(cookie_val, token):
            matched = True
    return matched


def revoke_session(cookie_val: str | None) -> None:
    if not cookie_val:
        return
    with AUTH_LOCK:
        for token in list(ACTIVE_SESSIONS):
            if hmac.compare_digest(cookie_val, token):
                ACTIVE_SESSIONS.remove(token)
                break


def get_client_ip(request: Request) -> str:
    peer = request.client.host if request.client and request.client.host else "unknown"
    # Trust proxy headers only when the direct peer is a local reverse proxy
    if peer in ("127.0.0.1", "::1"):
        forwarded_for = request.headers.get("x-forwarded-for", "").strip()
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip
    return peer


def _prune_lockouts_locked(now: float) -> None:
    expired = [
        ip
        for ip, (_, last_ts) in FAILED_ATTEMPTS_BY_IP.items()
        if now - last_ts >= LOCKOUT_SECONDS
    ]
    for ip in expired:
        del FAILED_ATTEMPTS_BY_IP[ip]
    if len(FAILED_ATTEMPTS_BY_IP) > MAX_TRACKED_IPS:
        overflow = len(FAILED_ATTEMPTS_BY_IP) - MAX_TRACKED_IPS
        for ip, _ in sorted(FAILED_ATTEMPTS_BY_IP.items(), key=lambda kv: kv[1][1])[
            :overflow
        ]:
            del FAILED_ATTEMPTS_BY_IP[ip]


def is_locked_out(client_ip: str) -> bool:
    now = time.time()
    with AUTH_LOCK:
        entry = FAILED_ATTEMPTS_BY_IP.get(client_ip)
        if not entry:
            return False
        count, last_ts = entry
        if count >= MAX_FAILED_ATTEMPTS:
            if now - last_ts < LOCKOUT_SECONDS:
                return True
            del FAILED_ATTEMPTS_BY_IP[client_ip]
        return False


def record_auth_failure(client_ip: str) -> None:
    now = time.time()
    with AUTH_LOCK:
        count, last_ts = FAILED_ATTEMPTS_BY_IP.get(client_ip, (0, 0.0))
        if now - last_ts >= LOCKOUT_SECONDS:
            count = 0
        FAILED_ATTEMPTS_BY_IP[client_ip] = (count + 1, now)
        if len(FAILED_ATTEMPTS_BY_IP) > MAX_TRACKED_IPS:
            _prune_lockouts_locked(now)


def reset_auth_failures(client_ip: str | None = None) -> None:
    with AUTH_LOCK:
        if client_ip is None:
            FAILED_ATTEMPTS_BY_IP.clear()
        else:
            FAILED_ATTEMPTS_BY_IP.pop(client_ip, None)


def parse_command_args(cmd_string: str) -> list[str]:
    try:
        cmd_list = shlex.split(cmd_string)
    except ValueError as exc:
        raise ValueError(f"Invalid command syntax: {exc}") from exc
    if not cmd_list:
        raise ValueError("Command cannot be empty.")
    return cmd_list


@app.exception_handler(401)
async def custom_401_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    return RedirectResponse(url="/login", status_code=303)


def check_auth(request: Request):
    if not is_valid_session(request.cookies.get("lucius_auth")):
        raise HTTPException(status_code=401)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if not is_same_origin(request.headers):
            raise HTTPException(status_code=403, detail="Forbidden: invalid origin")


def check_api_auth(request: Request):
    if is_valid_session(request.cookies.get("lucius_auth")):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not is_same_origin(request.headers):
                raise HTTPException(status_code=403, detail="Forbidden: invalid origin")
        return

    client_ip = get_client_ip(request)
    if is_locked_out(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Please wait 60 seconds.",
        )

    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif request.headers.get("X-Lucius-Token"):
        token = request.headers.get("X-Lucius-Token", "").strip()

    if token and hmac.compare_digest(token, LUCIUS_API_TOKEN):
        reset_auth_failures(client_ip)
        return

    record_auth_failure(client_ip)
    raise HTTPException(status_code=401, detail="Unauthorized")


app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.get("/sw.js")
def service_worker():
    return FileResponse("static/sw.js", media_type="application/javascript")


SETTINGS_FILE = "settings.json"


def load_settings():
    if not os.path.exists(SETTINGS_FILE):
        return {"server_name": "Lucius"}
    try:
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {"server_name": "Lucius"}


def save_settings(settings_dict):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings_dict, f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving settings: {e}")
        return False


def get_server_name():
    return load_settings().get("server_name", "Lucius")


def load_commands():
    try:
        with open("commands.json", "r") as f:
            data = json.load(f)
            migrated = False
            for k, v in list(data.items()):
                if isinstance(v, str):
                    data[k] = {"cmd": v, "enabled": True}
                    migrated = True
            if migrated:
                save_commands(data)
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_commands(commands):
    with open("commands.json", "w") as f:
        json.dump(commands, f, indent=4)


LOGS_FILE = "history.json"
MAX_LOGS = 50


def append_log(command_name, cmd_string, success, output):
    logs = []
    if os.path.exists(LOGS_FILE):
        try:
            with open(LOGS_FILE, "r") as f:
                logs = json.load(f)
        except Exception:
            pass

    log_entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "command": command_name,
        "script": cmd_string,
        "success": success,
        "output": (
            output[-1000:] if output else ""
        ),  # Keep last 1000 chars to avoid huge files
    }

    logs.insert(0, log_entry)
    logs = logs[:MAX_LOGS]

    try:
        with open(LOGS_FILE, "w") as f:
            json.dump(logs, f, indent=4)
        try:
            os.chmod(LOGS_FILE, 0o600)
        except OSError:
            pass
    except Exception:
        pass


@app.get("/login")
def login_get(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.post("/login")
def login_post(request: Request, response: Response, pin: str = Form(...)):
    if not is_same_origin(request.headers):
        raise HTTPException(status_code=403, detail="Forbidden: invalid origin")

    client_ip = get_client_ip(request)
    # 60 seconds per-IP lockout after 5 failed attempts
    if is_locked_out(client_ip):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Too many failed attempts. Please wait 60 seconds."},
            status_code=429,
        )

    if hmac.compare_digest(pin, LUCIUS_PIN):
        reset_auth_failures(client_ip)
        session_token = create_session()
        redirect = RedirectResponse(url="/", status_code=303)
        redirect.set_cookie(
            key="lucius_auth",
            value=session_token,
            httponly=True,
            samesite="lax",
            secure=is_https_request(request),
            max_age=86400 * 30,
        )  # Expires in 30 days
        return redirect

    record_auth_failure(client_ip)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": "Incorrect PIN"},
        status_code=401,
    )


@app.post("/logout")
def logout(request: Request):
    if not is_same_origin(request.headers):
        raise HTTPException(status_code=403, detail="Forbidden: invalid origin")
    revoke_session(request.cookies.get("lucius_auth"))
    redirect = RedirectResponse(url="/login", status_code=303)
    redirect.delete_cookie(
        "lucius_auth",
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
    )
    return redirect


@app.get("/")
def index(request: Request, _=Depends(check_auth)):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "commands": load_commands(),
            "output": None,
            "error": None,
            "server_name": get_server_name(),
        },
    )


@app.get("/logs")
def view_logs(request: Request, _=Depends(check_auth)):
    logs = []
    if os.path.exists(LOGS_FILE):
        try:
            with open(LOGS_FILE, "r") as f:
                logs = json.load(f)
        except Exception:
            pass
    return templates.TemplateResponse(
        request=request,
        name="logs.html",
        context={"logs": logs, "server_name": get_server_name()},
    )


@app.post("/settings")
def update_settings(
    request: Request, server_name: str = Form(...), _=Depends(check_auth)
):
    try:
        settings = load_settings()
        settings["server_name"] = server_name.strip() or "Lucius"
        if not save_settings(settings):
            return templates.TemplateResponse(
                request=request,
                name="manage.html",
                context={
                    "commands": load_commands(),
                    "error": "Error: Could not save settings. Check folder permissions.",
                    "server_name": get_server_name(),
                },
            )
        return RedirectResponse(url="/manage", status_code=303)
    except Exception as e:
        print(f"Error updating settings: {e}")
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": load_commands(),
                "error": "Internal Error: Could not update settings.",
                "server_name": get_server_name(),
            },
            status_code=500,
        )


@app.get("/manage")
def manage(request: Request, _=Depends(check_auth)):
    commands = load_commands()
    return templates.TemplateResponse(
        request=request,
        name="manage.html",
        context={"commands": commands, "server_name": get_server_name()},
    )


@app.post("/run")
def run_command(request: Request, command: str = Form(...), _=Depends(check_auth)):
    commands_dict = load_commands()

    # 1. Security: check if the key exists in commands.json
    if command not in commands_dict:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "output": None,
                "error": "Security Error: Unauthorized command.",
                "commands": commands_dict,
                "server_name": get_server_name(),
            },
            status_code=404,
        )

    cmd_cfg = commands_dict[command]
    if not cmd_cfg.get("enabled", True):
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "output": None,
                "error": "Security Error: Command is disabled.",
                "commands": commands_dict,
                "server_name": get_server_name(),
            },
            status_code=403,
        )

    # 2. Get the actual command string and split it safely
    actual_cmd_string = cmd_cfg["cmd"]
    try:
        cmd_list = parse_command_args(actual_cmd_string)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "output": None,
                "error": f"Error: {e}",
                "commands": commands_dict,
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    print(f"Running command: {cmd_list}")

    output = None
    error = None
    try:
        result = subprocess.run(
            cmd_list,
            shell=False,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        output = result.stdout
        append_log(command, actual_cmd_string, True, output or "")
    except subprocess.CalledProcessError as e:
        output = e.stdout
        error = e.stderr
        append_log(
            command,
            actual_cmd_string,
            False,
            f"{output or ''}{error or ''}",
        )
    except subprocess.TimeoutExpired:
        error = "Error: Command timed out after 60 seconds. (Is it waiting for a sudo password?)"
        append_log(command, actual_cmd_string, False, error)
    except FileNotFoundError:
        # Handle the case where the executable (e.g., 'uptime') is not found in the system
        error = f"Error: Executable not found for '{cmd_list[0]}'"
        append_log(command, actual_cmd_string, False, error)

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "output": output,
            "error": error,
            "commands": commands_dict,
            "server_name": get_server_name(),
        },
    )


@app.websocket("/ws/run/{command}")
async def websocket_run(websocket: WebSocket, command: str):
    # Prevent Cross-Site WebSocket Hijacking (CSWSH) and unauthenticated handshakes
    if not is_same_origin(websocket.headers, require_origin=True):
        await websocket.close(code=1008)
        return

    if not is_valid_session(websocket.cookies.get("lucius_auth")):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    commands_dict = load_commands()
    if command not in commands_dict:
        await websocket.send_text("Security Error: Unauthorized command.")
        await websocket.close(code=1008)
        return

    cmd_cfg = commands_dict[command]
    if not cmd_cfg.get("enabled", True):
        await websocket.send_text("Security Error: Command is disabled.")
        await websocket.close(code=1008)
        return

    actual_cmd_string = cmd_cfg["cmd"]
    try:
        cmd_list = parse_command_args(actual_cmd_string)
    except ValueError as e:
        await websocket.send_text(f"Error: {e}")
        await websocket.close(code=1003)
        return

    await websocket.send_text(f"$ {actual_cmd_string}\n")

    full_output = []
    output_size = 0
    MAX_LOG_SIZE = 50000  # 50 KB max log memory per command

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd_list, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )

        while True:
            line = await process.stdout.readline()
            if not line:
                break
            decoded_line = line.decode("utf-8", errors="replace")

            # Keep memory bounded
            if output_size < MAX_LOG_SIZE:
                full_output.append(decoded_line)
                output_size += len(decoded_line)
            elif output_size == MAX_LOG_SIZE:
                full_output.append("\n...[Output truncated for history log]...\n")
                output_size += 1  # prevent further appends

            await websocket.send_text(decoded_line)

        await process.wait()

        if process.returncode == 0:
            append_log(command, actual_cmd_string, True, "".join(full_output))
            await websocket.send_text("\n[Process exited with code 0]")
        else:
            append_log(command, actual_cmd_string, False, "".join(full_output))
            await websocket.send_text(
                f"\n[Process exited with code {process.returncode}]"
            )

    except FileNotFoundError:
        err_msg = f"Executable not found for '{cmd_list[0]}'"
        append_log(command, actual_cmd_string, False, err_msg)
        await websocket.send_text(f"\nError: {err_msg}")
    except Exception as e:
        print(f"Error executing websocket command '{command}': {e}")
        append_log(command, actual_cmd_string, False, str(e))
        await websocket.send_text("\nError executing command.")

    await websocket.close()


@app.post("/add")
def add_command(
    request: Request,
    name: str = Form(...),
    cmd: str = Form(...),
    confirm: str = Form(None),
    _=Depends(check_auth),
):
    name = name.strip()
    cmd = cmd.strip()
    is_confirm = confirm == "on"

    # 1. Validate name: no spaces, only alphanumerics and underscores
    if not re.match(r"^[a-zA-Z0-9_]+$", name):
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": load_commands(),
                "error": "Error: Name can only contain letters, numbers, and underscores.",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    # 2. Validate shell command syntax (non-empty and balanced quotes for shlex)
    try:
        parse_command_args(cmd)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": load_commands(),
                "error": f"Error: {e}",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    commands = load_commands()

    # 3. Validate name: must not already exist
    if name in commands:
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": commands,
                "error": f"Error: A command named '{name}' already exists.",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    # Save new command
    commands[name] = {"cmd": cmd, "enabled": True, "confirm": is_confirm}
    save_commands(commands)

    # GET Redirect to /manage to reload the page
    return RedirectResponse(url="/manage", status_code=303)


@app.post("/delete")
def delete_command(request: Request, name: str = Form(...), _=Depends(check_auth)):
    commands = load_commands()
    if name in commands:
        del commands[name]
        save_commands(commands)

    return RedirectResponse(url="/manage", status_code=303)


@app.post("/edit")
def edit_command(
    request: Request,
    name: str = Form(...),
    cmd: str = Form(...),
    old_name: str = Form(...),
    confirm: str = Form(None),
    _=Depends(check_auth),
):
    name = name.strip()
    cmd = cmd.strip()
    is_confirm = confirm == "on"

    if not re.match(r"^[a-zA-Z0-9_]+$", name):
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": load_commands(),
                "error": "Error: Name can only contain letters, numbers, and underscores.",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    try:
        parse_command_args(cmd)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": load_commands(),
                "error": f"Error: {e}",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    commands = load_commands()

    if old_name not in commands:
        return RedirectResponse(url="/manage", status_code=303)

    if name != old_name and name in commands:
        return templates.TemplateResponse(
            request=request,
            name="manage.html",
            context={
                "commands": commands,
                "error": f"Error: A command named '{name}' already exists.",
                "server_name": get_server_name(),
            },
            status_code=400,
        )

    # Preserve key order while replacing old_name with name
    new_commands = {}
    for k, v in commands.items():
        if k == old_name:
            new_commands[name] = {
                "cmd": cmd,
                "enabled": commands.get(old_name, {}).get("enabled", True),
                "confirm": is_confirm,
            }
        else:
            new_commands[k] = v
    save_commands(new_commands)

    return RedirectResponse(url="/manage", status_code=303)


@app.post("/toggle")
def toggle_command(request: Request, name: str = Form(...), _=Depends(check_auth)):
    commands = load_commands()
    if name in commands:
        commands[name]["enabled"] = not commands[name].get("enabled", True)
        save_commands(commands)
        return RedirectResponse(url=f"/manage#cmd-{name}", status_code=303)
    return RedirectResponse(url="/manage", status_code=303)


@app.post("/reorder")
async def reorder_commands(request: Request, _=Depends(check_auth)):
    content_type = request.headers.get("content-type", "")
    commands = load_commands()
    keys = list(commands.keys())

    # Drag-and-drop JSON payload
    if "application/json" in content_type:
        try:
            data = await request.json()
            new_order = data.get("order", [])
            if isinstance(new_order, list) and new_order:
                reordered = {}
                for k in new_order:
                    if k in commands:
                        reordered[k] = commands[k]
                for k, v in commands.items():
                    if k not in reordered:
                        reordered[k] = v
                save_commands(reordered)
                return {"status": "ok"}
        except Exception as e:
            print(f"Error reordering commands: {e}")
            return JSONResponse(
                status_code=400,
                content={"status": "error", "message": "Invalid reorder payload"},
            )
        return JSONResponse(status_code=400, content={"status": "bad_request"})

    # Standard Form submission (Arrow buttons)
    form = await request.form()
    name = form.get("name")
    direction = form.get("direction")

    if isinstance(name, str) and name in keys:
        idx = keys.index(name)
        if direction == "up" and idx > 0:
            keys[idx], keys[idx - 1] = keys[idx - 1], keys[idx]
        elif direction == "down" and idx < len(keys) - 1:
            keys[idx], keys[idx + 1] = keys[idx + 1], keys[idx]

        reordered = {k: commands[k] for k in keys}
        save_commands(reordered)
        return RedirectResponse(url=f"/manage#cmd-{name}", status_code=303)

    return RedirectResponse(url="/manage", status_code=303)


# ---------------------------------------------------------------------------
# Lightweight REST API (designed for Zepp OS companion app & external clients)
# ---------------------------------------------------------------------------


@app.get("/api/commands")
def api_list_commands(_=Depends(check_api_auth)):
    """Return enabled whitelisted commands in configured display order."""
    commands_dict = load_commands()
    items = [
        {
            "name": name,
            "confirm": bool(cfg.get("confirm", False)),
        }
        for name, cfg in commands_dict.items()
        if cfg.get("enabled", True)
    ]
    return {
        "server_name": get_server_name(),
        "commands": items,
    }


@app.post("/api/run/{command}")
async def api_run_command(command: str, _=Depends(check_api_auth)):
    """Execute a whitelisted, enabled command and return compact JSON output."""
    commands_dict = load_commands()

    if command not in commands_dict:
        return JSONResponse(
            status_code=404,
            content={"ok": False, "detail": "Command not found"},
        )

    cmd_cfg = commands_dict[command]
    if not cmd_cfg.get("enabled", True):
        return JSONResponse(
            status_code=403,
            content={"ok": False, "detail": "Command is disabled"},
        )

    actual_cmd_string = cmd_cfg["cmd"]
    try:
        cmd_list = parse_command_args(actual_cmd_string)
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "command": command,
                "exit_code": -1,
                "output": str(e),
            },
        )

    max_api_output = 2000

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd_list,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            stdout_bytes, _ = await asyncio.wait_for(process.communicate(), timeout=60)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            err_msg = "Command timed out after 60 seconds."
            append_log(command, actual_cmd_string, False, err_msg)
            return JSONResponse(
                status_code=504,
                content={
                    "ok": False,
                    "command": command,
                    "exit_code": -1,
                    "output": err_msg,
                },
            )

        decoded = (stdout_bytes or b"").decode("utf-8", errors="replace")
        ok = process.returncode == 0
        append_log(command, actual_cmd_string, ok, decoded)

        return {
            "ok": ok,
            "command": command,
            "exit_code": process.returncode,
            "output": decoded[-max_api_output:].strip(),
        }
    except FileNotFoundError:
        err_msg = f"Executable not found for '{cmd_list[0]}'"
        append_log(command, actual_cmd_string, False, err_msg)
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "command": command,
                "exit_code": -1,
                "output": err_msg,
            },
        )
    except Exception as e:
        print(f"Error executing API command '{command}': {e}")
        append_log(command, actual_cmd_string, False, str(e))
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "command": command,
                "exit_code": -1,
                "output": "Internal error executing command.",
            },
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
