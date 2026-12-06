Chinese Response Streaming Issue in Structured Output Example

## Issue Description

When testing the `structured_output.py` example (https://github.com/livekit/agents/blob/main/examples/voice_agents/structured_output.py) in the livekit-agents-playground , there is an inconsistency in how the chat streaming works between different languages in the response.

**Expected behavior:**
- The text response should be streamed incrementally to the frontend, matching the audio output speed regardless of language used.

**Current behavior:**
- When the LLM responds in English, the text appears as a proper stream in the agents-playground UI, with incremental updates matching the audio output.
- When the LLM responds with Chinese text, the entire response appears at once in the UI instead of streaming incrementally. The text is displayed as a complete block rather than following the audio output speed.

The issue is related to the output language only, not the input language. Even with English input, if the response contains Chinese, the streaming behavior is broken.

## Possible Root Causes

These are my speculations about potential causes of the issue:

1. The `process_structured_output` function in structured_output.py may have issues handling non-Latin characters in stream mode
2. The transcription system might not fully support streaming for non-Latin character sets like Chinese

I have not tested Chinese output in other examples yet, so I'm unsure whether this is specific to the structured_output.py implementation or if it's a broader issue with the transcription_node not supporting Chinese streaming at all.

## Reproduction Steps

1. Use the livekit-agents-playground to run the structured_output.py example
2. First, get the LLM to respond in English and observe the proper streaming behavior
3. Then prompt the LLM to respond in Chinese, and observe how the response text appears all at once
