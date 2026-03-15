import statistics

from .config import ROW_THRESHOLD
from .models import DetectedTable, GraphEdge, TableCell, TextNode


def group_nodes_into_rows(nodes: list[TextNode], threshold: float = ROW_THRESHOLD) -> list[list[TextNode]]:
    if not nodes:
        return []
    sorted_nodes = sorted(nodes, key=lambda n: (n.cy, n.cx))
    rows = []
    current_row = [sorted_nodes[0]]
    for n in sorted_nodes[1:]:
        if abs(n.cy - current_row[-1].cy) <= threshold:
            current_row.append(n)
        else:
            current_row.sort(key=lambda x: x.cx)
            rows.append(current_row)
            current_row = [n]
    if current_row:
        current_row.sort(key=lambda x: x.cx)
        rows.append(current_row)
    return rows


def build_spatial_graph(nodes: list[TextNode]) -> list[GraphEdge]:
    rows = group_nodes_into_rows(nodes)
    node2idx = {id(n): i for i, n in enumerate(nodes)}
    edges = []
    for row in rows:
        row_sorted = sorted(row, key=lambda n: n.cx)
        for k in range(len(row_sorted) - 1):
            a, b = row_sorted[k], row_sorted[k + 1]
            ia, ib = node2idx[id(a)], node2idx[id(b)]
            edges.append(GraphEdge(ia, ib, "right"))
    for r in range(len(rows) - 1):
        for a in rows[r]:
            for b in rows[r + 1]:
                if not (a.x1 < b.x0 or b.x1 < a.x0):
                    ia, ib = node2idx[id(a)], node2idx[id(b)]
                    edges.append(GraphEdge(ia, ib, "below"))
    return edges


def _split_row_two(row: list[TextNode]) -> tuple[list[TextNode], list[TextNode]] | None:
    if len(row) < 2:
        return None
    row_sorted = sorted(row, key=lambda n: n.cx)
    gaps = [(row_sorted[k + 1].x0 - row_sorted[k].x1, k + 1) for k in range(len(row_sorted) - 1)]
    if not gaps:
        return None
    best_split = max(gaps, key=lambda x: x[0])[1]
    left, right = row_sorted[:best_split], row_sorted[best_split:]
    if not left or not right:
        return None
    return (left, right)


def detect_two_column_table(
    nodes: list[TextNode],
    edges: list[GraphEdge],
    rows: list[list[TextNode]],
) -> DetectedTable | None:
    node2idx = {id(n): i for i, n in enumerate(nodes)}
    below: dict[int, list[int]] = {}
    for e in edges:
        if e.relation == "below":
            below.setdefault(e.i, []).append(e.j)

    candidate_rows: list[tuple[list[TextNode], list[TextNode], set[int], set[int]]] = []
    for row in rows:
        if len(row) < 2:
            continue
        split = _split_row_two(row)
        if not split:
            continue
        left, right = split
        if not " ".join(n.text for n in left).strip() or not " ".join(n.text for n in right).strip():
            continue
        left_set = {node2idx[id(n)] for n in left}
        right_set = {node2idx[id(n)] for n in right}
        candidate_rows.append((left, right, left_set, right_set))

    if len(candidate_rows) < 2:
        return None

    left_x0s_all = [r[0][0].x0 for r in candidate_rows]
    right_x0s_all = [r[1][0].x0 for r in candidate_rows]
    left_med = statistics.median(left_x0s_all)
    right_med = statistics.median(right_x0s_all)
    tol = max(30, 2 * (statistics.stdev(left_x0s_all) if len(left_x0s_all) > 1 else 0))
    by_align = [(l, r, ls, rs) for (l, r, ls, rs) in candidate_rows
                if abs(l[0].x0 - left_med) <= tol and abs(r[0].x0 - right_med) <= tol]

    best_run: list[tuple[list[TextNode], list[TextNode]]] = []
    run: list[tuple[list[TextNode], list[TextNode]]] = []
    for k, (left, right, left_set, right_set) in enumerate(by_align):
        if k == 0:
            run = [(left, right)]
            continue
        prev_left = {node2idx[id(n)] for n in by_align[k - 1][0]}
        prev_right = {node2idx[id(n)] for n in by_align[k - 1][1]}
        from_above = {j for i in prev_left | prev_right for j in below.get(i, [])}
        if from_above & (left_set | right_set):
            run.append((left, right))
        else:
            if len(run) > len(best_run):
                best_run = run
            run = [(left, right)]
    if len(run) > len(best_run):
        best_run = run

    filtered = best_run if len(best_run) >= 2 else [(l, r) for l, r, _, _ in by_align]
    if len(filtered) < 2:
        return None

    cells = []
    left_keys = []
    right_values = []
    for ri, (left, right) in enumerate(filtered):
        lt = " ".join(n.text for n in left).strip().rstrip(":")
        rt = " ".join(n.text for n in right).strip()
        left_keys.append(lt)
        right_values.append(rt)
        l0, r0 = left[0], right[0]
        cells.append(TableCell(ri, 0, lt, l0.x0, l0.y0, l0.x1, l0.y1))
        cells.append(TableCell(ri, 1, rt, r0.x0, r0.y0, r0.x1, r0.y1))
    return DetectedTable(cells=cells, n_rows=len(filtered), n_cols=2, left_keys=left_keys, right_values=right_values)
