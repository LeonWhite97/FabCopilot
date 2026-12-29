"""中文/英文混合文本的分词与归一化工具。"""

from __future__ import annotations

import re

_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-zA-Z0-9_./-]+")


def tokenize(text: str) -> list[str]:
    """生成用于 BM25 和哈希 Embedding 的轻量 token。

    - 英文/数字按词切分；
    - 中文连续串切单字 + 二元组，兼顾短词和局部语义。
    """
    normalized = text.lower()
    tokens: list[str] = []

    for match in _ASCII_WORD.finditer(normalized):
        word = match.group(0).strip(".-/")
        if word:
            tokens.append(word)

    for match in _CJK_RUN.finditer(normalized):
        run = match.group(0)
        tokens.extend(run)
        tokens.extend(run[i : i + 2] for i in range(len(run) - 1))

    return tokens


def contains_term(text: str, term: str) -> bool:
    return term.lower() in text.lower()
