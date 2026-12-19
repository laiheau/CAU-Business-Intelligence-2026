import re
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from pptx import Presentation

NAVY  = RGBColor(0x0E, 0x2C, 0x42)
BLUE  = RGBColor(0x25, 0x7D, 0xE0)
RUST  = RGBColor(0xB5, 0x52, 0x3A)
GREY  = RGBColor(0x5A, 0x5A, 0x5A)

# ---- read the deck -------------------------------------------------------
p = Presentation("reports/slides.pptx")
rows, total = [], 0
for i, s in enumerate(p.slides, 1):
    title = ""
    for sh in s.shapes:
        if sh.is_placeholder and sh.has_text_frame and sh.text_frame.text.strip():
            title = sh.text_frame.text.strip(); break
    notes = s.notes_slide.notes_text_frame.text.strip() if s.has_notes_slide else ""
    m = re.search(r"\[~(\d+) seconds\]", notes)
    secs = int(m.group(1)) if m else 0
    body = re.sub(r"\s*\[~\d+ seconds\]\s*$", "", notes).strip()
    total += secs
    rows.append((i, title.replace("\n", " "), body, secs, total))
mmss = lambda t: f"{t // 60}:{t % 60:02d}"

PART = {1: "Introduction", 4: "Part 1 \u2014 The research",
        11: "Part 2 \u2014 Our product", 16: "Closing"}

doc = Document()
sec = doc.sections[0]
sec.top_margin = sec.bottom_margin = Inches(0.9)
sec.left_margin = sec.right_margin = Inches(1.1)

st = doc.styles["Normal"]
st.font.name = "Calibri"; st.font.size = Pt(11.5)
st.paragraph_format.space_after = Pt(8)
st.paragraph_format.line_spacing = 1.14
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

def para(text="", size=11.5, bold=False, italic=False, colour=None,
         before=0, after=8, align=None, spacing=1.14):
    q = doc.add_paragraph()
    q.paragraph_format.space_before = Pt(before)
    q.paragraph_format.space_after = Pt(after)
    q.paragraph_format.line_spacing = spacing
    if align is not None: q.alignment = align
    if text:
        r = q.add_run(text)
        r.font.size = Pt(size); r.bold = bold; r.italic = italic
        if colour is not None: r.font.color.rgb = colour
    return q

def rule():
    q = doc.add_paragraph()
    q.paragraph_format.space_before = Pt(2); q.paragraph_format.space_after = Pt(10)
    pr = q._p.get_or_add_pPr(); b = OxmlElement("w:pBdr"); bt = OxmlElement("w:bottom")
    bt.set(qn("w:val"), "single"); bt.set(qn("w:sz"), "6")
    bt.set(qn("w:space"), "1"); bt.set(qn("w:color"), "C8D3DC")
    b.append(bt); pr.append(b)
    return q

# page number in the footer
ft = sec.footer.paragraphs[0]; ft.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = ft.add_run(); r.font.size = Pt(9); r.font.color.rgb = GREY
for tag, attr in (("begin", None), (None, "PAGE"), ("end", None)):
    e = OxmlElement("w:fldChar") if tag else OxmlElement("w:instrText")
    if tag: e.set(qn("w:fldCharType"), tag)
    else: e.set(qn("xml:space"), "preserve"); e.text = " PAGE "
    r._r.append(e)

# ---- cover ---------------------------------------------------------------
para("TEAM YKK  \u00b7  BUSINESS INTELLIGENCE, FALL 2026", 9.5, bold=True, colour=RUST, after=4)
para("Speaking script", 30, bold=True, colour=NAVY, after=2)
para("Planning maintenance and rebalancing days \u2014 final presentation",
     14, colour=GREY, after=16)
rule()
para(f"16 slides  \u00b7  about {mmss(total)} of speaking, plus pauses  \u00b7  "
     "Gauthier Fagot, Leo Barbier, Thomas Ly Bingler", 11, colour=GREY, after=14)

