"""Token 计算工具，基于 tiktoken。"""

from collections.abc import Mapping, Sequence
from functools import lru_cache

import tiktoken

DEFAULT_ENCODING_NAME: str = "cl100k_base"
MESSAGE_OVERHEAD_TOKENS: int = 3


@lru_cache(maxsize=8)
def _get_encoding(model: str) -> tiktoken.Encoding:
    """获取模型对应的编码，Qwen 等未收录模型回退到 cl100k_base。"""
    try:
        return tiktoken.encoding_for_model(model)
    except KeyError:
        return tiktoken.get_encoding(DEFAULT_ENCODING_NAME)


def count_tokens(text: str, model: str = "") -> int:
    """统计单段文本的 token 数。"""
    if not text:
        return 0
    return len(_get_encoding(model).encode(text))


def count_messages_tokens(
    messages: Sequence[Mapping[str, object]],
    model: str = "",
) -> int:
    """估算对话消息列表的 token 数（含每条消息的固定开销）。"""
    total: int = MESSAGE_OVERHEAD_TOKENS
    for message in messages:
        total += MESSAGE_OVERHEAD_TOKENS
        for value in message.values():
            total += count_tokens(str(value), model)
    return total
