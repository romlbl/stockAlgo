import logging

import httpx
from pydantic import BaseModel

log = logging.getLogger(__name__)
# saturé, quota épuisé ou modèle retiré : on passe au suivant
SWITCH = {404, 429, 500, 502, 503, 504}


class Gemini:
    def __init__(self, key: str, model: str, transport: httpx.BaseTransport | None = None,
                 fallbacks: tuple[str, ...] | list[str] = ()):
        self.models = list(dict.fromkeys([model, *fallbacks]))
        self.model = model  # modèle qui a donné la dernière réponse
        self.unavailable: set[str] = set()  # écartés jusqu'à la fin du passage
        self.http = httpx.Client(base_url="https://generativelanguage.googleapis.com/v1beta",
                                 headers={"x-goog-api-key": key}, timeout=300, transport=transport)

    def ask(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json",
                                 "responseJsonSchema": schema.model_json_schema()},
        }
        for model in [m for m in self.models if m not in self.unavailable]:
            for attempt in (1, 2):
                try:
                    response = self.http.post(f"/models/{model}:generateContent", json=body)
                except httpx.TransportError as exc:
                    reason = type(exc).__name__
                else:
                    if response.status_code not in SWITCH:
                        response.raise_for_status()  # clé ou requête invalide : inutile de changer
                        parts = response.json()["candidates"][0]["content"]["parts"]
                        self.model = model
                        return schema.model_validate_json(
                            "".join(p.get("text", "") for p in parts if not p.get("thought")))
                    reason = response.status_code
                    if reason in {404, 429}:
                        break  # réessayer le même ne sert à rien
                log.warning("%s : %s (essai %d)", model, reason, attempt)
            log.warning("%s écarté pour ce passage (%s)", model, reason)
            self.unavailable.add(model)
        raise RuntimeError("Aucun modèle Gemini disponible, réessaie plus tard")
