# @agentos/sdk (TypeScript)

```bash
cd sdk/typescript && npm install && npm run build
```

```ts
import { AgentOS } from '@agentos/sdk';

const client = new AgentOS({ baseUrl: 'http://127.0.0.1:8710', token });
const run = await client.runs.create('Kimga va\'da berganman?', { mode: 'ask' });
for await (const ev of client.runs.stream(run.id)) {
  if (ev.type === 'step.finished') console.log('✓', ev.data.step.title);
  if (ev.type === 'run.finished') console.log(ev.data.output);
}
```

Brauzer, Tauri va Node 18+ (`fetch` bor joyda) ishlaydi. To'liq ro'yxat: [docs/08-sdk.md](../../docs/08-sdk.md).
