"""ReportLab PDF generation: topic notes and payment receipts."""
import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle, KeepTogether, Flowable)
from reportlab.platypus.tableofcontents import TableOfContents

from .sections import SECTIONS

NAVY = colors.HexColor("#0B2447")
TEAL = colors.HexColor("#0E9AA7")
LIGHT = colors.HexColor("#EEF3F8")
AMBER = colors.HexColor("#FFF4D6")

ss = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=10, leading=14)
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, textColor=NAVY, spaceBefore=14, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=11.5, textColor=TEAL, spaceBefore=8, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.8, leading=11.5)
CELLH = ParagraphStyle("cellh", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))


def P(text, style=BODY):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


class Flow(Flowable):
    """Vertical treatment algorithm: boxes (action), diamonds-as-rounded-boxes (decision), arrows."""

    def __init__(self, algo, width):
        super().__init__()
        self.nodes = algo.get("nodes", [])
        self.title = algo.get("title", "")
        self.w = width
        self.box_h, self.gap = 26, 14
        self.height = 18 + len(self.nodes) * (self.box_h + self.gap)

    def wrap(self, aw, ah):
        return self.w, self.height

    def draw(self):
        c = self.canv
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(NAVY)
        c.drawString(0, self.height - 10, self.title[:90])
        y = self.height - 18
        bw = self.w * 0.8
        x = (self.w - bw) / 2
        for i, n in enumerate(self.nodes):
            top = y
            decision = n.get("type") == "decision"
            c.setFillColor(AMBER if decision else LIGHT)
            c.setStrokeColor(TEAL if not decision else colors.HexColor("#C98A00"))
            c.roundRect(x, top - self.box_h, bw, self.box_h, 7 if decision else 2, fill=1, stroke=1)
            c.setFillColor(colors.black)
            c.setFont("Helvetica", 8)
            text = n.get("text", "")
            line1, line2 = (text[:78], text[78:156]) if len(text) > 78 else (text, "")
            c.drawCentredString(self.w / 2, top - (11 if line2 else 16), line1)
            if line2:
                c.drawCentredString(self.w / 2, top - 21, line2)
            if i < len(self.nodes) - 1:
                c.setStrokeColor(NAVY)
                ax = self.w / 2
                c.line(ax, top - self.box_h, ax, top - self.box_h - self.gap + 3)
                c.line(ax - 3, top - self.box_h - self.gap + 6, ax, top - self.box_h - self.gap + 2)
                c.line(ax + 3, top - self.box_h - self.gap + 6, ax, top - self.box_h - self.gap + 2)
            y = top - self.box_h - self.gap


