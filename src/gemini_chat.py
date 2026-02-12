# utils/gemini_chat.py

import os
from typing import List, Dict, Optional, Any
from types import SimpleNamespace

# === Gemini / Vertex AI ===
from vertexai.generative_models import GenerativeModel
import vertexai
from google.oauth2 import service_account


# ---------------------------------------------------------------------
# Response Wrapper (unchanged)
# ---------------------------------------------------------------------
class LLMResponse:
    def __init__(self, content: str, raw: Any, status_code: int):
        self.content = content
        self.raw = raw
        self.status_code = status_code

    def __repr__(self):
        return f"LLMResponse(status_code={self.status_code}, content={self.content!r})"


# ---------------------------------------------------------------------
# Gemini Chat Wrapper (REPLACES OllamaChat)
# ---------------------------------------------------------------------
class GeminiChat:
    """
    Gemini chat wrapper that mimics the OllamaChat interface.
    All methods return LLMResponse for compatibility.
    """

    def __init__(
        self,
        model: str = "gemini-2.0-flash-001",
        temperature: float = 0.0,
        top_p: float = 1.0,
        top_k: int = 40,
        max_output_tokens: int = 2048,
        credentials_path: Optional[str] = None,
        project_id: Optional[str] = None,
        region: str = "us-central1",
    ):
        self.model_name = model
        self.temperature = temperature
        self.top_p = top_p
        self.top_k = top_k
        self.max_output_tokens = max_output_tokens

        # Load credentials and init Vertex AI
        credentials_path = (
            credentials_path
            or os.getenv("VERTEX_CREDENTIALS", r"D:/text2sql/text2sql/src/credentials.json")
        )

        project_id = project_id or os.getenv("VERTEX_PROJECT_ID","interactive-ai-01-454009")
        region = region or os.getenv("VERTEX_REGION", "us-central1")

        if not project_id:
            raise ValueError("Missing VERTEX_PROJECT_ID environment variable.")

        vertexai.init(
            project=project_id,
            location=region,
            credentials=service_account.Credentials.from_service_account_file(credentials_path)
        )

        # Initialize Gemini model
        self.model = GenerativeModel(self.model_name)

    # ------------------------------------------------------------------
    def _wrap(self, text, raw=None):
        """Wrap into LLMResponse for compatibility."""
        # return LLMResponse(
        #     content=text.strip() if isinstance(text, str) else str(text),
        #     raw=raw,
        #     status_code=200
        # )
        res = text.strip() if isinstance(text, str) else str(text)
        return res

    # ------------------------------------------------------------------
    def invoke(self, prompt: str, max_tokens: Optional[int] = None, temperature: Optional[float] = None):
        """Single-prompt inference (same signature as OllamaChat.invoke)."""
        try:
            response = self.model.generate_content(
                prompt,
                generation_config={
                    "temperature": temperature if temperature is not None else self.temperature,
                    "top_p": self.top_p,
                    "top_k": self.top_k,
                    "max_output_tokens": max_tokens or self.max_output_tokens,
                }
            )

            output = response.text
            return self._wrap(output, raw=response)

        except Exception as e:
            return self._wrap(f"[Gemini Error] {e}", raw=str(e))

    # ------------------------------------------------------------------
    def __call__(self, prompt: str, max_tokens: int = 1024, temperature: float = 0.0) -> str:
        """Return only text (string)."""
        resp = self.invoke(prompt, max_tokens=max_tokens, temperature=temperature)
        return resp.content

    # ------------------------------------------------------------------
    def chat(self, messages: List[Dict[str, str]], max_tokens: int = 1024, temperature: float = 0.0) -> str:
        """
        Chat inference: takes list of messages (system/user).
        Gemini supports multi-turn chat.
        """
        try:
            # Convert [{"role": "...", "content": "..."}] → Gemini-style prompt
            conversation = ""
            for m in messages:
                role = m.get("role", "user")
                content = m.get("content", "")
                conversation += f"{role}: {content}\n"

            response = self.model.generate_content(
                conversation,
                generation_config={
                    "temperature": temperature,
                    "top_p": self.top_p,
                    "top_k": self.top_k,
                    "max_output_tokens": max_tokens,
                }
            )

            return response.text.strip()

        except Exception as e:
            return f"[Gemini Chat Error] {e}"

    # ------------------------------------------------------------------
    def generate_from_system_and_user(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """Compatibility helper."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return self.chat(messages, **kwargs)


# ---------------------------------------------------------------------
# init_llm() — drop-in replacement
# ---------------------------------------------------------------------
def init_llm(model: str = "gemini-2.0-flash-001") -> GeminiChat:
    """
    Factory function replacing the Ollama init_llm().
    Reads environment variables:

      - VERTEX_PROJECT_ID
      - VERTEX_REGION
      - VERTEX_CREDENTIALS
    """
    try:
        chat = GeminiChat(model=model)
        return chat
    except Exception as e:
        raise RuntimeError(f"Failed to initialize Gemini LLM: {e}")
