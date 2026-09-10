"""Controle de ritmo das requisições.

O instaloader já respeita a janela deslizante da API do Instagram; aqui só
acrescentamos um intervalo mínimo entre requisições (com um pouco de variação)
para que a ferramenta faça menos barulho e caia menos em bloqueio temporário.
"""

from __future__ import annotations

import random
import time
from typing import Optional

import instaloader


class PoliteRateController(instaloader.RateController):
    """RateController que nunca dispara duas requisições sem esperar `min_interval`."""

    def __init__(self, context, min_interval: float = 0.0, jitter: float = 0.4) -> None:
        super().__init__(context)
        self.min_interval = max(0.0, float(min_interval))
        self.jitter = max(0.0, float(jitter))
        self._last_query_at: Optional[float] = None

    def query_waittime(self, query_type: str, current_time: float,
                       untracked_queries: bool = False) -> float:
        base = super().query_waittime(query_type, current_time, untracked_queries)
        if self.min_interval <= 0 or self._last_query_at is None:
            return base
        target = self._last_query_at + self.min_interval
        if self.jitter:
            target += random.uniform(0.0, self.jitter)
        return max(base, target - current_time)

    def wait_before_query(self, query_type: str) -> None:
        super().wait_before_query(query_type)
        self._last_query_at = time.monotonic()


def make_rate_controller(min_interval: float):
    """Fábrica no formato que `Instaloader(rate_controller=...)` espera."""

    def factory(context):
        return PoliteRateController(context, min_interval=min_interval)

    return factory
