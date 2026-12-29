"""FabCopilot Locust 压测脚本。

用法：
    locust -f scripts/locustfile.py --host http://127.0.0.1:8000 \
      --headless -u 20 -r 5 -t 15s --csv reports/perf/locust --only-summary
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, task

QUESTIONS = [
    "现行规范里连续 7 点位于中心线同侧怎么处置？",
    "现行 BIN 字典里 B40 代表什么？",
    "刻蚀射频功率的允许窗口是多少？",
    "键合拉力低于 5 N 怎么处理？",
    "4M 变更后需要监控几批？",
]

QUESTION = os.getenv("API_QUESTION")
USER_ROLE = os.getenv("LOCUST_USER_ROLE", "quality_engineer")


class FabCopilotUser(HttpUser):
    wait_time = between(0.05, 0.2)

    @task(9)
    def chat(self):
        question = QUESTION or random.choice(QUESTIONS)
        payload = {
            "question": question,
            "user_role": USER_ROLE,
            "mode": "hybrid_rerank",
            "top_k": 5,
        }
        with self.client.post("/api/v1/chat", json=payload, catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
                return
            try:
                data = response.json()
            except Exception as exc:  # noqa: BLE001
                response.failure(f"invalid json: {exc}")
                return
            if "answer" not in data:
                response.failure("missing answer field")

    @task(1)
    def health(self):
        self.client.get("/api/v1/health")
