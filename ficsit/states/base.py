from abc import ABC, abstractmethod


class State(ABC):
    @abstractmethod
    def run(self, context: dict) -> str:
        """Execute the state and return the next state name."""
        ...
