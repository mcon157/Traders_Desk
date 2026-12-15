"""Render the desk's Markdown into clean, printable PDFs with ReportLab.

Supports the Markdown the desk writes: # headings, paragraphs, **bold**, *italic*, `code`,
[links](url), - and 1. lists, > callouts, pipe tables, fenced code, images, and --- rules.
The first "# " heading becomes the document title; a following "_italic_" line becomes the subtitle.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, Paragraph,
                                Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.platypus.flowables import HRFlowable

INK = colors.HexColor("#1B2430")
MUTED = colors.HexColor("#5B6573")
ACCENT = colors.HexColor("#1F5FAE")
RULE = colors.HexColor("#D5DAE1")
SOFT = colors.HexColor("#F3F5F8")
CALLOUT = colors.HexColor("#EAF1FB")

BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9.6, leading=13.6, textColor=INK, alignment=TA_LEFT)
STY = {
    "title": ParagraphStyle("title", parent=BASE, fontName="Helvetica-Bold", fontSize=21, leading=25, spaceAfter=4),
    "subtitle": ParagraphStyle("subtitle", parent=BASE, fontSize=10.5, leading=14, textColor=MUTED, spaceAfter=10),
    "h1": ParagraphStyle("h1", parent=BASE, keepWithNext=1, fontName="Helvetica-Bold", fontSize=14.5, leading=18, textColor=ACCENT, spaceBefore=14, spaceAfter=6),
    "h2": ParagraphStyle("h2", parent=BASE, keepWithNext=1, fontName="Helvetica-Bold", fontSize=11.8, leading=15, spaceBefore=11, spaceAfter=4),
    "h3": ParagraphStyle("h3", parent=BASE, keepWithNext=1, fontName="Helvetica-Bold", fontSize=10.2, leading=13.5, textColor=MUTED, spaceBefore=8, spaceAfter=3),
    "body": ParagraphStyle("body", parent=BASE, spaceAfter=6),
    "bullet": ParagraphStyle("bullet", parent=BASE, spaceAfter=2),
    "callout": ParagraphStyle("callout", parent=BASE, fontSize=9.4, leading=13.2),
    "cell": ParagraphStyle("cell", parent=BASE, fontSize=8.2, leading=10.4),
    "cellhead": ParagraphStyle("cellhead", parent=BASE, fontName="Helvetica-Bold", fontSize=8.2, leading=10.4, textColor=colors.white),
    "code": ParagraphStyle("code", parent=BASE, fontName="Courier", fontSize=7.8, leading=9.8),
    "caption": ParagraphStyle("caption", parent=BASE, fontSize=8.2, leading=10.5, textColor=MUTED, spaceAfter=8),
}


def _inline(text: str) -> str:
    """Markdown inline syntax -> ReportLab paragraph markup."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    codes = []

    def keep_code(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep_code, text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<link href="\2" color="#1F5FAE"><u>\1</u></link>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w])_(?!\s)(.+?)(?<!\s)_(?![\w])", r"<i>\1</i>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: f'<font face="Courier" size="8.4">{codes[int(m.group(1))]}</font>', text)


