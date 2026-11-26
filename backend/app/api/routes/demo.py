"""演示页面接口：提供会话历史与指定轮次的上下文构成。"""

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from fastapi import APIRouter, HTTPException, Query

from app.core.config import BACKEND_DIR
from app.schemas.common import ApiResponse, success
from app.schemas.demo import (
    ContextComposition,
    HistoryPayload,
    MessageOut,
    SectionTokens,
    ToolDetail,
)
from app.services.context_manager import (
    ArtifactStore,
    ChatMessage,
    ContextManager,
    allocate_budget,
    estimate_messages_tokens,
    prune_tool_results,
    read_artifact,
)
from app.services.llm_client import LLMClient

router = APIRouter()

DATA_FILE: Path = BACKEND_DIR / "data" / "long_conversation.json"
ARTIFACT_PATTERN = re.compile(r"ID: (\S+)\]")
SUMMARY_PREFIX: str = "【历史摘要】"

_history: list[ChatMessage] | None = None


def _load_history() -> list[ChatMessage]:
    """读取并缓存演示会话数据。"""
    global _history
    if _history is None:
        if not DATA_FILE.is_file():
            raise HTTPException(
                status_code=503,
                detail="缺少演示数据，请先运行 backend/scripts/generate_conversation.py",
            )
        _history = cast(list[ChatMessage], json.loads(DATA_FILE.read_text(encoding="utf-8")))
    return _history


def _build_composition(turn: int, budget: int, force: bool) -> ContextComposition:
    """按指定轮次与预算计算上下文构成。

    LLM 使用空 Key 的客户端，摘要走本地降级逻辑，点击页面不会产生真实费用。
    """
    history: list[ChatMessage] = _load_history()
    sliced: list[ChatMessage] = history[:turn]

    manager = ContextManager(total_budget=budget, llm_client=LLMClient(api_key=""))
    result = manager.build_context(sliced, force_summary=force)

    sections = SectionTokens()
    tools: list[ToolDetail] = _pruned_tool_details(sliced, budget)
    for message in result.messages:
        tokens: int = estimate_messages_tokens([message])
        content: str = message.get("content", "")
        role: str = message.get("role", "")

        if role == "system" and content.startswith(SUMMARY_PREFIX):
            sections.summary += tokens
        elif role == "system":
            sections.system += tokens
        elif role == "tool":
            sections.tool += tokens
        else:
            sections.recent += tokens

    used: int = sections.system + sections.summary + sections.recent + sections.tool
    sections.remaining = max(budget - used, 0)

    return ContextComposition(
        turn=turn,
        budget=budget,
        message_count=len(result.messages),
        summary_used=result.stats.summary_used,
        summary_text=manager.summary,
        sections=sections,
        tools=tools,
    )


def _normalize_history(history: Sequence[ChatMessage]) -> list[ChatMessage]:
    """统一成模型结构：tool 消息正文取 tool_result。"""
    normalized: list[ChatMessage] = []
    for message in history:
        if message.get("role") == "tool":
            normalized.append(
                ChatMessage(
                    role="tool",
                    content=message.get("tool_result") or message.get("content", ""),
                    tool_call_id=message.get("tool_call_id", ""),
                )
            )
        else:
            normalized.append(
                cast(ChatMessage, {k: v for k, v in message.items() if k != "tool_result"})
            )
    return normalized


def _pruned_tool_details(history: list[ChatMessage], budget: int) -> list[ToolDetail]:
    """单独执行一次裁剪，拿到全部工具结果的裁剪前后对比。

    长结果通常落在早期对话里、最终被摘要替代，所以不能只看最终消息列表。
    """
    plan = allocate_budget(budget)
    pruned, _ = prune_tool_results(
        _normalize_history(history),
        budget_tokens=plan.tool,
        store=ArtifactStore(),
    )
    return [
        _build_tool_detail(message)
        for message in pruned
        if message.get("role") == "tool"
    ]


def _build_tool_detail(message: ChatMessage) -> ToolDetail:
    """解析工具消息，取出裁剪前后文本与 artifact ID。"""
    content: str = message.get("content", "")
    match: re.Match[str] | None = ARTIFACT_PATTERN.search(content)
    artifact_id: str | None = match.group(1) if match is not None else None

    original_text: str = content
    if artifact_id is not None:
        try:
            original_text = read_artifact(artifact_id)
        except FileNotFoundError:
            original_text = content

    return ToolDetail(
        tool_call_id=message.get("tool_call_id", ""),
        artifact_id=artifact_id,
        original_chars=len(original_text),
        pruned_chars=len(content),
        original_text=original_text,
        pruned_text=content,
        pruned=artifact_id is not None,
    )


@router.get(
    "/history",
    response_model=ApiResponse[HistoryPayload],
    summary="获取演示会话历史",
)
def get_history() -> ApiResponse[HistoryPayload]:
    """返回完整的 80 条会话数据。"""
    history: list[ChatMessage] = _load_history()
    turns: list[MessageOut] = [MessageOut.model_validate(message) for message in history]
    return success(HistoryPayload(total=len(turns), turns=turns))


@router.get(
    "/context",
    response_model=ApiResponse[ContextComposition],
    summary="获取指定轮次的上下文构成",
)
def get_context(
    turn: int = Query(default=80, ge=1, le=200, description="截止到第 N 条消息"),
    budget: int = Query(default=8000, ge=500, le=50000, description="token 预算"),
    force: bool = Query(default=False, description="强制触发一次早期摘要压缩"),
) -> ApiResponse[ContextComposition]:
    """计算该轮次下真正发给模型的上下文构成。"""
    return success(_build_composition(turn, budget, force))
