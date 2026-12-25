import abc
from abc import ABC, abstractmethod


def export(path: str) -> int:
    # ruleid: no-unfinished-code
    raise NotImplementedError(path)


class Store(ABC):
    @abstractmethod
    def load(self) -> str:
        # ok: no-unfinished-code
        raise NotImplementedError

    @abc.abstractmethod
    async def fetch(self) -> str:
        # ok: no-unfinished-code
        raise NotImplementedError

    def save(self) -> None:
        # ruleid: no-unfinished-code
        raise NotImplementedError
