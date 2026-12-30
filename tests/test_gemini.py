import httpx
from pydantic import BaseModel

from stockbot.llm.gemini import Gemini


class Answer(BaseModel):
    a: int


def test_switches_model_and_remembers():
    calls = []

    def handler(request):
        calls.append(request.url.path.split("/")[-1].split(":")[0])
        if calls[-1] == "busy":
            return httpx.Response(503)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]})

    llm = Gemini("k", "busy", httpx.MockTransport(handler), fallbacks=["free"])
    assert llm.ask("s", "u", Answer).a == 1
    llm.ask("s", "u", Answer)
    assert calls == ["busy", "busy", "free", "free"] and llm.model == "free"
