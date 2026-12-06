[Bug] Gemini image inputs are always sent as image/jpeg

### Description

When using Gemini with an image URL, Agno's format_image_for_message() always sets mime_type to image/jpeg. This breaks WebP images because the bytes are still WebP.

### Steps to Reproduce

1. Create an Agno Gemini agent.
2. Pass an Image with a WebP URL, for example:
   https://www.gstatic.com/webp/gallery/1.webp
3. Run the agent with that image.
4. Inspect the generated Gemini Part.

### Agent Configuration (if applicable)

```python
from agno.media import Image
from agno.utils.gemini import format_image_for_message

item = format_image_for_message(Image(url="https://www.gstatic.com/webp/gallery/1.webp"))
print(item["mime_type"])  # image/jpeg
# The decoded item["data"] starts with RIFF....WEBPVP8
```

Agno: 2.6.20 (also reproduced on current main)
Provider: Gemini / Vertex AI

### Expected Behavior

The MIME type should match the actual image format, e.g. image/webp, so Gemini can process the image successfully.

### Actual Behavior

The request contains WebP bytes but is labeled image/jpeg. Gemini/Vertex via ZenMux returns 400 invalid_params for this request.

### Screenshots or Logs (if applicable)

```text
Image response: 200 image/webp
Decoded bytes: RIFF....WEBPVP8
Generated MIME type: image/jpeg
```

### Environment

```markdown
- OS: Linux
- Python: 3.13
- Agno: 2.6.20
- google-genai: installed via project lockfile
- Model: Gemini 3.1 Flash Lite via Vertex AI
```

### Possible Solutions (optional)

Use the image's declared/ detected MIME type instead of hard-coding image/jpeg (including URL, filepath, and raw bytes paths).

### Additional Context

The same code path works for JPEG images, so this is easy to miss unless WebP is covered by tests. Gemini supports image/webp.