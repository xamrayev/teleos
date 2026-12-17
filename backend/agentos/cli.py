"""`agentos` buyrug'i (docs/13-ishga-tushirish.md)."""

from __future__ import annotations

import argparse
import os
import asyncio
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from .config import HOME, load_settings

EXAMPLE = Path(__file__).resolve().parents[2] / "config" / "agentos.example.yaml"


def _print(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _aos(args: argparse.Namespace):
    from .app import AgentOS

    return AgentOS.from_config(args.config, args.home)


def cmd_init(args: argparse.Namespace) -> None:
    from .app import ensure_token

    home = Path(args.home).expanduser() if args.home else HOME
    home.mkdir(parents=True, exist_ok=True)
    cfg = home / "agentos.yaml"
    if not cfg.exists():
        if EXAMPLE.exists():
            shutil.copy(EXAMPLE, cfg)
        else:
            cfg.write_text("llm:\n  default: main\n  profiles: {}\n", encoding="utf-8")
        print(f"Sozlama yaratildi: {cfg}")
    else:
        print(f"Sozlama bor: {cfg}")
    (home / "skills").mkdir(exist_ok=True)
    ensure_token(home)
    print(f"API token: {home / 'token'}")
    print("Keyingi qadam: agentos.yaml da llm.profiles ni to'ldiring yoki AGENTOS_LLM_* o'zgaruvchilarini bering, "
          "so'ng `agentos serve`.")


def _parent_alive(pid: int) -> bool:
    if sys.platform == "win32":  # pragma: no cover
        import ctypes

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return k32.WaitForSingleObject(handle, 0) != 0  # 0 = jarayon tugagan
        finally:
            k32.CloseHandle(handle)
    return os.getppid() == pid


def _exit_with_parent(pid: int) -> None:
    """Desktop qobig'i qulasa yoki majburan yopilsa ham backend yetim qolmasin."""
    import threading
    import time

    def watch() -> None:
        while _parent_alive(pid):
            time.sleep(2)
        os._exit(0)

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .api import create_app
    from .app import ensure_token

    aos = _aos(args)
    # Desktop qobig'i (Tauri) har ishga tushishda yangi token beradi: AGENTOS_TOKEN.
    token = None if args.no_auth else (os.environ.get("AGENTOS_TOKEN") or ensure_token(aos.settings.home))
    host = args.host or aos.settings.server.host
    port = args.port or aos.settings.server.port
    if host not in ("127.0.0.1", "localhost") and token is None:
        sys.exit("Tashqi manzilda tokensiz ishga tushirish taqiqlangan")
    if parent := os.environ.get("AGENTOS_PARENT_PID"):
        _exit_with_parent(int(parent))
    print(f"Agent OS: http://{host}:{port}  (OpenAPI: /docs)  token: {aos.settings.home / 'token'}")
    # SSE oqimlari abadiy ochiq: ularni kutmasdan 3 soniyada yopamiz, aks holda to'xtatish osilib qoladi.
    uvicorn.run(create_app(aos, token), host=host, port=port, log_level="info", timeout_graceful_shutdown=3)


async def _run(args: argparse.Namespace) -> None:
    aos = _aos(args)
    await aos.start()
    try:
        run = await aos.runtime.create_run(args.prompt, mode=args.mode, context=args.context or None)
        rid = run["id"]
        while True:
            async for ev in aos.runtime.events.subscribe(rid):
                t, d = ev["type"], ev["data"]
                if t == "step.finished":
                    st = d["step"]
                    mark = {"done": "✓", "error": "✗"}.get(st["status"], "·")
                    print(f"  {mark} {st['title']}", file=sys.stderr)
                elif t == "approval.requested":
                    print(f"\n⚠ Tasdiq kerak: {d['tool']}", file=sys.stderr)
                    _print(d.get("preview") or d.get("arguments"))
                    ok = args.yes or input("Tasdiqlaysizmi? [y/N] ").strip().lower() in ("y", "ha", "yes")
                    await aos.decide_approval(d["id"], ok)
                elif t == "run.finished":
                    break
            run = aos.runtime.get_run(rid)
            if run["status"] not in ("running", "awaiting_approval", "queued"):
                break
            await aos.runtime.wait(rid)
        if run.get("output"):
            print(run["output"])
        if run.get("error"):
            print(f"Xato: {run['error']}", file=sys.stderr)
        for a in run.get("artifacts") or []:
            print(f"  📄 {a.get('folder', '')}/{a.get('name', a)}", file=sys.stderr)
    finally:
        await aos.stop()


def cmd_tools(args: argparse.Namespace) -> None:
    aos = _aos(args)
    for s in aos.registry.list():
        print(f"{aos.registry.permission_of(s).value:9} {s.name:24} {s.description.splitlines()[0][:80]}")


def cmd_skills(args: argparse.Namespace) -> None:
    from .skills import SkillError, new_skill, validate_skill_dir

    if args.action == "new":
        root = Path(args.dir).expanduser() if args.dir else (Path(args.home).expanduser() if args.home else HOME) / "skills"
        print(f"Yaratildi: {new_skill(root, args.name)}")
        return
    if args.action == "validate":
        try:
            s = validate_skill_dir(Path(args.name))
            print(f"✓ {s.name}: {s.description}")
        except SkillError as exc:
            sys.exit(f"✗ {exc}")
        return
    aos = _aos(args)
    if args.action == "show":
        s = aos.skills.get(args.name)
        print(f"# {s.name}\n{s.description}\n({s.path})\n\n{s.body}")
        return
    for s in aos.skills.list():
        print(f"{s.name:24} {s.description[:90]}")
    for e in aos.skills.errors:
        print(f"! {e}", file=sys.stderr)


async def _mcp(args: argparse.Namespace) -> None:
    from .mcp.server import serve_http, serve_stdio

    aos = _aos(args)
    if args.action == "serve":
        if args.http:
            host, _, port = args.http.rpartition(":")
            await serve_http(aos, host or "127.0.0.1", int(port))
        else:
            await serve_stdio(aos)
        return
    await aos.mcp.start()
    try:
        if args.action == "servers":
            _print(aos.mcp.describe())
        elif args.action == "tools":
            _print(aos.mcp.servers[args.name].tools)
    finally:
        await aos.mcp.stop()


async def _providers(args: argparse.Namespace) -> None:
    from .llm import PROVIDER_PRESETS, test_profile

    settings = load_settings(args.config, args.home)
    if args.action == "list":
        print(f"default: {settings.llm.default}  roles: {settings.llm.roles or '-'}")
        for n, p in settings.llm.profiles.items():
            print(f"  {n:12} {p.model:32} {p.base_url}")
        print("\nTayyor manzillar:")
        for n, u in PROVIDER_PRESETS.items():
            print(f"  {n:12} {u}")
        return
    name = args.name or settings.llm.default
    if name not in settings.llm.profiles:
        sys.exit(f"Profil topilmadi: {name}")
    _print(await test_profile(settings.llm.profiles[name]))


async def _telegram_login(args: argparse.Namespace) -> None:  # pragma: no cover - interaktiv
    """Terminaldan Telegram'ga kirish (desktop ilovadagi kirish oynasining o'zi)."""
    import getpass

    from .app import AgentOS
    from .telegram import LoginError

    settings = load_settings(args.config, args.home)
    aos = AgentOS(settings)
    tg = aos.telegram
    await tg.start()
    try:
        st = await tg.status()
        while st["state"] != "ready":
            try:
                if st["state"] in ("need_credentials", "logged_out", "offline"):
                    api_id = api_hash = None
                    if not st.get("has_credentials"):
                        print("api_id va api_hash: https://my.telegram.org → API development tools")
                        api_id, api_hash = input("api_id: ").strip(), input("api_hash: ").strip()
                    st = await tg.login_start(input("Telefon (+998...): "), api_id, api_hash)
                elif st["state"] == "code_sent":
                    st = await tg.login_code(input("Telegram yuborgan kod: "))
                elif st["state"] == "need_email":
                    st = await tg.login_email(input("Telegram kirish uchun email so'rayapti. Email: "))
                elif st["state"] == "email_code_sent":
                    st = await tg.login_email_code(input(f"{st.get('email_pattern') or 'Email'}ga kelgan kod: "))
                elif st["state"] == "need_registration":
                    if st.get("terms"):
                        print(st["terms"])
                    st = await tg.register(input("Ism: "), input("Familiya (ixtiyoriy): "))
                elif st["state"] == "need_password":
                    hint = f" (ishora: {st['password_hint']})" if st.get("password_hint") else ""
                    st = await tg.login_password(getpass.getpass(f"2FA parol{hint}: "))
                else:
                    sys.exit(st.get("error") or f"Kutilmagan holat: {st['state']}")
            except LoginError as exc:
                print(f"Xato: {exc}")
                st = await tg.status()
        user = st.get("user") or {}
        print(f"Kirildi: {user.get('name')}. agentos.yaml da telegram.adapter: {tg.name} bo'lsin.")
    finally:
        await tg.stop()
        aos.db.close()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="agentos", description="Telegram Agent OS")
    p.add_argument("--config", help="agentos.yaml yo'li")
    p.add_argument("--home", help="ma'lumotlar papkasi (standart ~/.agentos)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="~/.agentos ni tayyorlash").set_defaults(fn=cmd_init)

    s = sub.add_parser("serve", help="API serverni ishga tushirish")
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    s.add_argument("--no-auth", action="store_true", help="tokensiz (faqat lokal sinov)")
    s.set_defaults(fn=cmd_serve)

    r = sub.add_parser("run", help="agentga topshiriq berish")
    r.add_argument("prompt")
    r.add_argument("--mode", choices=["ask", "work", "auto"], default="ask")
    r.add_argument("--context", nargs="*", help="chat id'lari")
    r.add_argument("-y", "--yes", action="store_true", help="tasdiqlarni avtomatik qabul qilish")
    r.set_defaults(fn=lambda a: asyncio.run(_run(a)))

    t = sub.add_parser("tools", help="tool'lar ro'yxati")
    t.add_argument("action", nargs="?", default="list", choices=["list"])
    t.set_defaults(fn=cmd_tools)

    k = sub.add_parser("skills", help="skill'lar")
    k.add_argument("action", nargs="?", default="list", choices=["list", "show", "new", "validate"])
    k.add_argument("name", nargs="?")
    k.add_argument("--dir", help="new: qaysi papkada")
    k.set_defaults(fn=cmd_skills)

    m = sub.add_parser("mcp", help="MCP server/host")
    m.add_argument("action", choices=["serve", "servers", "tools"])
    m.add_argument("name", nargs="?")
    m.add_argument("--http", help="serve: host:port (Streamable HTTP); berilmasa stdio")
    m.set_defaults(fn=lambda a: asyncio.run(_mcp(a)))

    v = sub.add_parser("providers", help="LLM profillari")
    v.add_argument("action", nargs="?", default="list", choices=["list", "test"])
    v.add_argument("name", nargs="?")
    v.set_defaults(fn=lambda a: asyncio.run(_providers(a)))

    g = sub.add_parser("telegram", help="Telegram akkaunt")
    g.add_argument("action", choices=["login"])
    g.set_defaults(fn=lambda a: asyncio.run(_telegram_login(a)))

    args = p.parse_args(argv)
    if args.cmd in ("skills",) and args.action in ("show", "new", "validate") and not args.name:
        p.error("skill nomi (yoki validate uchun papka) kerak")
    args.fn(args)


if __name__ == "__main__":
    main()
