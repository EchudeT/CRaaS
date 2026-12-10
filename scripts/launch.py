"""Start the local CRaaS app and a password-protected temporary review URL."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local-share"
FRONTEND = ROOT / "frontend"
LOCAL_URL = "http://127.0.0.1:5173"
API_URL = "http://127.0.0.1:8000"
GATEWAY_URL = "http://127.0.0.1:4180"
PUBLIC_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def say(message):
    print(message, flush=True)


def run(command, cwd=ROOT):
    result = subprocess.run([str(part) for part in command], cwd=cwd)
    if result.returncode:
        raise RuntimeError(f"命令执行失败（退出码 {result.returncode}）：{command[0]}")


def ensure_python():
    # Avoid package downloads on normal starts; reinstall only when requirements change.
    requirements = ROOT / "backend" / "requirements.txt"
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker = STATE / "requirements.sha256"
    probe = subprocess.run(
        [sys.executable, "-c", "import fastapi,uvicorn,sqlalchemy,pydantic,httpx,jsonschema"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if probe.returncode or (marker.exists() and marker.read_text() != fingerprint):
        say("正在安装后端依赖……")
        run([sys.executable, "-m", "pip", "install", "-r", requirements,
             "--index-url", "https://pypi.org/simple", "--timeout", "30", "--retries", "2"])
    marker.write_text(fingerprint)


def find_node():
    candidates = [
        shutil.which("node.exe"),
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "nodejs/node.exe",
        Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise RuntimeError("未找到 Node.js，请安装 Node.js 20 或更高版本后重试。")


def frontend_fingerprint():
    paths = list((FRONTEND / "src").rglob("*"))
    if (FRONTEND / "public").exists():
        paths.extend((FRONTEND / "public").rglob("*"))
    paths.extend(p for p in FRONTEND.iterdir() if p.is_file())
    digest = hashlib.sha256()
    for path in sorted(p for p in paths if p.is_file() and p.suffix != ".log"):
        digest.update(path.relative_to(FRONTEND).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_frontend(node):
    dependency_marker = STATE / "frontend-lock.sha256"
    lock_hash = hashlib.sha256((FRONTEND / "package-lock.json").read_bytes()).hexdigest()
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    tsc = FRONTEND / "node_modules/typescript/bin/tsc"
    if not vite.exists() or not tsc.exists() or (
        dependency_marker.exists() and dependency_marker.read_text() != lock_hash
    ):
        npm = shutil.which("npm.cmd")
        npm_cli = node.parent / "node_modules/npm/bin/npm-cli.js"
        if not npm_cli.exists():
            npm_cli = Path(os.environ.get("LOCALAPPDATA", str(STATE))) / "CRaaS/tools/npm-10.9.4/package/bin/npm-cli.js"
        if npm_cli.exists():
            run([node, npm_cli, "ci"], FRONTEND)
        elif npm:
            # npm.cmd must be launched by cmd on Windows; paths are separately quoted.
            run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", npm, "ci"], FRONTEND)
        else:
            raise RuntimeError("前端依赖需要安装，但没有找到 npm。请安装含 npm 的 Node.js 后重试。")
    dependency_marker.write_text(lock_hash)
    fingerprint = frontend_fingerprint()
    marker = STATE / "frontend-build.sha256"
    if not (FRONTEND / "dist/index.html").exists() or not marker.exists() or marker.read_text() != fingerprint:
        say("正在构建验收页面，首次启动需要稍等……")
        run([node, tsc, "--noEmit"], FRONTEND)
        run([node, vite, "build"], FRONTEND)
        marker.write_text(fingerprint)
    else:
        say("验收页面已是最新版本，跳过构建。")


def port_busy(port):
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def start_background(name, command, cwd):
    stdout_path = STATE / f"{name}.log"
    stderr_path = STATE / f"{name}-error.log"
    flags = 0
    startup = None
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [str(part) for part in command], cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=stdout, stderr=stderr, creationflags=flags, startupinfo=startup,
        )
    (STATE / f"{name}.pid").write_text(str(process.pid))
    return process


def healthy(client, url, auth=None):
    try:
        response = client.get(url + "/api/health", auth=auth)
        data = response.json()
        return response.status_code == 200 and data.get("status") == "ok" and "drivers" in data
    except Exception:
        return False


def wait_for(check, seconds, label, process=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process and process.poll() is not None:
            raise RuntimeError(f"{label}已退出，请查看 .local-share 中对应的日志。")
        if check():
            return
        time.sleep(1)
    raise RuntimeError(f"{label}未在预期时间内就绪，请查看 .local-share 中对应的日志。")


def start_local(client, node):
    if healthy(client, API_URL):
        say("后端已运行，继续使用。")
    else:
        if port_busy(8000):
            raise RuntimeError("8000 端口已被占用，但未检测到正常的 CRaaS 后端。请关闭冲突程序后重试。")
        process = start_background("backend", [sys.executable, "-m", "uvicorn", "app.main:app",
                                   "--host", "127.0.0.1", "--port", "8000"], ROOT / "backend")
        wait_for(lambda: healthy(client, API_URL), 30, "后端服务", process)
    if healthy(client, LOCAL_URL):
        say("本地页面已运行，继续使用。")
    else:
        if port_busy(5173):
            raise RuntimeError("5173 端口已被占用，请关闭冲突程序后重试。")
        process = start_background("frontend", [node, FRONTEND / "node_modules/vite/bin/vite.js",
                                   "--host", "127.0.0.1", "--port", "5173", "--strictPort"], FRONTEND)
        wait_for(lambda: healthy(client, LOCAL_URL), 30, "本地页面", process)
    say(f"本地部署已就绪：{LOCAL_URL}")


def protected_and_healthy(client, url, auth):
    try:
        return client.get(url + "/api/health").status_code == 401 and healthy(client, url, auth)
    except Exception:
        return False


def review_credentials():
    credentials_file = STATE / "credentials.json"
    if credentials_file.exists():
        credentials = json.loads(credentials_file.read_text(encoding="utf-8-sig"))
    else:
        credentials = {"username": "review", "password": secrets.token_urlsafe(18)}
        credentials_file.write_text(json.dumps(credentials), encoding="utf-8")
    return credentials["username"], credentials["password"]


def ensure_gateway(client, auth):
    if port_busy(4180):
        if not protected_and_healthy(client, GATEWAY_URL, auth):
            raise RuntimeError("4180 端口已有服务，但验收密码或后端状态不符。请关闭旧验收入口后重试。")
        say("验收入口已运行，账号验证通过。")
        return
    process = start_background("gateway", [sys.executable, "-m", "uvicorn", "acceptance_gateway:app",
                               "--host", "127.0.0.1", "--port", "4180"], ROOT / "scripts")
    wait_for(lambda: protected_and_healthy(client, GATEWAY_URL, auth), 30, "验收入口", process)


def find_cloudflared():
    installed = shutil.which("cloudflared.exe")
    if installed:
        return Path(installed)
    target = Path(os.environ.get("LOCALAPPDATA", str(STATE))) / "CRaaS/tools/cloudflared.exe"
    if not target.exists():
        say("首次使用：正在下载官方外网转发工具……")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".download")
        with urllib.request.urlopen(
            "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
            timeout=60,
        ) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        temporary.replace(target)
    return target


def ensure_tunnel(client, auth):
    url_file = STATE / "url.txt"
    if url_file.exists():
        url = url_file.read_text(encoding="utf-8-sig").strip()
        if PUBLIC_URL.fullmatch(url) and protected_and_healthy(client, url, auth):
            say("原外网链接仍可用，继续使用。")
            return url
    tunnel = find_cloudflared()
    log_name = "tunnel-" + time.strftime("%Y%m%d-%H%M%S")
    process = start_background(log_name, [tunnel, "tunnel", "--url", GATEWAY_URL,
                               "--protocol", "http2", "--edge-ip-version", "4", "--no-autoupdate"], ROOT)
    (STATE / "tunnel.pid").write_text(str(process.pid))
    log = STATE / f"{log_name}-error.log"
    say("正在建立外网验收链接并检查访问状态（通常需要 10–60 秒）……")
    deadline = time.monotonic() + 120
    url = None
    last_notice = time.monotonic()
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"外网转发工具已退出，请查看 {log.name}。")
        if not url:
            match = PUBLIC_URL.search(log.read_text(encoding="utf-8", errors="replace"))
            url = match.group() if match else None
            if url:
                # Retain the URL so a later click can recover if the network is temporarily slow.
                url_file.write_text(url, encoding="utf-8")
        if url and protected_and_healthy(client, url, auth):
            return url
        if time.monotonic() - last_notice > 20:
            say("仍在等待外网连接……本地页面已可使用。")
            last_notice = time.monotonic()
        time.sleep(2)
    raise RuntimeError(f"外网连接暂未就绪。请稍后再次双击启动脚本，或查看 {log.name}。")


def save_result(url, auth):
    username, password = auth
    content = (
        f"本地访问：{LOCAL_URL}\n外网验收：{url}\n"
        f"用户名：{username}\n密码：{password}\n\n"
        "验收期间请保持电脑开机、联网且不休眠。\n"
        "窗口可以关闭；后台服务会继续运行。\n"
        "重启电脑或重建转发后，外网地址可能改变，请以本文件最新地址为准。\n"
    )
    (STATE / "访问地址.txt").write_text(content, encoding="utf-8-sig")
    say("\n" + content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true", help="只启动并输出地址，不打开浏览器")
    args = parser.parse_args()
    STATE.mkdir(exist_ok=True)
    # A file lock prevents two simultaneous double clicks from starting duplicate services.
    import msvcrt
    lock = (STATE / "startup.lock").open("a+b")
    lock.seek(0)
    lock.write(b"0")
    lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        say("另一个启动窗口正在工作，请等待它完成。")
        lock.close()
        return 1
    try:
        ensure_python()
        import httpx
        node = find_node()
        ensure_frontend(node)
        with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
            start_local(client, node)
            if not args.no_browser:
                webbrowser.open(LOCAL_URL)
            auth = review_credentials()
            ensure_gateway(client, auth)
        # Local requests bypass proxies; external checks respect the user's network proxy.
        with httpx.Client(timeout=15, follow_redirects=False) as public_client:
            url = ensure_tunnel(public_client, auth)
        save_result(url, auth)
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    except Exception as exc:
        say(f"\n启动未全部完成：{exc}\n已启动的服务会保留，修复后可再次双击重试。")
        return 1
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
