`GoogleProvider()` overload rejects its environment-key call pattern

`GoogleProvider` resolves `GOOGLE_API_KEY` (and the legacy `GEMINI_API_KEY`) when `api_key` is omitted, but its public overload requires `api_key: str`. This rejects a supported call pattern during type checking.

```python
import os
from pydantic_ai.providers.google import GoogleProvider

os.environ["GOOGLE_API_KEY"] = "..."
provider = GoogleProvider()  # currently a Pyright error
```

Expected: the constructor overload permits `api_key` to be omitted, matching the existing runtime behavior.

No runtime behavior change is proposed.