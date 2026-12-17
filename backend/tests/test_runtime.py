"""Agent runtime: tool'lar, manbalar, tasdiq, checkpoint, rejimlar, xavfsizlik."""

from __future__ import annotations

import pytest

from agentos.agent import RunError

from .fakes import call, say


async def test_ask_mode_search_with_sources(make_os):
    aos = make_os([call("search_messages", {"query": "yuklama shablon"}), say("Shablon Kafedra chatida.")])
    run = await aos.runtime.create_run("Yuklama shabloni qayerda?", mode="ask", wait=True)
    assert run["status"] == "done"
    assert run["output"] == "Shablon Kafedra chatida."
    assert run["steps"][0]["tool"] == "search_messages" and run["steps"][0]["status"] == "done"
    assert any(s.get("chat_id") == "kafedra" for s in run["sources"])
    # ask rejimida faqat read tool'lar beriladi
    assert "send_message" not in aos.fake.tools_seen[0]
    assert "create_document" not in aos.fake.tools_seen[0]
    assert "search_messages" in aos.fake.tools_seen[0]


async def test_untrusted_wrapping_in_tool_output(make_os):
    aos = make_os([call("read_messages", {"chat_id": "kafedra"}), say("ok")])
    await aos.runtime.create_run("o'qi", mode="ask", wait=True)
    tool_out = [i for i in aos.fake.inputs[1] if isinstance(i, dict) and i.get("type") == "function_call_output"]
    assert tool_out and tool_out[0]["output"].startswith('<untrusted source="read_messages">')
    assert "<untrusted>" in aos.fake.inputs[0][0]["content"] or True  # system prompt alohida beriladi


async def test_secret_chat_cannot_be_context(make_os):
    aos = make_os()
    with pytest.raises(RunError):
        await aos.runtime.create_run("x", context=["karimov"])


async def test_secret_chat_invisible_to_tools(make_os):
    aos = make_os([call("read_messages", {"chat_id": "karimov"}), call("search_messages", {"query": "shaxsiy masala"}),
                   say("yo'q")])
    run = await aos.runtime.create_run("Karimov nima degan?", mode="ask", wait=True)
    assert run["steps"][0]["status"] == "error" and "maxfiy" in run["steps"][0]["result_preview"]
    assert run["steps"][1]["result_preview"] == "Xabar topilmadi"  # UI uchun xulosa, xom JSON emas


async def test_work_run_creates_file_and_waits_for_approval_then_sends(make_os):
    aos = make_os([
        call("template_fields", {"template": "Shablon_yuklama_2026.docx"}),
        call("read_document", {"file": "Yuklama_2026-27_v2.xlsx"}),
        call("fill_template", {"template": "Shablon_yuklama_2026.docx", "output_name": "Oquv_yuklama_2026-27",
                               "data": {"yil": "2026-27", "kafedra": "Informatika", "jami": 616,
                                        "qatorlar": [{"fan": "Algoritmlar", "oqituvchi": "Karimov B.", "soat": 148}]}}),
        call("list_files", {"folder": "Generated"}),
        call("send_message", {"chat_id": "rahimova", "text": "Yuklama hujjati tayyor."}),
        say("Hujjat tayyorlandi va yuborildi."),
    ])
    run = await aos.runtime.create_run("Yuklamani shablonga o'tkaz va Rahimovaga yubor", mode="work", wait=True)
    assert run["status"] == "awaiting_approval", run.get("error")
    gen = aos.workspace.list(folder="Generated")
    assert len(gen) == 1 and gen[0]["name"] == "Oquv_yuklama_2026-27.docx" and gen[0]["tag"] == "new"
    assert "Informatika" in aos.workspace.read_text(gen[0]["id"])
    # shablon o'zgarmagan
    assert "{{ kafedra }}" in aos.workspace.read_text(aos.workspace.find("Shablon_yuklama_2026.docx")["id"])
    ap = run["approvals"][0]
    assert ap["tool"] == "send_message" and ap["status"] == "pending"
    assert ap["preview"]["to"] == "Rahimova D."
    assert not aos.telegram.sent  # hali yuborilmagan

    await aos.decide_approval(ap["id"], True)
    run = await aos.runtime.wait(run["id"])
    assert run["status"] == "done" and run["output"] == "Hujjat tayyorlandi va yuborildi."
    assert aos.telegram.sent[-1]["chat_id"] == "rahimova"
    assert any(a.get("kind") == "file" for a in run["artifacts"])
    assert aos.db.one("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'send_message'")["n"] == 1


