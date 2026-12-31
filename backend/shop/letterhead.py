"""
The SBEO look of the shop's printed documents: A4 with the logo and a red
rule on the first page, the footer on every page, Montserrat and Inter.

It applies to the shop only; everything else keeps the design of the tool.
Montserrat, in shop/brand, is under the SIL Open Font License, next to it;
for Inter see helper.pdf_fonts.
"""

from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import BaseDocTemplate
from reportlab.platypus import Flowable
from reportlab.platypus import Frame
from reportlab.platypus import NextPageTemplate
from reportlab.platypus import PageTemplate
from reportlab.platypus import Paragraph
from reportlab.platypus import Spacer

from helper.pdf_fonts import register_inter
from shop.operator import shop_organisation

BRAND = Path(__file__).parent / "brand"
LOGO = BRAND / "sbeo-logo.png"

LOGO_RED = colors.HexColor("#FF0000")
INK = colors.HexColor("#16181D")
STONE = colors.HexColor("#6B7079")
HAIRLINE = colors.HexColor("#E1E4E8")

PAGE_WIDTH, PAGE_HEIGHT = A4
SIDE = 20 * mm
TOP = 15 * mm
BOTTOM = 20 * mm
WIDTH = PAGE_WIDTH - 2 * SIDE
# From the top edge of the page.
LOGO_TOP = 14 * mm
LOGO_HEIGHT = 18 * mm
RULE_TOP = 38 * mm
TEXT_TOP = 46 * mm
FOOTER_BOTTOM = 12 * mm

FONTS = ("Montserrat-Bold", "Montserrat-ExtraBold")


@cache
def _register_fonts() -> None:
    register_inter()
    for name in FONTS:
        pdfmetrics.registerFont(TTFont(name, BRAND / f"{name}.ttf"))


def styles() -> dict[str, ParagraphStyle]:
    """Give the text styles: title, heading, body, cells and footer."""
    _register_fonts()
    body = ParagraphStyle(
        "body", fontName="Inter-Regular", fontSize=10, leading=14.5, textColor=INK
    )
    return {
        "body": body,
        "number": ParagraphStyle("number", parent=body, alignment=2),
        "head": ParagraphStyle("head", parent=body, fontName="Inter-SemiBold"),
        "head-number": ParagraphStyle(
            "head-number", parent=body, fontName="Inter-SemiBold", alignment=2
        ),
        "title": ParagraphStyle(
            "title",
            parent=body,
            fontName="Montserrat-ExtraBold",
            fontSize=16,
            leading=20,
            spaceAfter=4,
        ),
        "heading": ParagraphStyle(
            "heading",
            parent=body,
            fontName="Montserrat-Bold",
            fontSize=12,
            leading=15,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "footer": ParagraphStyle(
            "footer",
            parent=body,
            fontSize=7,
            leading=9,
            textColor=STONE,
            alignment=1,
        ),
    }


def footer_parts() -> list[str]:
    """Give the details for the footer, without the ones not set.

    They are all of the shop's organisation, or, if it has none set, all of
    the operator of the installation: the two are never mixed.
    """
    details = shop_organisation() or {
        "name": settings.ORGANISATION_NAME,
        "address": settings.ORGANISATION_ADDRESS,
        "email": settings.ORGANISATION_EMAIL,
    }
    address = ", ".join(
        line.strip()
        for line in (details["name"], *details["address"].split("\n"))
        if line.strip()
    )
    others = (details.get(key) for key in ("email", "phone", "website", "uid"))
    return [part for part in (address, *others) if part]


def _draw_footer(canvas: Canvas, doc: BaseDocTemplate) -> None:
    separator = f' <font color="{LOGO_RED.hexval().replace("0x", "#")}">|</font> '
    footer = Paragraph(
        separator.join(escape(part) for part in footer_parts()), styles()["footer"]
    )
    footer.wrapOn(canvas, WIDTH, BOTTOM)
    footer.drawOn(canvas, SIDE, FOOTER_BOTTOM)


def _draw_letterhead(canvas: Canvas, doc: BaseDocTemplate) -> None:
    canvas.saveState()
    logo = ImageReader(LOGO)
    width, height = logo.getSize()
    canvas.drawImage(
        logo,
        SIDE,
        PAGE_HEIGHT - LOGO_TOP - LOGO_HEIGHT,
        width=LOGO_HEIGHT * width / height,
        height=LOGO_HEIGHT,
        mask="auto",
    )
    canvas.setStrokeColor(LOGO_RED)
    canvas.setLineWidth(0.75)
    canvas.line(SIDE, PAGE_HEIGHT - RULE_TOP, SIDE + WIDTH, PAGE_HEIGHT - RULE_TOP)
    _draw_footer(canvas, doc)
    canvas.restoreState()


def build(buffer, story: list[Flowable], title: str) -> None:
    """Write the story as A4 PDF with the letterhead.

    Args:
        buffer: Where to write the PDF.
        story: What goes below the letterhead.
        title: The title in the document's properties.
    """
    _register_fonts()
    frame = Frame(
        SIDE,
        BOTTOM,
        WIDTH,
        PAGE_HEIGHT - TOP - BOTTOM,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc = BaseDocTemplate(buffer, pagesize=A4, title=title)
    doc.addPageTemplates(
        [
            PageTemplate("first", [frame], onPage=_draw_letterhead),
            PageTemplate("later", [frame], onPage=_draw_footer),
        ]
    )
    doc.build([NextPageTemplate("later"), Spacer(1, TEXT_TOP - TOP), *story])
