Run cancellation during the first in-flight tool leaves all_messages() unresumable with a new prompt

### Initial Checks

- [x] I'm using the [latest version](https://github.com/pydantic/pydantic-ai/releases/latest) of Pydantic AI
- [x] I've searched for my issue in [the issue tracker](https://github.com/pydantic/pydantic-ai/issues) before opening this issue

### Description

When a run is cancelled while its first/only function tool is executing, before that tool produces a result, `RunCancelled.all_messages()` cannot be reused with a new user prompt.

The model has already produced a complete `ToolCallPart`, and the tool has started executing. Cancellation interrupts that execution, but the resulting history contains neither a matching `ToolReturnPart` nor a trailing `ModelRequest(state="interrupted")`.

Passing the returned history to a new run with a new prompt then raises:

```text
UserError: Cannot provide a new user prompt when the message history contains unprocessed tool calls.
```

### Minimal, Reproducible Example

```Python
import asyncio

from pydantic_ai import Agent, CancellationToken, RunCancelled
from pydantic_ai.models.test import TestModel

agent = Agent(TestModel(call_tools=["in_flight_tool"]))
tool_started = asyncio.Event()


@agent.tool_plain
async def in_flight_tool() -> None:
    tool_started.set()
    # Keep the tool in flight so cancellation timing is deterministic.
    await asyncio.Event().wait()


async def main() -> None:
    token = CancellationToken()
    task = asyncio.create_task(
        agent.run("start", cancellation_token=token)
    )

    await tool_started.wait()
    token.cancel()

    try:
        await task
    except RunCancelled as cancelled:
        history = cancelled.all_messages()

    print([
        (type(message).__name__, message.state)
        for message in history
    ])

    # RunCancelled.all_messages() is documented as resumable.
    await agent.run("next", message_history=history)


asyncio.run(main())
```

### Logfire Trace

_No response_

### Python, Pydantic AI & LLM client version

- Python: 3.12.13
- Pydantic AI: 2.37.0
- LLM provider SDK: N/A
