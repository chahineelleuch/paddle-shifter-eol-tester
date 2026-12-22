"""Traceability label (requirement EOL-07): DataMatrix printed only for PASS parts.

No printer needed: the label is rendered as an SVG preview (DataMatrix + human-readable text).
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from ppf.datamatrix import DataMatrix


def label_payload(serial: str, part_number: str, ts_iso: str, station: str) -> str:
    # GS1-like separators kept simple and readable; real OEM format unknown (H-10).
    return f"S:{serial}|P:{part_number}|D:{ts_iso[:19]}|ST:{station}|R:PASS"


def label_svg(payload: str, serial: str, part_number: str, module_px: int = 6) -> str:
    matrix = DataMatrix(payload).matrix
    n = len(matrix)
    size = n * module_px
    w, h = size + 260, size + 20
    rects = "".join(
        f'<rect x="{10 + c * module_px}" y="{10 + r * module_px}" '
        f'width="{module_px}" height="{module_px}"/>'
        for r, row in enumerate(matrix)
        for c, v in enumerate(row)
        if v
    )
    text_x = size + 25
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'font-family="monospace" font-size="13">'
        f'<rect width="{w}" height="{h}" fill="#fff" stroke="#000"/>'
        f'<g fill="#000">{rects}</g>'
        f'<text x="{text_x}" y="30">{escape(part_number)}</text>'
        f'<text x="{text_x}" y="52">{escape(serial)}</text>'
        f'<text x="{text_x}" y="74" font-weight="bold">EOL PASS</text>'
        f"</svg>"
    )


def write_label(path: str | Path, payload: str, serial: str, part_number: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(label_svg(payload, serial, part_number), encoding="utf-8")
    return p
