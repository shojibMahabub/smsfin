from __future__ import annotations

MODELS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash"]


class GeminiClient:
    def __init__(self, api_key: str, model: str | None = None):
        from google import genai
        from google.genai import types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=45000))
        self._models = [model] if model else list(MODELS)
        self.failures = 0  # consecutive failed ask() calls; lets callers stop hammering a down API

    def ask(self, prompt: str) -> str:
        last = None
        for m in self._models:
            try:
                r = self._client.models.generate_content(model=m, contents=prompt)
                self.failures = 0
                self._models = [m] + [x for x in self._models if x != m]
                return (r.text or "").strip()
            except Exception as e:  # try the next model
                last = e
        self.failures += 1
        raise last
