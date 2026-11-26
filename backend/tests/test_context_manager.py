"""ContextManager 单元测试。

所有 LLM 调用均通过 unittest.mock 替换 LLMClient.chat，测试过程不会发起真实网络请求。
"""

import re
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from app.services import context_manager as context_manager_module
from app.services.context_manager import (
    TOOL_RESULT_MAX_TOKENS,
    ArtifactStore,
    ChatMessage,
    ContextManager,
    allocate_budget,
    prune_tool_results,
    read_artifact,
)
from app.services.llm_client import LLMClient, LLMResult
from app.services.token_utils import count_tokens

LONG_TOOL_TEXT: str = "抓取结果正文，包含标题、发布时间与来源。" * 300


def _fake_summary() -> LLMResult:
    """构造一个不依赖网络的固定摘要返回值。"""
    return LLMResult(
        content="历史摘要：目标、约束（API/预算/Python）、待办与工具结论",
        reasoning_content="",
        usage=None,
    )


def _make_history(count: int) -> list[ChatMessage]:
    """构造内容较多、必然超出小预算的历史消息。"""
    return [
        ChatMessage(
            role="user" if index % 2 == 0 else "assistant",
            content=f"第 {index} 轮：抓取第 {index} 页数据，按发布时间排序去重。" * 6,
        )
        for index in range(count)
    ]


def test_allocate_budget_sections_within_total() -> None:
    """8000 预算下各分区数值符合预期，且四区之和不超过总预算。"""
    plan = allocate_budget(8000)

    assert plan.total == 8000
    assert (plan.system, plan.tool, plan.recent, plan.summary) == (760, 3040, 2280, 1520)
    # 8000 * 0.95 = 7600，剩余 400 作为 tokenizer 误差的安全余量
    assert sum([plan.system, plan.tool, plan.recent, plan.summary]) == 7600
    assert sum([plan.system, plan.tool, plan.recent, plan.summary]) <= plan.total


def test_allocate_budget_rejects_invalid_input() -> None:
    """非正数预算应直接报错。"""
    with pytest.raises(ValueError):
        allocate_budget(0)


def test_prune_long_tool_result_and_read_artifact(
    tmp_path: Path,
) -> None:
    """超长工具结果应被截断为“首尾片段 + 占位符”，原文可按 ID 完整读回。"""
    assert count_tokens(LONG_TOOL_TEXT) > TOOL_RESULT_MAX_TOKENS
    store = ArtifactStore(tmp_path)
    messages = [ChatMessage(role="tool", content=LONG_TOOL_TEXT, tool_call_id="call_1")]

    pruned, pruned_count = prune_tool_results(
        messages,
        budget_tokens=10**6,
        store=store,
    )

    assert pruned_count == 1
    text: str = pruned[0]["content"]
    assert "[原文过长已裁剪" in text
    assert text.startswith(LONG_TOOL_TEXT[:500])
    assert text.endswith(LONG_TOOL_TEXT[-500:])
    assert len(text) < len(LONG_TOOL_TEXT)

    match: re.Match[str] | None = re.search(r"ID: (\S+)\]", text)
    assert match is not None
    artifact_id: str = match.group(1)
    # read_artifact 读取模块级存储，这里指向临时目录
    with patch.object(context_manager_module, "_DEFAULT_STORE", store):
        assert read_artifact(artifact_id) == LONG_TOOL_TEXT


def test_build_context_prunes_tool_results_without_llm_call(tmp_path: Path) -> None:
    """预算充足时：保留 system 消息、裁剪超长工具结果，且不触发任何 LLM 调用。"""
    store = ArtifactStore(tmp_path)
    manager = ContextManager(total_budget=50_000, artifact_store=store)
    history: list[ChatMessage] = [
        ChatMessage(role="system", content="你是一个新闻聚合助手。"),
        ChatMessage(role="user", content="抓取第一页数据。"),
        ChatMessage(
            role="assistant",
            content="我来调用 web_fetch。",
            tool_calls=[
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "web_fetch",
                        "arguments": '{"url": "https://api.test.com/v1/news?page=1"}',
                    },
                }
            ],
        ),
        ChatMessage(role="tool", content="工具返回摘要", tool_call_id="call_1", tool_result=LONG_TOOL_TEXT),
        ChatMessage(role="user", content="继续。"),
    ]

    with patch.object(LLMClient, "chat", Mock()) as chat_mock:
        with patch.object(context_manager_module, "_DEFAULT_STORE", store):
            result = manager.build_context(history)

            assert chat_mock.call_count == 0
            assert result.messages[0] == {"role": "system", "content": "你是一个新闻聚合助手。"}
            assert result.stats.pruned_tool_count == 1
            assert result.stats.summary_used is False

            tool_message = next(
                message for message in result.messages if message.get("role") == "tool"
            )
            assert "[原文过长已裁剪" in tool_message["content"]
            match: re.Match[str] | None = re.search(r"ID: (\S+)\]", tool_message["content"])
            assert match is not None
            assert read_artifact(match.group(1)) == LONG_TOOL_TEXT


def test_summary_cache_skips_second_llm_call() -> None:
    """摘要缓存：第二次调用复用结果；新增消息达到冷却阈值后才允许再次压缩。"""
    manager = ContextManager(total_budget=800)
    history: list[ChatMessage] = _make_history(40)

    with patch.object(LLMClient, "chat", Mock(return_value=_fake_summary())) as chat_mock:
        first = manager.build_context(history)
        second = manager.build_context(history)

        assert chat_mock.call_count == 1, "首次调用应生成一次摘要"
        assert first.stats.summary_used is True
        assert first.stats.summary_degraded is False
        assert first.messages[0]["content"].startswith("【历史摘要】")

        assert second.stats.summary_from_cache is True
        assert second.stats.summary_used is False
        assert chat_mock.call_count == 1, "冷却期内不应再次调用 LLM"

        # 追加 6 条（达到默认冷却阈值）且仍超预算时，才允许重新压缩
        grown_history = history + _make_history(6)
        third = manager.build_context(grown_history)

    assert chat_mock.call_count == 2
    assert third.stats.summary_used is True
