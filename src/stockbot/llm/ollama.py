import json

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed


class Ollama:
    def __init__(self, url: str, model: str, transport: httpx.BaseTransport | None = None):
        self.model = model
        self.http = httpx.Client(base_url=url, timeout=600, transport=transport)

    @retry(retry=retry_if_exception_type(httpx.ConnectError),  # le conteneur démarre
           stop=stop_after_attempt(15), wait=wait_fixed(2), reraise=True)
    def ensure_model(self) -> None:
        if self.http.post("/api/show", json={"model": self.model}).status_code == 404:
            self.http.post("/api/pull", json={"model": self.model, "stream": False},
                           timeout=None).raise_for_status()

    def chat_json(self, system: str, user: str, schema: dict) -> dict:
        response = self.http.post("/api/chat", json={
            "model": self.model, "stream": False, "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        response.raise_for_status()
        return json.loads(response.json()["message"]["content"])
