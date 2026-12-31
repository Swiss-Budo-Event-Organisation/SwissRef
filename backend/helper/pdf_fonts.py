"""
The fonts of the PDFs. The standard fonts of PDF lack letters that names
have, such as Ł or ć, so the fonts are embedded.

Inter, in helper/fonts, is under the SIL Open Font License, next to it. It
has its tabular figures as the default digits.
"""

from functools import cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONTS = Path(__file__).parent / "fonts"
REGULAR = "Inter-Regular"
BOLD = "Inter-SemiBold"


@cache
def register_inter() -> None:
    """Make Inter known to reportlab, its bold for `<b>` in paragraphs."""
    for name in (REGULAR, BOLD):
        pdfmetrics.registerFont(TTFont(name, FONTS / f"{name}.ttf"))
    pdfmetrics.registerFontFamily(
        REGULAR, normal=REGULAR, bold=BOLD, italic=REGULAR, boldItalic=BOLD
    )
