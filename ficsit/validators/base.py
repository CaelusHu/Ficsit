from abc import ABC, abstractmethod

from ficsit.models import ValidationResult


class Validator(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def validate(self, artifact: dict) -> ValidationResult: ...

    @abstractmethod
    def parse_output(self, output: str, exit_code: int) -> ValidationResult: ...
