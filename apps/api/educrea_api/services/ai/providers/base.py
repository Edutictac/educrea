from dataclasses import dataclass, field


class ProviderError(Exception):
    def __init__(self, message: str, status_code: int = 502, truncated: bool = False,
                 usage: dict | None = None, consumed_unknown: bool = False,
                 filtered: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.truncated = truncated
        self.usage = usage or {}
        self.consumed_unknown = consumed_unknown
        self.filtered = filtered  # the provider's content filter rejected the prompt or the answer


@dataclass
class ProviderResult:
    text: str
    usage: dict[str, int] = field(default_factory=dict)


@dataclass
class ProviderChunk:
    text: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    finished: bool = False

