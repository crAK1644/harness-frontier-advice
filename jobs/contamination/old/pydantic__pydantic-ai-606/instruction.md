Cannot process return type annotations for pydantic types

I did a follow up experiment on this issue https://github.com/pydantic/pydantic-ai/issues/134

And changed the get_location tool to have a docstring

```python
@agent_pydantic_output_tool.tool
def get_location(ctx: RunContext[None], place_name: str) -> Location:
    """Gets the lattitude and longitude of a location.
    
    Args:
        place_name: The name of the place to get location for.

    Returns:
        The location information.
    """
    return Location(latitude=36.53, longitude=-116.93)
```

This causes a warning.

```
WARNING:griffe:<module>:7: No type or annotation for returned value 1
```

Is this expected?

How are the docstrings and return type annotations used by pydantic in tool call results? Is it better to convert the return type into simpler types for tools?