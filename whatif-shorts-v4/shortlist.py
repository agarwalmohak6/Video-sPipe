"""Export proposal cards as a private reading copy. Requires PyMuPDF and the fonts below."""
import argparse
import os
import html
from pathlib import Path

import fitz

from v4 import ROOT, read, validate

INK = (0.052, 0.115, 0.175)
BODY = (0.14, 0.21, 0.26)
MUTED = (0.26, 0.34, 0.39)
TEAL = (0.0, 0.39, 0.39)
GOLD = (1, .76, .22)
PAPER = (.978, .976, .963)
WHITE = (1, 1, 1)
FONT = Path(os.environ.get("V4_FONTS", "/usr/share/fonts/truetype"))
FACES = {
    "Regular": "artifacts/ibm-plex-sans/IBMPlexSans_400Regular.ttf",
    "Title": "artifacts/space-grotesk/SpaceGrotesk_700Bold.ttf",
    "Mono": "artifacts/dm-mono/DMMono_400Regular.ttf",
    "Bold": "artifacts/ibm-plex-sans/IBMPlexSans_700Bold.ttf"
}
FONTS = {k: fitz.Font(fontfile=str(FONT / v)) for k, v in FACES.items()}
HI = "NotoSansDevanagari-Bold.ttf"
ARCHIVE = fitz.Archive(str(FONT / "noto"))


def text(page, x, y, s, size=12, family="Regular", color=INK, width=510):
    font = FONTS[family]
    length = font.text_length(s, fontsize=size)
    if length > width + .01:
        raise ValueError(f"Overflow at {s} by {length-width}")
    page.insert_text((x, y), s, fontsize=size, fontname=family, fontfile=str(FONT/FACES[family]), color=color)
    return x + length


def paragraph(page, x, y, s, width=482, size=12.2):
    line = ""
    for token in s.split():
        candidate = (line + " " + token).strip()
        if FONTS["Regular"].text_length(candidate, fontsize=size) > width:
            text(page, x, y, line, size, color=BODY)
            y += 16
            line = token
        else:
            line = candidate
    text(page, x, y, line, size, color=BODY)
    return y


def card(page, top, i, p):
    page.draw_rect((32, top, 568, top+314), color=None, fill=WHITE)
    page.draw_rect((32, top, 36, top+314), color=None, fill=TEAL)
    tag = f"{i:02d}   /   {p['genre'].upper()}"
    text(page, 56, top+28, tag, 10, "Mono", TEAL)
    if i == 1:
        page.draw_rect((414, top+12, 546, top+34), color=None, fill=GOLD)
        text(page, 426, top+27, "FIRST PICK", 10.3, "Mono")
    size = min(20, 485 / FONTS["Title"].text_length(p["lead"], fontsize=1))
    text(page, 56, top+58, p["lead"], size, "Title")
    css = f"@font-face {{font-family:Hi;src:url({HI});}} body {{font-family:Hi;font-size:16.2pt;line-height:1.38;color:#036362;margin:0;}}"
    slack, scale = page.insert_htmlbox((56, top+69, 545, top+118), html.escape(p["question"]),
                                     css=css, archive=ARCHIVE, scale_low=.92)
    if slack < 0:
        raise ValueError("Question overflow")
    y = top + (115 if slack > 18 else 133)
    text(page, 56, y, "THE FIRST IMAGE", 9.5, "Mono", MUTED)
    y = paragraph(page, 56, y+18, p["visual"])
    text(page, 56, y+25, "WHAT THE VIEWER DISCOVERS", 9.5, "Mono", MUTED)
    y = paragraph(page, 56, y+43, p["reveal"])
    if y > top+244:
        raise ValueError("Paragraph overflow")
    text(page, 56, top+259, p["why"], 11.1, "Bold", TEAL, width=486)
    page.draw_line((56, top+273), (544, top+273), color=(.85,.88,.87), width=.7)
    x = text(page, 56, top+296, "SOURCES", 9, "Mono", MUTED) + 16
    for key, (_, name, url, _) in p["sources"].items():
        label = {"Indian delegation at the UN": "UN record", "Indian Embassy in Tehran": "Indian Embassy",
                 "The Indian Express": "Indian Express", "UN Trade and Development": "UNCTAD",
                 "Panama Canal Authority": "Canal report" if key == "report" else "Canal Authority"}.get(name, name)
        right = text(page, x, top+296, label, 10.5, "Bold", TEAL, width=550-x)
        page.draw_line((x,top+298),(right,top+298),color=TEAL,width=.55)
        page.insert_link({"kind":fitz.LINK_URI, "from":fitz.Rect(x,top+281,right,top+304), "uri":url})
        x = right + 19


def export(output):
    cards = validate(read(ROOT / "pitches.json"))
    doc = fitz.open()
    total = (len(cards)+1)//2
    for n in range(total):
        page = doc.new_page(width=600,height=842)
        page.draw_rect(page.rect,color=None,fill=PAPER)
        page.draw_rect((0,0,600,120),color=None,fill=INK)
        text(page, 34, 32, "WHATIFSHORTS    /    V4", 11, "Mono", GOLD)
        text(page, 430, 32, "RESEARCH PROPOSALS", 10, "Mono", WHITE)
        text(page, 32, 77, "Which story comes first?", 32, "Title", WHITE)
        text(page, 34, 101, "Hindi storytelling   /   Original visuals   /   Each episode needs your approval", 12, "Regular", WHITE)
        for j,p in enumerate(cards[2*n:2*n+2]):
            card(page, 140+330*j, 2*n+j+1, p)
        text(page, 34, 815, "Tap a source to open the evidence behind each story.", 11, "Regular", MUTED)
        text(page, 502, 815, f"{n+1:02d} / {total:02d}", 10, "Mono", TEAL)
    doc.set_metadata({"title":"WhatIfShorts V4 | Story shortlist", "author":"WhatIfShorts"})
    doc.subset_fonts()
    doc.save(output, garbage=4, deflate=True)
    doc.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    export(parser.parse_args().output)
