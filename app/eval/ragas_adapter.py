"""可选 RAGAS 评估适配器。

未安装 ragas 或未配置真实 LLM 时，主评估脚本使用本地启发式指标；
安装 requirements-ml.txt 后可切换本适配器。
"""

from __future__ import annotations

import importlib.util
from typing import Any


def ragas_available() -> bool:
    return importlib.util.find_spec("ragas") is not None


def evaluate_with_ragas(
    questions: list[str],
    answers: list[str],
    contexts: list[list[str]],
    ground_truths: list[str],
) -> dict[str, Any]:
    if not ragas_available():
        raise RuntimeError("未安装 ragas；请先安装 requirements-ml.txt")
    from datasets import Dataset
    from ragas import evaluate
    from ragas.metrics import answer_relevancy, context_precision, faithfulness

    dataset = Dataset.from_dict(
        {
            "question": questions,
            "answer": answers,
            "contexts": contexts,
            "ground_truth": ground_truths,
        }
    )
    result = evaluate(
        dataset,
        metrics=[faithfulness, answer_relevancy, context_precision],
    )
    return dict(result)
