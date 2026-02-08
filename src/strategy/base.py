from __future__ import annotations

import abc

from core.models import ArbitrageSignal, Quote


class Strategy(abc.ABC):
    @abc.abstractmethod
    def on_quote(self, quote: Quote) -> list[ArbitrageSignal]:
        raise NotImplementedError
