Parallel function calling broken on Vertex Gemini

If multiple function calls are made in a single response from Gemini, we're replying to it with one `content` per `functionResponse` instead of 1 `part` per `functionResponse`. This generates a 400 from Vertex with:

```json
{
  "error": {
    "code": 400,
    "message": "Please ensure that the number of function response parts should be equal to number of function call parts of the function call turn.",
    "status": "INVALID_ARGUMENT"
  }
}
```

Here's the only place I could find a [clear usage example](https://cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling#rest_1) in the Vertex docs.

Here's an MRE that fails consistently:

```python
# /// script
# dependencies = [
#   "pydantic-ai"
# ]
# ///


from pydantic_ai import Agent, RunContext
from pydantic_ai.models.vertexai import VertexAIModel

agent = Agent(
    model=VertexAIModel(
        model_name='gemini-1.5-flash',
        service_account_file='/path/to/service_account_file.json',
    )
)


@agent.tool
def fetch_weather(_ctx: RunContext[None], city: str) -> str:
    return f'The weather in {city} is sunny.'


def main():
    prompt = "What's the weather in Paris, Tokyo, and New York?"
    result = agent.run_sync(prompt, model_settings={'temperature': 0.0})

    # Expect error here
    #     pydantic_ai.exceptions.UnexpectedModelBehavior: Unexpected response from gemini 400, body:
    # {
    #   "error": {
    #     "code": 400,
    #     "message": "Please ensure that the number of function response parts should be equal to number of function call parts of the function call turn.",
    #     "status": "INVALID_ARGUMENT"
    #   }
    # }

    print('=== Final Result ===')
    print(result.data)


if __name__ == '__main__':
    main()
```

Happy New Year, love the library! :)