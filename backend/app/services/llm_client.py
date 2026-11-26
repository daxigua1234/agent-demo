"""LLM 客户端封装，基于 OpenAI 兼容接口调用 Qwen。"""

import asyncio
import logging
from typing import TypedDict

import openai
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.core.config import settings

logger = logging.getLogger(__name__)

INPUT_PRICE_PER_1K: float = 0.02
OUTPUT_PRICE_PER_1K: float = 0.06


class TokenUsage(TypedDict, total=False):
    """流式响应末尾返回的 token 用量。"""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class LLMResult(TypedDict):
    """一次对话调用的聚合结果。"""

    content: str
    reasoning_content: str
    usage: TokenUsage | None


class LLMCallError(Exception):
    """LLM 调用失败（网络异常、鉴权失败、未配置密钥等）。"""


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    """按 ¥0.02/千输入 token、¥0.06/千输出 token 估算费用（单位：元）。"""
    input_cost: float = prompt_tokens / 1_000 * INPUT_PRICE_PER_1K
    output_cost: float = completion_tokens / 1_000 * OUTPUT_PRICE_PER_1K
    return round(input_cost + output_cost, 6)


class LLMClient:
    """Qwen 对话客户端，内部完成流式解析与用量统计。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key: str = api_key if api_key is not None else settings.dashscope_api_key
        self.base_url: str = base_url if base_url is not None else settings.llm_base_url
        self.model: str = model if model is not None else settings.llm_model
        self._client: OpenAI | None = None

    @property
    def client(self) -> OpenAI:
        """惰性创建客户端，避免未配置密钥时初始化失败。"""
        if self._client is None:
            if not self.api_key:
                raise LLMCallError(
                    "未配置 DASHSCOPE_API_KEY，请在 backend/.env 中填写后重试"
                )
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def chat(
        self,
        messages: list[ChatCompletionMessageParam],
        stream: bool = True,
    ) -> LLMResult:
        """调用对话接口。

        流式模式下分别拼接思考过程与正式回复，并在流末尾保存 usage。
        该方法是同步阻塞调用：异步路由请改用 achat()，同步路由可直接调用。
        """
        try:
            if stream:
                return self._chat_stream(messages)
            return self._chat_once(messages)
        except openai.OpenAIError as exc:
            logger.exception("调用 LLM 失败：model=%s", self.model)
            raise LLMCallError(f"调用 LLM 失败：{exc}") from exc

    async def achat(
        self,
        messages: list[ChatCompletionMessageParam],
        stream: bool = True,
    ) -> LLMResult:
        """异步调用对话接口：把同步请求放到线程池，避免阻塞事件循环。"""
        return await asyncio.to_thread(self.chat, messages, stream)

    def _chat_stream(self, messages: list[ChatCompletionMessageParam]) -> LLMResult:
        """流式调用并聚合 reasoning_content / content / usage。"""
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            extra_body={"enable_thinking": True},
            stream=True,
        )

        reasoning_parts: list[str] = []
        content_parts: list[str] = []
        usage: TokenUsage | None = None

        for chunk in completion:
            # 流结束时最后一个 chunk 的 choices 为空，但可能携带 usage
            if chunk.usage is not None:
                usage = TokenUsage(
                    prompt_tokens=chunk.usage.prompt_tokens,
                    completion_tokens=chunk.usage.completion_tokens,
                    total_tokens=chunk.usage.total_tokens,
                )
            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta
            reasoning_piece = getattr(delta, "reasoning_content", None)
            if isinstance(reasoning_piece, str):
                reasoning_parts.append(reasoning_piece)
            if delta.content:
                content_parts.append(delta.content)

        return LLMResult(
            content="".join(content_parts),
            reasoning_content="".join(reasoning_parts),
            usage=usage,
        )

    def _chat_once(self, messages: list[ChatCompletionMessageParam]) -> LLMResult:
        """非流式调用，结构与流式返回保持一致。"""
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            extra_body={"enable_thinking": True},
        )

        if not completion.choices:
            return LLMResult(content="", reasoning_content="", usage=None)

        message = completion.choices[0].message
        reasoning_piece = getattr(message, "reasoning_content", None)
        usage: TokenUsage | None = None
        if completion.usage is not None:
            usage = TokenUsage(
                prompt_tokens=completion.usage.prompt_tokens,
                completion_tokens=completion.usage.completion_tokens,
                total_tokens=completion.usage.total_tokens,
            )

        return LLMResult(
            content=message.content or "",
            reasoning_content=reasoning_piece if isinstance(reasoning_piece, str) else "",
            usage=usage,
        )
