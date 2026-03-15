import statistics
from typing import Literal

from .models import DetectedTable, TableCell

Align = Literal["left", "center", "right"]


def _cell_alignment(cell: TableCell, col_cells: list[TableCell]) -> Align:
    if len(col_cells) < 2:
        return "left"
    min_x0 = min(c.x0 for c in col_cells)
    max_x1 = max(c.x1 for c in col_cells)
    width = max_x1 - min_x0
    tol = max(width * 0.05, 1.0)
    if cell.x0 <= min_x0 + tol:
        return "left"
    if cell.x1 >= max_x1 - tol:
        return "right"
    return "center"


def _table_alignments(table: DetectedTable) -> list[tuple[Align, Align]]:
    col0 = [c for c in table.cells if c.col_index == 0]
    col1 = [c for c in table.cells if c.col_index == 1]
    by_row: dict[int, list[TableCell]] = {r: [] for r in range(table.n_rows)}
    for c in col0 + col1:
        by_row[c.row_index].append(c)
    result = []
    for r in range(table.n_rows):
        cells_r = by_row[r]
        c0 = next((c for c in cells_r if c.col_index == 0), None)
        c1 = next((c for c in cells_r if c.col_index == 1), None)
        a0 = _cell_alignment(c0, col0) if c0 else "left"
        a1 = _cell_alignment(c1, col1) if c1 else "left"
        result.append((a0, a1))
    return result


def count_score(model_table: DetectedTable | None, candidate_table: DetectedTable | None) -> float:
    if model_table is None or candidate_table is None:
        return 0.0
    n = model_table.n_rows * model_table.n_cols
    m = candidate_table.n_rows * candidate_table.n_cols
    if n == 0 and m == 0:
        return 1.0
    if n == 0 or m == 0:
        return 0.0
    return min(n, m) / max(n, m)


def position_score(model_table: DetectedTable | None, candidate_table: DetectedTable | None) -> float:
    if model_table is None or candidate_table is None:
        return 0.0
    model_align = _table_alignments(model_table)
    cand_align = _table_alignments(candidate_table)
    min_rows = min(len(model_align), len(cand_align))
    if min_rows == 0:
        return 0.0
    matches = 0
    total = 0
    for r in range(min_rows):
        for c in range(2):
            if model_align[r][c] == cand_align[r][c]:
                matches += 1
            total += 1
    return matches / total


def geometry_score(model_table: DetectedTable | None, candidate_table: DetectedTable | None) -> float:
    if model_table is None or candidate_table is None:
        return 0.0
    cnt = count_score(model_table, candidate_table)
    pos = position_score(model_table, candidate_table)
    return (cnt + pos) / 2.0
