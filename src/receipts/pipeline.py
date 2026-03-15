from pathlib import Path

from .extract import extract_text_nodes
from .fields import build_receipt_output, extract_receipt_fields
from .graph import build_spatial_graph, detect_two_column_table, group_nodes_into_rows
from .models import DetectedTable
from .validation import classify_receipt, find_comprobante_anchor
import fitz


def rule_from_model(model_pdf_path: str | Path) -> tuple[list[str], DetectedTable]:
    nodes = extract_text_nodes(model_pdf_path)
    rows = group_nodes_into_rows(nodes)
    edges = build_spatial_graph(nodes)
    table = detect_two_column_table(nodes, edges, rows)
    has_comprobante = find_comprobante_anchor(nodes)
    if not has_comprobante or table is None:
        raise ValueError("Model PDF must be a valid receipt (COMPROBANTE + table)")
    required = ["Importe", "Clave de rastreo", "Fecha y Hora de Captura"]
    for k in table.left_keys:
        k = k.strip().rstrip(":")
        if k and k not in required:
            required.append(k)
    return required, table


def run(model_pdf_path: str | Path, candidate_pdf_path: str | Path) -> dict:
    required_keys, model_table = rule_from_model(model_pdf_path)
    nodes = extract_text_nodes(candidate_pdf_path)
    rows = group_nodes_into_rows(nodes)
    edges = build_spatial_graph(nodes)
    table = detect_two_column_table(nodes, edges, rows)
    has_comprobante = find_comprobante_anchor(nodes)
    decision = classify_receipt(table, has_comprobante, required_keys, model_table)
    fields = extract_receipt_fields(table)
    return build_receipt_output(decision, fields)


def plot_graph(pdf_path: str | Path, out_path: str | Path | None = None) -> None:
    import numpy as np
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    if fitz is None:
        raise RuntimeError("pymupdf is required")
    doc = fitz.open(pdf_path)
    page = doc[0]
    zoom = 2.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    w, h = page.rect.width, page.rect.height
    doc.close()
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]

    nodes = extract_text_nodes(pdf_path)
    edges = build_spatial_graph(nodes)

    fig, ax = plt.subplots(figsize=(12, 16))
    ax.imshow(img, extent=(0.0, float(w), float(h), 0.0), origin="upper", aspect="equal")
    for n in nodes:
        rect = Rectangle((n.x0, n.y0), n.x1 - n.x0, n.y1 - n.y0, fill=False, edgecolor="blue", linewidth=0.5)
        ax.add_patch(rect)
    for e in edges:
        a, b = nodes[e.i], nodes[e.j]
        ax.plot([a.cx, b.cx], [a.cy, b.cy], "r-", linewidth=0.8, alpha=0.7)
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")
    save_path = out_path
    if save_path is None:
        save_path = Path("data/receipts/outputs") / f"{Path(pdf_path).stem}_plot.png"
        save_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(save_path, bbox_inches="tight", dpi=150)
    plt.close()
    if out_path is None:
        print(save_path)
