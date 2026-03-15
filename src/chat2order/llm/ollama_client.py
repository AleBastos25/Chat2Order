import ollama  # type: ignore[import]

from ..config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT


class OllamaClient:
    def __init__(self, base_url=None, model=None, timeout=None):
        env_base_url = OLLAMA_BASE_URL
        env_model = OLLAMA_MODEL
        env_timeout = OLLAMA_TIMEOUT

        self.base_url = (base_url or env_base_url).rstrip("/")
        self.model = model or env_model
        try:
            self.timeout = float(timeout if timeout is not None else env_timeout)
        except (TypeError, ValueError):
            self.timeout = 10.0

        self._client = ollama.Client(host=self.base_url)
        try:
            resp = self._client.list()
            models_list = getattr(resp, "models", []) or []
            names = [getattr(m, "model", m) for m in models_list]
            if self.model not in names:
                print(f"Ollama: model '{self.model}' not found (config). Available: {names or 'none'}. Run: ollama pull {self.model}")
        except Exception:
            print(f"Ollama: could not list models. Using '{self.model}'.")

    def generate(self, prompt, system_prompt=None):
        """
        Call the model via the python `ollama` client and return the raw text response.
        """
        full_prompt = prompt
        if system_prompt:
            full_prompt = f"{system_prompt}\n\n{prompt}"

        try:
            result = self._client.generate(
                model=self.model,
                prompt=full_prompt,
                options={"temperature": 0},
            )
        except Exception:
            return ""

        text = result.get("response")
        return text if isinstance(text, str) else ""

