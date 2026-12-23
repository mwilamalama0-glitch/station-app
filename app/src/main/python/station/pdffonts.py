"""Fonts for the ticket and banner PDFs (Montserrat for headlines, Poppins for text). Falls back to Helvetica if a file is missing."""
import os
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
_D = os.path.join(os.path.dirname(__file__), "fonts")
DISP, SANS_B, SANS = "Helvetica-Bold", "Helvetica-Bold", "Helvetica"
try:
    for nm, fn in (("Disp", "Montserrat-800.ttf"), ("SansB", "Poppins-600.ttf"), ("Sans", "Poppins-400.ttf")):
        pdfmetrics.registerFont(TTFont(nm, os.path.join(_D, fn)))
    DISP, SANS_B, SANS = "Disp", "SansB", "Sans"
except Exception:
    pass
