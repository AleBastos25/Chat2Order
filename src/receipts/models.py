from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TextNode:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class GraphEdge:
    i: int
    j: int
    relation: str


@dataclass
class TableCell:
    row_index: int
    col_index: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class DetectedTable:
    cells: list[TableCell]
    n_rows: int
    n_cols: int
    left_keys: list[str] = field(default_factory=list)
    right_values: list[str] = field(default_factory=list)


@dataclass
class ReceiptDecision:
    is_valid: bool
    score: float
    reasons: list[str] = field(default_factory=list)
    date: Optional[str] = None
    amount: Optional[float] = None
    payment_method: Optional[str] = None
    tracking_key: Optional[str] = None
    required_keys_found: list[str] = field(default_factory=list)
    missing_keys: list[str] = field(default_factory=list)