class Doc(BaseDocTemplate):
    def __init__(self, buf, title, subtitle):
        super().__init__(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=24 * mm, bottomMargin=20 * mm,
                         title=title, author="PharmD Clinical Hub")
        self.doc_title = title
        self.subtitle = subtitle
        fr = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate(id="cover", frames=[fr], onPage=self._cover),
                               PageTemplate(id="main", frames=[fr], onPage=self._page)])

    def _cover(self, c, d):
        w, h = A4
        c.setFillColor(NAVY)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setFillColor(TEAL)
        c.rect(0, h * 0.42, w, 8, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(25 * mm, h - 30 * mm, "PHARMD CLINICAL HUB")
        c.setFont("Helvetica", 10)
        c.drawString(25 * mm, h - 36 * mm, "Clinical pharmacy education")

    def _page(self, c, d):
        w, h = A4
        c.setFillColor(NAVY)
        c.rect(0, h - 14 * mm, w, 14 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(18 * mm, h - 9 * mm, "PharmD Clinical Hub")
        c.setFont("Helvetica", 9)
        c.drawRightString(w - 18 * mm, h - 9 * mm, self.doc_title[:70])
        c.setFillColor(colors.HexColor("#555555"))
        c.setFont("Helvetica", 8)
        c.drawString(18 * mm, 10 * mm, "For educational use only. Verify doses against current local guidelines before clinical use.")
        c.drawRightString(w - 18 * mm, 10 * mm, f"Page {d.page - 1}")

    def afterFlowable(self, f):
        if hasattr(f, "_toc"):
            lvl, text = f._toc
            self.notify("TOCEntry", (lvl, text, self.page))


def _heading(text, level=0):
    p = Paragraph(escape(text), H1 if level == 0 else H2)
    p._toc = (level, text)
    return p


def _table(rows, widths=None):
    data = [[Paragraph(escape(str(c)), CELLH if i == 0 else CELL) for c in r] for i, r in enumerate(rows)]
    n = max(len(r) for r in rows)
    for r in data:
        while len(r) < n:
            r.append(Paragraph("", CELL))
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4D0")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _render_value(story, v, width):
    """Section value may be: str, list[str], {"text","bullets","table":{"headers","rows"},"algorithm"}."""
    if isinstance(v, str):
        story.append(P(v))
    elif isinstance(v, list):
        for item in v:
            if isinstance(item, str):
                story.append(P("• " + item))
            else:
                _render_value(story, item, width)
    elif isinstance(v, dict):
        if v.get("text"):
            story.append(P(v["text"]))
        for b in v.get("bullets", []) or []:
            story.append(P("• " + b))
        tb = v.get("table")
        if tb and tb.get("headers"):
            story.append(Spacer(1, 3))
            story.append(_table([tb["headers"]] + tb.get("rows", [])))
            story.append(Spacer(1, 4))
        if v.get("algorithm"):
            story.append(KeepTogether([Spacer(1, 4), Flow(v["algorithm"], width)]))


def build_topic_pdf(topic: dict, version: int, rotation_name: str) -> bytes:
    """topic: {title, summary, specialty, content:{section_key: value, 'algorithms': [...]}, references}"""
    buf = io.BytesIO()
    doc = Doc(buf, topic["title"], rotation_name)
    story = []
    # cover
    cs = ParagraphStyle("cover", fontName="Helvetica-Bold", fontSize=28, leading=34, textColor=colors.white)
    story += [Spacer(1, 70 * mm), Paragraph(escape(topic["title"]), cs), Spacer(1, 10),
              Paragraph(escape(f"{rotation_name} · {topic.get('specialty', '')}"), ParagraphStyle("c2", fontSize=13, textColor=colors.HexColor("#BFE9EE"), fontName="Helvetica")),
              Spacer(1, 90 * mm),
              Paragraph(escape(f"Version {version} · Generated {datetime.utcnow():%d %B %Y}"), ParagraphStyle("c3", fontSize=10, textColor=colors.white, fontName="Helvetica")),
              Paragraph("Original educational notes. Not a substitute for clinical judgement.", ParagraphStyle("c4", fontSize=9, textColor=colors.HexColor("#BFE9EE"), fontName="Helvetica"))]
    from reportlab.platypus import NextPageTemplate
    story += [NextPageTemplate("main"), PageBreak()]

    content = topic.get("content", {}) or {}
    present = [(k, label) for k, label in SECTIONS if content.get(k)]
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t0", fontName="Helvetica", fontSize=10, leading=14, leftIndent=8)]
    story += [Paragraph("Contents", H1), toc, PageBreak()]
    story += [_heading("Overview"), P(topic.get("summary", ""))]
    pearls = content.get("clinical_pearls")
    for n, (k, label) in enumerate(present, 1):
        if k == "references":
            continue
        story.append(_heading(f"{n}. {label}"))
        if k == "clinical_pearls":
            items = content[k] if isinstance(content[k], list) else [content[k]]
            rows = [[Paragraph("★ " + escape(str(i)), CELL)] for i in items]
            t = Table(rows, colWidths=[doc.width])
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), AMBER), ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#C98A00")),
                                   ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            story.append(t)
        elif k == "examination_questions":
            for i, q in enumerate(content[k], 1):
                if isinstance(q, dict):
                    story.append(KeepTogether([P(f"Q{i}. {q.get('q', '')}", H2)] +
                                              [P(f"   {chr(65 + j)}. {o}") for j, o in enumerate(q.get("options", []))] +
                                              [P(f"Answer: {q.get('answer', '')}. {q.get('explanation', '')}", SMALL)]))
                else:
                    story.append(P(f"Q{i}. {q}"))
        else:
            _render_value(story, content[k], doc.width)
    for a in content.get("algorithms", []) or []:
        story += [_heading("Treatment algorithm: " + a.get("title", ""), 1), Flow(a, doc.width)]
    refs = content.get("references") or topic.get("references") or []
    if refs:
        story.append(_heading("References"))
        for i, r in enumerate(refs, 1):
            story.append(P(f"{i}. {r}", SMALL))
    doc.multiBuild(story)
    return buf.getvalue()


def build_receipt_pdf(*, receipt_no, reference, name, email, amount_pesewas, currency, paid_at, channel, period_start, period_end) -> bytes:
    buf = io.BytesIO()
    doc = Doc(buf, "Payment receipt", "")
    amount = f"{currency} {amount_pesewas / 100:,.2f}"
    rows = [["Receipt no.", receipt_no], ["Payment reference", reference], ["Student", name], ["E-mail", email],
            ["Description", "PharmD Clinical Hub - 30-day subscription"], ["Amount paid", amount],
            ["Payment channel", channel or "-"], ["Paid at (UTC)", paid_at.strftime("%d %b %Y %H:%M") if paid_at else "-"],
            ["Access period", f"{period_start:%d %b %Y} to {period_end:%d %b %Y}" if period_start else "-"], ["Processor", "Paystack"]]
    t = Table([[P(a, ParagraphStyle("k", parent=CELL, fontName="Helvetica-Bold")), P(b, CELL)] for a, b in rows], colWidths=[50 * mm, 110 * mm])
    t.setStyle(TableStyle([("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, LIGHT]), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4D0"))]))
    from reportlab.platypus import NextPageTemplate
    doc.build([NextPageTemplate("main"), PageBreak(), Paragraph("Payment receipt", H1), Spacer(1, 6), t, Spacer(1, 10),
               P("This receipt confirms a payment verified server-side with Paystack.", SMALL)])
    return buf.getvalue()