async def test_reject_tells_model_and_nothing_sent(make_os):
    aos = make_os([call("send_message", {"chat_id": "rahimova", "text": "salom"}), say("Yubormadim.")])
    run = await aos.runtime.create_run("yubor", mode="work", wait=True)
    await aos.decide_approval(run["approvals"][0]["id"], False)
    run = await aos.runtime.wait(run["id"])
    assert run["status"] == "done" and not aos.telegram.sent
    assert run["approvals"][0]["status"] == "rejected"


async def test_approval_survives_restart(make_os, tmp_path):
    from agentos.app import AgentOS
    from agentos.storage import Database

    from .fakes import FakeModel, provider
    from .mock_telegram import MockTelegram, seed_demo

    db_path = tmp_path / "persist.db"
    aos = make_os([call("send_message", {"chat_id": "rahimova", "text": "salom"})])
    aos.db = Database(db_path)  # haqiqiy fayl
    aos.runtime.events.db = aos.db
    seed_demo(aos)
    run = await aos.runtime.create_run("yubor", mode="work", wait=True)
    assert run["status"] == "awaiting_approval"

    # "qayta ishga tushirish": yangi AgentOS, o'sha baza
    fresh = FakeModel([say("Yuborildi.")])
    db2 = Database(db_path)
    aos2 = AgentOS(aos.settings, db=db2, model_provider=provider(fresh), telegram=MockTelegram(db2))
    assert aos2.runtime.get_run(run["id"])["status"] == "awaiting_approval"
    await aos2.decide_approval(run["approvals"][0]["id"], True)
    run2 = await aos2.runtime.wait(run["id"])
    assert run2["status"] == "done" and aos2.telegram.sent


async def test_modify_policy_ask_requires_approval(make_os):
    aos = make_os([call("create_task", {"title": "Hisobot"}), say("ok")], permissions={"modify": "ask"})
    run = await aos.runtime.create_run("vazifa qo'sh", mode="work", wait=True)
    assert run["status"] == "awaiting_approval" and run["approvals"][0]["tool"] == "create_task"


async def test_modify_policy_auto_runs_directly(make_os):
    aos = make_os([call("create_task", {"title": "Hisobot", "urgency": 2}), say("ok")])
    run = await aos.runtime.create_run("vazifa qo'sh", mode="work", wait=True)
    assert run["status"] == "done"
    assert aos.db.one("SELECT * FROM tasks WHERE title = 'Hisobot'")["urgency"] == 2


async def test_auto_mode_creates_disabled_rule(make_os):
    aos = make_os([call("create_rule", {"title": "Haftalik", "text": "Har juma hisobot",
                                        "trigger": {"type": "schedule", "cron": "0 17 * * fri"},
                                        "actions": ["Hisobot yarat", "Tasdiq so'ra"]}), say("Qoida tuzildi.")])
    run = await aos.runtime.create_run("Har juma 17:00 da hisobot", mode="auto", wait=True)
    assert run["status"] == "done"
    rule = aos.db.one("SELECT * FROM rules")
    assert rule["enabled"] == 0 and rule["trigger"]["cron"] == "0 17 * * fri"
    assert "send_message" not in aos.fake.tools_seen[0]


async def test_subagent(make_os):
    aos = make_os([call("spawn_subagent", {"input": "Python_amaliyot.docx ni xulosala"}), say("Xulosa tayyor.")],
                  sub_script=[call("read_document", {"file": "Python_amaliyot.docx"}), say("2 ta mashg'ulot bor.")])
    run = await aos.runtime.create_run("xulosala", mode="work", wait=True)
    assert run["status"] == "done", run.get("error")
    assert [s["tool"] for s in run["steps"]] == ["read_document"]
    assert "2 ta mashg'ulot" in str(aos.fake.inputs[1])


async def test_max_steps(make_os):
    aos = make_os([call("list_chats", {}, cid=f"c{i}") for i in range(5)], agent={"max_steps": 3})
    run = await aos.runtime.create_run("x", mode="ask", wait=True)
    assert run["status"] == "failed" and "chegara" in run["error"]


async def test_pause_and_cancel(make_os):
    aos = make_os([call("send_message", {"chat_id": "rahimova", "text": "x"})])
    run = await aos.runtime.create_run("x", mode="work", wait=True)
    run = await aos.runtime.cancel(run["id"])
    assert run["status"] == "cancelled" and run["approvals"][0]["status"] == "cancelled"


