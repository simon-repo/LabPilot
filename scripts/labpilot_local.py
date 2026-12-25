"""Windows local-demo launcher. Uses existing installed dependencies only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "apps" / "backend"
FRONTEND = ROOT / "apps" / "frontend"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"
VITE = ROOT / "node_modules" / "vite" / "bin" / "vite.js"
PORTS = (3000, 8000, 5173)
DOCKER = ["docker", "compose", "-f", str(ROOT / "infra" / "compose.yaml")]
HTTP = build_opener(ProxyHandler({}))


def merge(base, override):
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = value
    return result


def local_env():
    env = os.environ.copy()
    existing = env.get("NO_PROXY", "")
    env["NO_PROXY"] = ",".join(filter(None, [existing, "localhost", "127.0.0.1", "::1"]))
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def require_free_ports():
    busy = [p for p in PORTS if port_open(p)]
    if busy:
        raise RuntimeError(f"Ports already in use: {busy}. Stop existing app windows first; no process was killed.")


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def verify_compose():
    config = json.loads(run(DOCKER + ["config", "--format", "json"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8").stdout)
    expected = {"alertmanager": {9093}, "minio": {9000, 9001},
                "milvus": {19530, 9091}, "attu": {3000}, "etcd": set()}
    services = config["services"]
    if set(services) != set(expected):
        raise RuntimeError("Compose service list differs from the expected local-demo services.")
    for name, targets in expected.items():
        service = services[name]
        ports = service.get("ports", [])
        if service.get("network_mode") == "host" or any(
            p.get("host_ip") != "127.0.0.1" for p in ports
        ) or {int(p["target"]) for p in ports} != targets:
            raise RuntimeError(f"Unsafe or unexpected Compose port binding: {name}.")
    print("Compose loopback port check OK.", flush=True)


def config_env(env):
    base = json.loads((ROOT / "config/project.json").read_text(encoding="utf-8-sig"))
    user = json.loads((ROOT / "config/user.project.json").read_text(encoding="utf-8-sig"))
    cfg = merge(base, user)["clsMcpServer"]
    if cfg.get("transport") != "sse" or cfg.get("port") != 3000:
        raise RuntimeError("Expected MCP transport=sse, port=3000.")
    for k in ("secretId", "secretKey", "timezone"):
        if not isinstance(cfg.get(k), str) or not cfg[k].strip():
            raise RuntimeError(f"Missing MCP config field: {k}.")
    return dict(env, TRANSPORT="sse", PORT="3000", TENCENTCLOUD_SECRET_ID=cfg["secretId"],
                TENCENTCLOUD_SECRET_KEY=cfg["secretKey"], TZ=cfg["timezone"])


def mcp_entry():
    npm_root = run(["cmd.exe", "/d", "/c", "npm.cmd root -g"], capture_output=True,
                   text=True, cwd=ROOT).stdout.strip()
    pkg = Path(npm_root) / "cls-mcp-server"
    meta = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
    if meta.get("version") != "1.0.4":
        raise RuntimeError("Expected cls-mcp-server 1.0.4; review its bind-address code before using this launcher.")
    original = pkg / "dist/index.js"
    patched = pkg / "dist/index.labpilot-local.js"
    source = original.read_text(encoding="utf-8")
    if source.count("app.listen(port);") != 1:
        raise RuntimeError("Unexpected MCP listen implementation; no patch was made.")
    desired = source.replace("app.listen(port);", 'app.listen(port, "127.0.0.1");')
    if patched.exists() and patched.read_text(encoding="utf-8") != desired:
        raise RuntimeError("Existing MCP local copy differs from expected; review manually.")
    if not patched.exists():
        patched.write_text(desired, encoding="utf-8")
    run(["node", "--check", str(patched)])
    return patched


def wait_http(url, process, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited before ready: {url} (exit {process.returncode}).")
        try:
            with HTTP.open(url, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Readiness timed out: {url}.")


def wait_port(port, process, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited before listening: port {port}.")
        if port_open(port):
            return
        time.sleep(0.5)
    raise RuntimeError(f"Port {port} did not become available.")


def start_child(children, name, args, cwd, env, log_dir):
    log = log_dir / f"{name}.log"
    with log.open("wb") as handle:
        child = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                 stdout=handle, stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    children.append((name, child))
    print(f"Started {name} (PID {child.pid}); log: {log}", flush=True)
    return child


def stop_children(children):
    success = True
    for name, child in reversed(children):
        if child.poll() is not None:
            continue
        print(f"Stopping {name} (PID {child.pid})...", flush=True)
        try:
            child.send_signal(signal.CTRL_BREAK_EVENT)
            child.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            if child.poll() is None:
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"],
                               check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                success = False
                print(f"Could not stop owned PID {child.pid}; inspect manually.", flush=True)
    return success


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-infra", action="store_true", help="Keep Docker services running after Ctrl+C.")
    parser.add_argument("--stop-infra", action="store_true", help="Stop only project containers, after app services stop.")
    args = parser.parse_args()
    if os.name != "nt":
        print("This launcher is for Windows only.")
        return 1
    children = []
    normal_stop = False
    exit_code = 0
    try:
        if not shutil.which("docker"):
            raise RuntimeError("Docker not found on PATH.")
        if args.stop_infra:
            require_free_ports()
            run(DOCKER + ["stop"], cwd=ROOT)
            print("Infrastructure stopped. Volumes and containers retained.")
            return 0
        require_free_ports()
        if not PYTHON.is_file() or not VITE.is_file():
            raise RuntimeError("Installed Python virtual environment or Vite not found. No dependency installation was attempted.")
        for command in ("node", "npm.cmd"):
            if not shutil.which(command):
                raise RuntimeError(f"Required command not on PATH: {command}")
        env = local_env()
        mcp_env = config_env(env)
        entry = mcp_entry()
        verify_compose()
        run(DOCKER + ["up", "-d", "--pull", "never", "--no-build", "--wait", "--wait-timeout", "240"], cwd=ROOT)
        (BACKEND / "var").mkdir(exist_ok=True)
        log_dir = BACKEND / "var" / "labpilot-local" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        log_dir.mkdir(parents=True)
        run([str(PYTHON), "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env)
        mcp = start_child(children, "mcp", ["node", str(entry)], BACKEND, mcp_env, log_dir)
        wait_port(3000, mcp)
        backend = start_child(children, "backend", [str(PYTHON), "-m", "uvicorn",
            "super_ai.api.app:create_app", "--factory", "--host", "127.0.0.1", "--port", "8000"], BACKEND, env, log_dir)
        wait_http("http://127.0.0.1:8000/health", backend)
        wait_http("http://127.0.0.1:8000/health/mcp", backend)
        frontend = start_child(children, "frontend", ["node", str(VITE), "--host", "127.0.0.1", "--port", "5173", "--strictPort"], FRONTEND, env, log_dir)
        wait_http("http://127.0.0.1:5173/", frontend)
        print("Local startup checks passed. Open http://127.0.0.1:5173/", flush=True)
        print("Press Ctrl+C once in this window to stop managed services. " +
              ("Docker will stay running." if args.keep_infra else "Project Docker containers will also stop."), flush=True)
        while True:
            for name, child in children:
                if child.poll() is not None:
                    raise RuntimeError(f"{name} exited unexpectedly (exit {child.returncode}); check its log.")
            time.sleep(1)
    except KeyboardInterrupt:
        normal_stop = True
        print("\nShutdown requested.", flush=True)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        # Commands never contain keys. Avoid dumping config values or full environment.
        print(f"Startup/runtime error: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        exit_code = 1
    finally:
        if not args.stop_infra:
            stopped = stop_children(children)
            if not stopped:
                exit_code = 1
            if normal_stop and children and stopped and not args.keep_infra:
                try:
                    require_free_ports()
                    run(DOCKER + ["stop"], cwd=ROOT)
                    print("Project containers stopped; data retained.")
                except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
                    print(f"Infrastructure stop incomplete: {exc}", file=sys.stderr)
                    exit_code = 1
            elif not normal_stop:
                print("Any started infrastructure is left intact for inspection.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
