from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from app.repositories.ai_assistant_repository import AIAssistantRepository
from app.services.exceptions import ValidationError
from config import settings


class OpenRouterClient:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: int | None = None,
    ):
        self.api_key = api_key if api_key is not None else settings.OPENROUTER_API_KEY
        self.model = model or settings.OPENROUTER_MODEL
        self.base_url = (base_url or settings.OPENROUTER_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.OPENROUTER_TIMEOUT_SECONDS

    def chat(self, messages: list[dict[str, str]], max_tokens: int = 700, temperature: float = 0.2) -> str:
        if not self.api_key:
            raise ValidationError("Chưa cấu hình OPENROUTER_API_KEY trong file .env")

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": settings.OPENROUTER_APP_NAME,
        }
        if settings.OPENROUTER_SITE_URL:
            headers["HTTP-Referer"] = settings.OPENROUTER_SITE_URL

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise ValidationError(f"OpenRouter trả về lỗi {exc.code}: {self._extract_error_message(detail)}") from exc
        except urllib.error.URLError as exc:
            raise ValidationError(f"Không kết nối được OpenRouter: {exc.reason}") from exc
        except TimeoutError as exc:
            raise ValidationError("OpenRouter phản hồi quá lâu, vui lòng thử lại") from exc

        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ValidationError("OpenRouter trả về dữ liệu không hợp lệ") from exc

    def _extract_error_message(self, detail: str) -> str:
        if not detail:
            return "Không có thông tin lỗi"
        try:
            payload = json.loads(detail)
        except json.JSONDecodeError:
            return detail[:300]

        error = payload.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error)
        return str(error or payload)[:300]


class AIAssistantService:
    def __init__(
        self,
        assistant_repository: AIAssistantRepository | None = None,
        openrouter_client: OpenRouterClient | None = None,
    ):
        self.assistant_repository = assistant_repository or AIAssistantRepository()
        self.openrouter_client = openrouter_client or OpenRouterClient()

    def get_business_snapshot(self) -> dict[str, Any]:
        return self.assistant_repository.fetch_business_snapshot()

    def ask(self, question: str) -> dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValidationError("Vui lòng nhập câu hỏi cho AI Assistant")

        snapshot = self.get_business_snapshot()
        answer = self.openrouter_client.chat(self._messages(question, snapshot))
        return {
            "question": question,
            "answer": answer,
            "context": snapshot,
            "model": self.openrouter_client.model,
        }

    def _messages(self, question: str, snapshot: dict[str, Any]) -> list[dict[str, str]]:
        context_json = json.dumps(snapshot, ensure_ascii=False, indent=2)
        return [
            {
                "role": "system",
                "content": (
                    "Bạn là AI Assistant cho phần mềm POS siêu thị mini. "
                    "Chỉ trả lời dựa trên dữ liệu MySQL đã được cung cấp trong JSON. "
                    "Không bịa số liệu, không tự giả định bảng/cột khác. "
                    "Nếu dữ liệu không đủ để kết luận, hãy nói rõ. "
                    "Trả lời tiếng Việt, ngắn gọn, có số liệu cụ thể và gợi ý hành động khi phù hợp."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Câu hỏi người dùng: {question}\n\n"
                    "Dữ liệu MySQL tổng hợp dạng JSON:\n"
                    f"{context_json}"
                ),
            },
        ]