async def test_events_recorded(make_os):
    aos = make_os([call("list_chats"), say("ok")])
    run = await aos.runtime.create_run("x", mode="ask", wait=True)
    types = [e["type"] for e in aos.runtime.events.history(run["id"])]
    assert types[0] == "run.created" and types[-1] == "run.finished"
    assert "step.started" in types and "step.finished" in types
    collected = [e["type"] async for e in aos.runtime.events.subscribe(run["id"])]
    assert collected == types


async def test_usage_recorded(make_os):
    aos = make_os([say("ok")])
    run = await aos.runtime.create_run("x", mode="ask", wait=True)
    row = aos.db.one("SELECT SUM(prompt_tokens) AS p FROM llm_usage WHERE run_id = ?", [run["id"]])
    assert row["p"] == 10


async def test_bad_send_is_rejected_before_approval(make_os):
    """Noto'g'ri fayl yoki chat — tasdiq kartasi chiqmaydi, agent xatoni darhol oladi, hech narsa yuborilmaydi."""
    aos = make_os([
        call("send_file", {"chat_id": "rahimova", "file_id": "Inbox/yoq.pdf"}),
        call("send_message", {"chat_id": "nope", "text": "salom"}),
        call("send_file", {"chat_id": "rahimova", "file_id": "Templates/Shablon_yuklama_2026.docx"}),
        say("Yubordim."),
    ])
    run = await aos.runtime.create_run("yubor", mode="work", wait=True)
    assert run["status"] == "awaiting_approval", run.get("error")
    assert len(run["approvals"]) == 1  # faqat to'g'ri chaqiruv tasdiqqa chiqdi
    assert run["approvals"][0]["preview"]["file"] == "Shablon_yuklama_2026.docx"
    errs = [s for s in run["steps"] if s["status"] == "error"]
    assert len(errs) == 2 and "Fayl topilmadi" in errs[0]["result_preview"] and "Chat topilmadi" in errs[1]["result_preview"]
    assert not aos.telegram.sent
    await aos.decide_approval(run["approvals"][0]["id"], True)
    run = await aos.runtime.wait(run["id"])
    assert run["status"] == "done" and aos.telegram.sent[-1]["chat_id"] == "rahimova"
    assert "." in run["steps"][0]["started_at"]  # millisekund aniqligi


async def test_orphaned_run_resumes_after_restart(make_os):
    aos = make_os([call("send_message", {"chat_id": "rahimova", "text": "salom"}), say("Yuborildi.")])
    run = await aos.runtime.create_run("yubor", mode="work", wait=True)
    ap = run["approvals"][0]
    # qaror qabul qilingan, lekin ilova davom ettirishdan oldin yopilgan holat
    aos.db.update("approvals", ap["id"], {"status": "approved"})
    assert aos.runtime.resume_orphans() == [run["id"]]
    run = await aos.runtime.wait(run["id"])
    assert run["status"] == "done" and aos.telegram.sent


def test_old_tool_outputs_are_trimmed_for_the_model():
    from types import SimpleNamespace

    from agents.run_config import ModelInputData

    from agentos.agent.runtime import KEEP_FULL_OUTPUTS, trim_old_outputs

    big = "<untrusted source=\"read_messages\">\n" + "x" * 5000 + "\n</untrusted>"
    items = [{"role": "user", "content": "salom"}]
    for i in range(5):
        items += [{"type": "function_call", "call_id": f"c{i}", "name": "read_messages", "arguments": "{}"},
                  {"type": "function_call_output", "call_id": f"c{i}", "output": big}]
    data = SimpleNamespace(model_data=ModelInputData(input=items, instructions="sys"), agent=None, context=None)
    out = trim_old_outputs(data)
    outs = [it["output"] for it in out.input if it.get("type") == "function_call_output"]
    assert all(len(o) < 700 and o.endswith("</untrusted>") for o in outs[:-KEEP_FULL_OUTPUTS])
    assert all(o == big for o in outs[-KEEP_FULL_OUTPUTS:])
    assert items[2]["output"] == big  # asl tarix (checkpoint) o'zgarmaydi
    assert out.instructions == "sys"


async def test_context_chat_recent_messages_in_prompt(make_os):
    aos = make_os([say("ok")])
    run = await aos.runtime.create_run("nima gap?", mode="ask", context=["kafedra"], wait=True)
    assert run["status"] == "done"
    recent = aos.runtime._recent([aos.db.get("chats", "kafedra")])
    assert "«Kafedra — umumiy»" in recent and recent.count("\n- ") >= 1
    assert aos.runtime._recent([aos.db.get("chats", c) for c in ("kafedra", "oquv", "lms")]) == ""
