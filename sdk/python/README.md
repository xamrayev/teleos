# agentos-sdk (Python)

```bash
pip install -e sdk/python
```

```python
from agentos_sdk import AgentOS

client = AgentOS()  # http://127.0.0.1:8710, token: ~/.agentos/token yoki AGENTOS_TOKEN
run = client.runs.run("Yuklama shabloni qayerda?", mode="ask")
print(run["output"], run["sources"])

# Ish rejimi: tasdiqlarni kod hal qiladi
run = client.runs.run("Hisobotni tayyorla va Rahimovaga yubor", mode="work",
                      on_approval=lambda ev: input(f"{ev.data['tool']} {ev.data['preview']} [y/N] ") == "y")
```

Asinxron: `AsyncAgentOS` — bir xil bo'limlar, `await` bilan; `async for ev in client.runs.stream(run_id)`.
To'liq ro'yxat: [docs/08-sdk.md](../../docs/08-sdk.md).
