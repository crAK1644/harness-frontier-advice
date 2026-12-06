Discord: automatic compaction notices are delivered with `sendProgress: false`

### Bug Description

With Discord enabled and `channels.sendProgress: false`, automatic idle compaction still sends two standalone messages:

- `Compressing context…`
- `Context compacted.`

Ordinary progress messages are correctly suppressed. Routine internal maintenance still interrupts the chat, particularly after scheduled turns. The desired change is notification control, not disabling compaction.

### Steps to Reproduce

1. Enable Discord and set the relevant configuration below. Ensure there is no channel-specific override enabling progress.
2. Build sufficient conversation history for idle compaction and leave that session idle beyond `idleCompactAfterMinutes`.
3. Observe separate start and completion messages in Discord despite progress being disabled.

I also reproduced the dispatcher behavior without Discord/network delivery using an isolated archive of upstream commit `92a297a6c851a7eeba7cc3e77ad27f19079a36b4`. Python was started with `-S` and the upstream source plus dependency directory explicitly added to `sys.path`, avoiding local `.pth` extensions. A captured outbound destination with `send_progress=False` received `ContextCompactionEvent(started/succeeded)` but did not receive a normal `ProgressEvent`. This isolates the filtering behavior; it is not a claim of an unmodified-upstream live Discord test.

Minimal reproduction against that upstream source:

```python
import asyncio
from collections import OrderedDict
from types import SimpleNamespace
from nanobot.channels.manager import ChannelManager
from nanobot.bus.queue import MessageBus
from nanobot.bus.outbound_events import (
    ProgressEvent, ContextCompactionEvent, outbound_message_for_event,
)

async def main():
    manager = ChannelManager.__new__(ChannelManager)
    manager.bus = MessageBus()
    manager.channels = {"discord": SimpleNamespace(
        send_progress=False, send_tool_hints=False, show_reasoning=False,
    )}
    manager._origin_reply_fingerprints = OrderedDict()
    captured, done = [], asyncio.Event()

    async def capture(channel, msg):
        captured.append(msg.content)
        if len(captured) == 2:
            done.set()

    manager._queue_outbound = capture
    for event in [
        ProgressEvent(content="ordinary progress"),
        ContextCompactionEvent(compaction_id="test", phase="started"),
        ContextCompactionEvent(compaction_id="test", phase="succeeded"),
    ]:
        await manager.bus.publish_outbound(outbound_message_for_event(
            channel="discord", chat_id="test", event=event,
        ))
    task = asyncio.create_task(manager._dispatch_outbound_loop())
    await asyncio.wait_for(done.wait(), 5)
    task.cancel()
    await task
    print(captured)

asyncio.run(main())
```

### Expected Behavior

Allow automatic compaction to continue without routine Discord notifications when an operator opts out. Honoring `sendProgress: false`, or providing a separately documented compaction-notification setting, would both address the use case. The exact configuration design is up to maintainers. Manual `/compact` feedback and actionable failures can be considered separately.

### Relevant Logs

```shell
# Isolated upstream dispatcher reproduction:
ordinary progress suppressed; captured: ['Compressing context…', 'Context compacted.']

# Sanitized observed gateway log, identifiers replaced:
2026-09-09 01:15:34 | INFO | Idle-session compact for discord:REDACTED: archived=5, visible=1, retained=98, summary=True
```

### nanobot Version

0.3.0, local deployment revision `82a5cb72277469586aca4bc2d83f8e15a458be95`, based on upstream `92a297a6c851a7eeba7cc3e77ad27f19079a36b4`.

### Python Version

3.12

### Operating System

Linux

### Channel / Platform

Discord

### LLM Provider

Other: OpenAI Codex (`openai_codex`). The isolated dispatcher reproduction is provider-independent.

### Configuration (Optional)

```json
{
  "channels": {
    "sendProgress": false,
    "sendToolHints": false,
    "discord": { "enabled": true, "streaming": false }
  },
  "agents": {
    "defaults": { "idleCompactAfterMinutes": 15 }
  }
}
```

This is only the relevant subset; credentials and routing configuration are omitted.

### Additional Context

The observed deployment includes a local Honcho integration and an inbound Discord thread-routing extension. Its `nanobot/channels/manager.py` and `nanobot/bus/outbound_events.py` are byte-for-byte identical to the upstream base. The isolated reproduction excludes those local extensions.

`ContextCompactionEvent` is distinct from `ProgressEvent`, while `_dispatch_outbound_loop` applies the progress setting to `ProgressEvent` only. The compaction event has nonempty fallback text and reaches the channel.

Related:
- #5656 introduced visible compaction lifecycle events and was merged September 5.
- #5706 proposes replacing two Telegram notices with one edited message. It is Telegram-only and does not provide an opt-out for Discord.

I did not find an existing report specifically covering Discord compaction notices and `sendProgress: false` during the duplicate search. No local nanobot patch is proposed here.
