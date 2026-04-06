from dataclasses import dataclass
from datetime import datetime


@dataclass
class Transaction:
    id: int | None
    date: str
    type: str  # "income" or "expense"
    category: str
    amount: float
    currency: str
    description: str
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()


@dataclass
class Budget:
    id: int | None
    category: str
    monthly_limit: float
    currency: str


@dataclass
class Envelope:
    id: int | None
    category: str
    balance: float
    currency: str


@dataclass
class DistributionRule:
    id: int | None
    category: str
    percent: float
    currency: str


@dataclass
class Saving:
    id: int | None
    name: str
    target_amount: float
    current_amount: float
    currency: str

    @property
    def progress_percent(self) -> float:
        if self.target_amount <= 0:
            return 0.0
        return min(100.0, (self.current_amount / self.target_amount) * 100)
