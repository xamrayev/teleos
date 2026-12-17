# 07. MCP (Model Context Protocol)

Agent OS MCP bilan uch rolda ishlaydi. Server tomoni uchun rasmiy `mcp` Python SDK (2.x), tashqi serverlarga ulanish uchun `openai-agents` ning `MCPServerStdio` va `MCPServerStreamableHttp` sinflari ishlatiladi.

Tayyor Telegram MCP serverini ([chigwell/telegram-mcp](https://github.com/chigwell/telegram-mcp)) ham tashqi server sifatida ulash mumkin.

## 1. MCP Client va Host: tashqi serverlarni ulash

Agent tashqi MCP serverlarining tool'larini ishlatadi. Masalan: fayl tizimi, Google Drive, GitHub, ma'lumotlar bazasi.

```yaml
mcp:
  servers:
    filesystem:
      transport: stdio
      command: npx
      args: ["-y", "@modelcontextprotocol/server-filesystem", "/home/men/Hujjatlar"]
      permission: read          # bu serverning barcha tool'lari uchun daraja
    github:
      transport: http
      url: https://example.com/mcp
      headers: { Authorization: "Bearer ${GITHUB_TOKEN}" }
      permission: external
      tools:                    # tool bo'yicha aniqlik
        search_issues: read
        create_issue: external
      enabled: true
```

**Host vazifalari:**
- serverlarni ishga tushirish, ulash va qayta ulash;
- `tools/list` natijasini reyestrga `mcp__<server>__<tool>` nomi bilan qo'shish;
- ruxsatni qo'llash: sozlanmagan bo'lsa, standart daraja `external`, ya'ni tasdiq bilan;
- MCP natijalarini `<untrusted>` deb belgilash (prompt injection himoyasi);
- har bir chaqiruvni `audit_log` ga yozish;
- ulanish xatosini `status: error` bilan ko'rsatish (ilova ishlashda davom etadi).

Tashqi serverlarning `resources` va `prompts` larini o'qish — reja (V0.3).

**Boshqaruv:**

```bash
agentos mcp servers            # ro'yxat va holat
agentos mcp tools filesystem   # server tool'lari
```

Yoqish/o'chirish: `POST /v1/mcp/servers/{name}/enable | disable | reconnect` (SDK: `client.mcp.enable(...)`).

## 2. O'z MCP serverimiz (`mcp` 2.x `MCPServer`): Agent OS'ni boshqa agentlarga ochish

Agent OS o'zi ham MCP server bo'la oladi. Shunda Claude Desktop, Claude Code, Cursor yoki boshqa MCP mijozlari foydalanuvchining Telegram'i va workspace'i bilan ishlay oladi.

```bash
agentos mcp serve                 # stdio
agentos mcp serve --http :8765    # Streamable HTTP
```

Claude Desktop yoki Claude Code uchun sozlama:

```json
{
  "mcpServers": {
    "agentos": { "command": "agentos", "args": ["mcp", "serve"] }
  }
}
```

**Ochiladigan narsalar:**

| Turi | Nomi |
|---|---|
| Tools | Reyestrdagi barcha tool'lar: `search_messages`, `read_document`, `create_document`, `list_tasks`, `send_message`... |
| Tools | `run_agent(prompt, mode)` — ichki agentga topshiriq berish |
| Resources | `agentos://chats`, `agentos://chats/{id}/messages`, `agentos://tasks` (maxfiy chatlar yo'q) |
| Prompts | Har bir skill prompt sifatida: `skill-<name>` |

**Xavfsizlik:**
- `external` tool'lar MCP orqali chaqirilganda ham Agent OS'ning tasdiq navbatiga tushadi. Foydalanuvchi ilovada tasdiqlaguncha javob kutadi (5 daqiqa, keyin rad).
- Server faqat ro'yxatdagi darajalardagi tool'larni ochadi: `mcp_server.expose` (standart: read, prepare).
- HTTP rejimi faqat `127.0.0.1` da tavsiya etiladi; token tekshiruvi (`mcp_server.token`) — reja (V0.3).

```yaml
mcp_server:
  expose: [read, prepare]        # qaysi darajadagi tool'lar ochiladi
  allow_external: false          # true bo'lsa, external ham (tasdiq bilan)
  token: ${AGENTOS_MCP_TOKEN}
```

## 3. MCP orqali kengaytirish

Yangi integratsiya qo'shish uchun yadroni o'zgartirish shart emas. MCP server yozish yoki tayyorini ulash kifoya. Qachon nima tanlanadi:
- **Skill:** «qanday qilish kerak» haqidagi bilim.
- **MCP:** yangi tashqi tizimga kirish.