para("How to use this document", 13, bold=True, colour=NAVY, before=6, after=6)
para("Each slide has its own section below. The time under the heading is cumulative: it "
     "says where you should be by the end of that slide, not how long to spend reading it. "
     "The same text is in the speaker notes of slides.pptx, so you can rehearse from either.")

para("On the day", 13, bold=True, colour=NAVY, before=10, after=6)
for line in [
    "Present from slides.pptx, not the PDF \u2014 the PDF has substituted fonts and no notes.",
    "In PowerPoint, Presenter View puts these notes on your screen and only the slide on the projector.",
    "If the live app will not start, reports/demo.mp4 is a 95-second captioned walkthrough of the same three views.",
]:
    q = doc.add_paragraph(line, style="List Bullet")
    q.paragraph_format.space_after = Pt(4)

doc.add_page_break()

# ---- the script ----------------------------------------------------------
for i, title, body, secs, cum in rows:
    if i in PART:
        if i != 1: doc.add_page_break()
        h = para(PART[i].upper(), 10, bold=True, colour=RUST, before=0, after=4)
        h.paragraph_format.keep_with_next = True
        rule().paragraph_format.keep_with_next = True
    hd = para(f"Slide {i} \u2014 {title}", 15, bold=True, colour=NAVY, before=6, after=2)
    hd.paragraph_format.keep_with_next = True
    tm = para(f"{secs} seconds  \u00b7  you should be at {mmss(cum)}", 9.5, italic=True,
              colour=GREY, after=8)
    tm.paragraph_format.keep_with_next = True
    for block in [b for b in body.split("\n") if b.strip()]:
        para(block.strip(), after=7)
    para(after=6)

# ---- back matter ---------------------------------------------------------
doc.add_page_break()
para("IF YOU ARE RUNNING OUT OF TIME", 10, bold=True, colour=RUST, after=4)
rule()
para("Slide 3 (the team) and slide 9 (H2, H3, H4) compress to two sentences each without "
     "losing the argument. Do not cut slide 10 \u2014 the four-day limit is the finding that "
     "shows we tested our own claim, and it is the strongest thing we have to say.", after=16)

para("NUMBERS YOU MAY BE ASKED FOR THAT ARE NOT ON THE SLIDES", 10, bold=True,
     colour=RUST, after=4)
rule()
FACTS = [
    ("Average error", "16,725 rentals a day, against 21,226 for the baseline"),
    ("Extreme days found", "68% of quiet days and 73% of busy ones, against 36% and 39%"),
    ("Ranking quality", "rank correlation 0.86 per fortnight, against 0.45"),
    ("Uncertainty", "the 80% range covers 84% of days"),
    ("Removing the weather", "+26.5% error; removing temperature and rain only, +33.2%"),
    ("Known bias", "reads about 14,000 rentals a day too high \u2014 28% of its total error"),
    ("Data", "1,642 days, 185 million rides, 2,991 stations across 25 districts"),
]
tb = doc.add_table(rows=0, cols=2); tb.style = "Light List Accent 1"
tb.autofit = False
hdr = tb.add_row().cells
hdr[0].width = Inches(1.9); hdr[1].width = Inches(4.5)
for cell, label in zip(hdr, ("Measure", "Value")):
    rr = cell.paragraphs[0].add_run(label); rr.bold = True; rr.font.size = Pt(10.5)
for k, v in FACTS:
    c = tb.add_row().cells
    c[0].width = Inches(1.9); c[1].width = Inches(4.5)
    rk = c[0].paragraphs[0].add_run(k); rk.bold = True; rk.font.size = Pt(10.5)
    rv = c[1].paragraphs[0].add_run(v); rv.font.size = Pt(10.5)

para(after=10)
para("All of these are in reports/report.md and reports/model_card.md.", 10.5,
     italic=True, colour=GREY)

doc.core_properties.title = "Speaking script \u2014 YKK final presentation"
doc.core_properties.author = "Team YKK"
doc.save("reports/script.docx")
print(f"wrote reports/script.docx \u2014 16 slides, {mmss(total)}")
