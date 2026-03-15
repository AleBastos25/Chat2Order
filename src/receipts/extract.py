from pathlib import Path
import fitz

from .models import TextNode


def extract_text_nodes(pdf_path: str | Path) -> list[TextNode]:
    doc = fitz.open(pdf_path)
    page = doc[0]
    blocks = page.get_text("dict", flags=fitz.TEXT_ACCURATE_BBOXES)["blocks"]
    doc.close()
    nodes = []
    for block in blocks:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "").strip()
                if not text:
                    continue
                bbox = span.get("bbox", (0, 0, 0, 0))
                x0, y0, x1, y1 = bbox
                nodes.append(TextNode(text=text, x0=x0, y0=y0, x1=x1, y1=y1))
    return nodes