def _table(rows: list[list[str]], width: float):
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    plain = [[re.sub(r"[*`]", "", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", c)) for c in r] for r in rows]
    # minimum: the longest single word (headers bold, ~5.0pt/char; cells ~4.4pt/char) + padding
    mins = [max(max((len(w) * (5.2 if i == 0 else 5.0) for w in r[c].split()), default=0)
                for i, r in enumerate(plain)) + 10 for c in range(ncol)]
    mins = [min(m, 0.45 * width) for m in mins]
    want = [min(max(len(r[c]) for r in plain), 70) * 4.4 + 10 for c in range(ncol)]
    want = [max(w, m) for w, m in zip(want, mins)]
    if sum(want) <= width:
        widths = [w * width / sum(want) for w in want]
    elif sum(mins) >= width:
        widths = [m * width / sum(mins) for m in mins]
    else:
        extra = width - sum(mins)
        slack = [w - m for w, m in zip(want, mins)]
        widths = [m + extra * s_ / sum(slack) for m, s_ in zip(mins, slack)]
    data = [[Paragraph(_inline(c), STY["cellhead"] if i == 0 else STY["cell"]) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), SOFT))
    t.setStyle(TableStyle(style))
    return t


def _callout(paras: list[str], width: float):
    t = Table([[Paragraph("<br/>".join(_inline(p) for p in paras), STY["callout"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CALLOUT),
        ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _code(lines: list[str], width: float):
    t = Table([[Preformatted("\n".join(lines), STY["code"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SOFT),
        ("BOX", (0, 0), (-1, -1), 0.4, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def markdown_to_flowables(md: str, base_dir: Path, width: float):
    lines = md.splitlines()
    out, para, title, subtitle = [], [], None, None
    i = 0

    def flush():
        if para:
            out.append(Paragraph(_inline(" ".join(s.strip() for s in para)), STY["body"]))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out += [_code(lines[i + 1:j], width), Spacer(1, 6)]
            i = j + 1
            continue
        if not s:
            flush()
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            flush()
            level, text = len(m.group(1)), m.group(2)
            if level == 1 and title is None and not out:
                title = text
                if i + 1 < len(lines) and re.match(r"^_.+_$", lines[i + 1].strip()):
                    subtitle = lines[i + 1].strip()[1:-1]
                    i += 1
            else:
                out.append(Paragraph(_inline(text), STY[{1: "h1", 2: "h1", 3: "h2", 4: "h3"}[level]]))
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            flush()
            out += [Spacer(1, 4), HRFlowable(width="100%", thickness=0.6, color=RULE), Spacer(1, 6)]
            i += 1
            continue
        img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", s)
        if img:
            flush()
            p = (base_dir / img.group(2)).resolve()
            if p.exists():
                im = Image(str(p))
                scale = min(width / im.imageWidth, 3.6 * inch / im.imageHeight)
                im.drawWidth, im.drawHeight = im.imageWidth * scale, im.imageHeight * scale
                im.hAlign = "LEFT"
                block = [im]
                if img.group(1):
                    block.append(Paragraph(_inline(img.group(1)), STY["caption"]))
                out.append(KeepTogether(block))
            i += 1
            continue
        if s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            out += [_table(rows, width), Spacer(1, 8)]
            continue
        if s.startswith(">"):
            flush()
            block = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                block.append(lines[i].strip()[1:].strip())
                i += 1
            paras, cur = [], []
            for b in block:
                if b:
                    cur.append(b)
                elif cur:
                    paras.append(" ".join(cur))
                    cur = []
            if cur:
                paras.append(" ".join(cur))
            out += [_callout(paras, width), Spacer(1, 8)]
            continue
        lm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", line)
        if lm:
            flush()
            ordered = lm.group(2)[0].isdigit()
            items = []
            while i < len(lines):
                lm2 = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", lines[i])
                if lm2:
                    items.append([lm2.group(3)])
                elif lines[i].strip() and lines[i].startswith("  ") and items:
                    items[-1].append(lines[i].strip())
                else:
                    break
                i += 1
            lf = ListFlowable(
                [ListItem(Paragraph(_inline(" ".join(it)), STY["bullet"]), leftIndent=12) for it in items],
                bulletType="1" if ordered else "bullet", start="1" if ordered else None,
                bulletFontSize=8 if not ordered else 9, leftIndent=14, bulletColor=ACCENT,
            )
            out += [lf, Spacer(1, 5)]
            continue
        para.append(line)
        i += 1
    flush()
    return out, title, subtitle


def render_pdf(md: str, out_path, base_dir=None, title=None, subtitle=None,
               footer="agentic-trading-desk  |  educational tooling, not investment advice") -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base_dir = Path(base_dir) if base_dir else out_path.parent
    margin = 0.8 * inch
    doc = SimpleDocTemplate(str(out_path), pagesize=LETTER, leftMargin=margin, rightMargin=margin,
                            topMargin=0.85 * inch, bottomMargin=0.8 * inch)
    width = LETTER[0] - 2 * margin
    body, md_title, md_sub = markdown_to_flowables(md, base_dir, width)
    title = title or md_title or out_path.stem
    subtitle = subtitle or md_sub or ""
    doc.title = title

    head = [Paragraph(_inline(title), STY["title"])]
    if subtitle:
        head.append(Paragraph(_inline(subtitle), STY["subtitle"]))
    head += [HRFlowable(width="100%", thickness=1.4, color=ACCENT, spaceAfter=10)]

    def decorate(canvas, d):
        canvas.saveState()
        w, h = LETTER
        canvas.setFillColor(ACCENT)
        canvas.rect(0, h - 0.18 * inch, w, 0.18 * inch, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7.6)
        canvas.setFillColor(MUTED)
        if d.page > 1:
            canvas.drawString(margin, h - 0.5 * inch, title[:90])
        canvas.drawString(margin, 0.5 * inch, footer)
        canvas.drawRightString(w - margin, 0.5 * inch, f"{date.today().isoformat()}   page {d.page}")
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        canvas.line(margin, 0.65 * inch, w - margin, 0.65 * inch)
        canvas.restoreState()

    doc.build(head + body, onFirstPage=decorate, onLaterPages=decorate)
    return out_path
