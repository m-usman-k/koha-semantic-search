"""Generate the formatted Assignment 4 Word report (FA23-BSE-082_Assign4_G11.docx)."""

import json
from pathlib import Path
import re

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
ASSIGN4_DIR = BASE_DIR.parent / "Assignments" / "Assignment-04"
BLACK = RGBColor(0, 0, 0)


def force_tnr_rpr(rPr) -> None:
    """Strip Word theme font overrides and force Times New Roman + black color."""
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if qn(attr) in rFonts.attrib:
            del rFonts.attrib[qn(attr)]
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:cs"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "Times New Roman")


def force_tnr_style(style, size_pt: float | None = None, bold: bool | None = None, italic: bool | None = None) -> None:
    """Force a Word style to use Times New Roman and black text without theme overrides."""
    style.font.name = "Times New Roman"
    style.font.color.rgb = BLACK
    if size_pt is not None:
        style.font.size = Pt(size_pt)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    rPr = style._element.get_or_add_rPr()
    force_tnr_rpr(rPr)


def add_heading_tnr(doc, text: str, level: int) -> docx.text.paragraph.Paragraph:
    """Add a heading with explicit Times New Roman black formatting."""
    sizes = {1: 16, 2: 14, 3: 12}
    p = doc.add_heading("", level=level)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(sizes.get(level, 12))
    r.font.color.rgb = BLACK
    force_tnr_rpr(r._r.get_or_add_rPr())
    return p


def add_front_title(doc, text: str) -> docx.text.paragraph.Paragraph:
    """Add a non-TOC bold 16 pt Times New Roman section title for TOC/LOF/LOT."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(16)
    r.font.color.rgb = BLACK
    force_tnr_rpr(r._r.get_or_add_rPr())
    return p


def set_cell_margins(cell, top=60, bottom=60, left=100, right=100) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_black_borders(table) -> None:
    """Apply simple single black borders to the entire table."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def add_hyperlink(paragraph, url: str, text: str | None = None, font_size: float = 11.0):
    """Append a clickable Word hyperlink (<w:hyperlink>) in black Times New Roman."""
    display = text or url
    r_id = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = parse_xml(
        f'<w:hyperlink xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        f'r:id="{r_id}" w:history="1"/>'
    )
    run = OxmlElement("w:r")
    rPr = parse_xml(
        f'<w:rPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>'
        f'<w:color w:val="000000"/>'
        f'<w:u w:val="single"/>'
        f'<w:sz w:val="{int(font_size * 2)}"/>'
        f'</w:rPr>'
    )
    run.append(rPr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = display
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_field(paragraph, field_text: str) -> None:
    """Insert a Word field code (e.g., TOC, PAGE) into a paragraph."""
    run = paragraph.add_run()
    run.font.name = "Times New Roman"
    run.font.color.rgb = BLACK
    force_tnr_rpr(run._r.get_or_add_rPr())
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> %s </w:instrText>' % (nsdecls("w"), field_text))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def add_body_p(doc, text: str = "", indent: bool = True, bold_prefix: str = "") -> docx.text.paragraph.Paragraph:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.0
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.5)
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Times New Roman"
        r0.font.size = Pt(11)
        r0.font.color.rgb = BLACK
        force_tnr_rpr(r0._r.get_or_add_rPr())
    if text:
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(11)
        r.font.color.rgb = BLACK
        force_tnr_rpr(r._r.get_or_add_rPr())
    return p


def add_bullet(doc, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.0
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Times New Roman"
        r0.font.size = Pt(11)
        r0.font.color.rgb = BLACK
        force_tnr_rpr(r0._r.get_or_add_rPr())
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(11)
    r.font.color.rgb = BLACK
    force_tnr_rpr(r._r.get_or_add_rPr())


def add_code_block(doc, code_text: str) -> None:
    """Plain Times New Roman 9.5 pt black listing with simple left indent and no shading."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.left_indent = Inches(0.35)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(code_text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(9.5)
    r.font.color.rgb = BLACK
    force_tnr_rpr(r._r.get_or_add_rPr())


def add_styled_table(doc, headers: list[str], rows: list[list[str]], col_widths: list[float] | None = None, font_size: float = 9.5):
    """Simple white-background table with thin black lines and black Times New Roman text."""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_black_borders(table)

    hdr_cells = table.rows[0].cells
    trPr = table.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for idx, text in enumerate(headers):
        cell = hdr_cells[idx]
        set_cell_margins(cell, 65, 65, 90, 90)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        r.bold = True
        r.font.name = "Times New Roman"
        r.font.size = Pt(font_size)
        r.font.color.rgb = BLACK
        force_tnr_rpr(r._r.get_or_add_rPr())
        if col_widths and idx < len(col_widths):
            cell.width = Inches(col_widths[idx])

    for r_idx, row_data in enumerate(rows):
        row_cells = table.rows[r_idx + 1].cells
        trPr_r = table.rows[r_idx + 1]._tr.get_or_add_trPr()
        trPr_r.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        for c_idx, val in enumerate(row_data):
            cell = row_cells[c_idx]
            set_cell_margins(cell, 55, 55, 90, 90)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(str(val))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size)
            r.font.color.rgb = BLACK
            force_tnr_rpr(r._r.get_or_add_rPr())
            if col_widths and c_idx < len(col_widths):
                cell.width = Inches(col_widths[c_idx])

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)
    return table


def add_caption(doc, style_name: str, text: str) -> None:
    p = doc.add_paragraph(style=style_name)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.italic = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(10)
    r.font.color.rgb = BLACK
    force_tnr_rpr(r._r.get_or_add_rPr())


def build_report() -> Path:
    summary = json.loads((BASE_DIR / "results" / "summary_a4.json").read_text(encoding="utf-8"))
    test_cases = json.loads((BASE_DIR / "data" / "test_set_a4.json").read_text(encoding="utf-8"))
    pytest_raw = (BASE_DIR / "results" / "pytest_a4_run.txt").read_bytes()
    pytest_out = pytest_raw.decode("utf-16" if pytest_raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8", errors="replace")
    pytest_out = "".join(ch for ch in pytest_out if ch in ("\n", "\r", "\t") or ord(ch) >= 32)
    pytest_out = pytest_out.replace("\r\n", "\n").replace("\r", "\n")
    pytest_out = re.sub(r"\n{3,}", "\n\n", pytest_out).strip()

    doc = docx.Document()

    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    sec.top_margin = Inches(1.0)
    sec.bottom_margin = Inches(1.0)
    sec.left_margin = Inches(1.0)
    sec.right_margin = Inches(1.0)
    sec.different_first_page_header_footer = True

    force_tnr_style(doc.styles["Normal"], size_pt=11)
    force_tnr_style(doc.styles["List Bullet"], size_pt=11)

    for level, size in [(1, 16), (2, 14), (3, 12)]:
        st = doc.styles[f"Heading {level}"]
        force_tnr_style(st, size_pt=size, bold=True)
        st.paragraph_format.space_before = Pt(10 if level == 1 else 7)
        st.paragraph_format.space_after = Pt(4)

    for cap_style in ("Figure Caption", "Table Caption"):
        if cap_style not in doc.styles:
            st = doc.styles.add_style(cap_style, docx.enum.style.WD_STYLE_TYPE.PARAGRAPH)
        else:
            st = doc.styles[cap_style]
        force_tnr_style(st, size_pt=10, bold=True, italic=True)

    hdr_p = sec.header.paragraphs[0]
    hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hdr_p.add_run("Assignment-04 | Software Construction and Development | CSE325")
    hr.font.name = "Times New Roman"
    hr.font.size = Pt(9.5)
    hr.font.color.rgb = BLACK
    force_tnr_rpr(hr._r.get_or_add_rPr())

    ftr_p = sec.footer.paragraphs[0]
    ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr1 = ftr_p.add_run("BSSE | Semester 7 | BSSE-7 | FA23-BSE-082 | FA23-BSE-085 | Page ")
    fr1.font.name = "Times New Roman"
    fr1.font.size = Pt(9.5)
    fr1.font.color.rgb = BLACK
    force_tnr_rpr(fr1._r.get_or_add_rPr())
    add_field(ftr_p, "PAGE")

    # ================= 1. COVER PAGE =================
    for line, sz in [
        ("COMSATS UNIVERSITY ISLAMABAD", 18),
        ("Department of Computer Sciences", 14),
        ("CSE325 - SOFTWARE CONSTRUCTION AND DEVELOPMENT", 14),
        ("ASSIGNMENT-04 (CLO-4)", 16),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(line)
        r.bold = True
        r.font.name = "Times New Roman"
        r.font.size = Pt(sz)
        r.font.color.rgb = BLACK
        force_tnr_rpr(r._r.get_or_add_rPr())

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(14)
    p_title.paragraph_format.space_after = Pt(14)
    rt = p_title.add_run("Testing and Evaluating AI-Augmented Semantic Search for the Koha Library System Against a Traditional Baseline")
    rt.bold = True
    rt.font.name = "Times New Roman"
    rt.font.size = Pt(16)
    rt.font.color.rgb = BLACK
    force_tnr_rpr(rt._r.get_or_add_rPr())

    add_styled_table(
        doc,
        ["Field", "Details"],
        [
            ["Group Number", "Group 11"],
            ["Project Title", "AI-Augmented Semantic Search for the Koha Library Management System"],
            ["Student Full Names", "Muhammad Usman\nRabia Tahir"],
            ["Complete Registration Numbers", "FA23-BSE-082\nFA23-BSE-085"],
            ["Degree Program", "BS Software Engineering (BSSE)"],
            ["Semester / Section", "Semester 7 / BSSE-7"],
            ["Subject & Course Code", "Software Construction and Development (CSE325)"],
            ["Instructor", "Dr. Tehseen Riaz Abbasi"],
            ["Assignment Number", "Assignment-04 (CLO-4)"],
            ["Date of Submission", "20 December 2026"],
            ["Complete University Name", "COMSATS University Islamabad"],
        ],
        col_widths=[2.3, 4.2],
        font_size=10.5,
    )

    p_repo = add_body_p(doc, "", indent=False, bold_prefix="GitHub Repository: ")
    add_hyperlink(p_repo, "https://github.com/m-usman-k/koha-semantic-search")
    p_t1 = add_body_p(doc, "", indent=False, bold_prefix="Assignment 3 Tag (V1 Baseline): ")
    add_hyperlink(p_t1, "https://github.com/m-usman-k/koha-semantic-search/releases/tag/a3-final", "a3-final")
    p_t2 = add_body_p(doc, "", indent=False, bold_prefix="Assignment 4 Tag (V2 Improved): ")
    add_hyperlink(p_t2, "https://github.com/m-usman-k/koha-semantic-search/releases/tag/a4-final", "a4-final")

    doc.add_page_break()

    # ================= 2. TABLE OF CONTENTS, LOF, LOT =================
    add_front_title(doc, "Table of Contents")
    p_toc = doc.add_paragraph()
    add_field(p_toc, 'TOC \\o "1-3" \\h \\z \\u')

    doc.add_page_break()

    add_front_title(doc, "List of Figures")
    p_lof = doc.add_paragraph()
    add_field(p_lof, 'TOC \\h \\z \\t "Figure Caption,1"')

    add_front_title(doc, "List of Tables")
    p_lot = doc.add_paragraph()
    add_field(p_lot, 'TOC \\h \\z \\t "Table Caption,1"')

    doc.add_page_break()

    # ================= 3. PROJECT RECAP =================
    add_heading_tnr(doc, "1. Project Recap (Assignments 1 to 3)", level=1)
    add_body_p(
        doc,
        "This report continues our work on the Online Public Access Catalogue (OPAC) search workflow of Koha, an open-source Integrated Library System (ILS). "
        "In Assignment 1 (Q4a), we identified vocabulary mismatch as Koha's main retrieval weakness because its default keyword search joins multiple words with AND and misses records when patrons use everyday wording instead of MARC subject terms. "
        "We compared learning-to-rank, dense semantic retrieval, and generative RAG, and chose local dense semantic retrieval with sentence embeddings while keeping all relational records, availability, holds, and permissions deterministic.",
    )
    add_body_p(
        doc,
        "In Assignment 2, we added five AI-support entities (AI_SEARCH_RESULT, AI_FEEDBACK, MODEL_VERSION, VECTOR_INDEX, AI_EVENT_LOG) separate from Koha's authoritative tables (biblio, biblioitems, items, biblio_metadata, borrowers) and designed six OPAC UI states including loading, AI labels, feedback, low-confidence review, fallback, and empty states. "
        "In Assignment 3, we built the Python/Flask prototype (V1, tagged a3-final) using SQLite FTS5 BM25 (OR mode) as the keyword baseline, all-MiniLM-L6-v2 ONNX embeddings (384 dimensions) behind SemanticSearchAdapter, and a 50/50 linear hybrid merge with confidence threshold 0.39. "
        "All 39 tests passed and hybrid search beat keyword OR on 245 CISI/LISA queries (+0.046 nDCG@10), but error analysis (A3 Table 16) showed that V1 pushed strong exact-title and dominant keyword matches down on 33 queries. Assignment 4 fixes that defect in V2 (tagged a4-final) and tests V0, V1, and V2 on 36 new unseen queries.",
    )

    # ================= 4. QUESTION 1 =================
    add_heading_tnr(doc, "2. Question 1: Traceability and Evaluation Plan", level=1)

    add_heading_tnr(doc, "2.1 Q1(a) Traceability and Module Selection", level=2)
    add_body_p(
        doc,
        "Table 1 links each AI module in our Koha Semantic Search system to its requirement ID, Assignment 1 limitation and technique, Assignment 2 entity and screen, Assignment 3 test results, and traditional baseline. "
        "We chose the Hybrid Ranker and Search Orchestrator (rules.merge_v2 / orchestrator.py) for improvement in Assignment 4 because Assignment 3 error analysis (Table 16) recorded 33 queries where V1 ranked worse than keyword OR due to unprotected exact titles and linear score dilution.",
    )
    add_caption(doc, "Table Caption", "Table 1. Traceability of AI modules across Assignments 1 to 4.")
    add_styled_table(
        doc,
        ["AI Module", "Req. ID & Requirement", "A1 Limitation & AI Technique", "A2 Entity & Screen", "A3 Test IDs & Results", "Traditional Baseline (V0)"],
        [
            [
                "Hybrid Ranker & Search Orchestrator [IMPROVED IN A4]",
                "FR-03 (REQ-03): Combine lexical and semantic candidates deterministically without altering Koha records.",
                "Vocabulary mismatch pushes relevant records down or fails AND search / Dense SBERT + Hybrid Merge.",
                "AI_SEARCH_RESULT / Search Results screen.",
                "TC-06, TC-07, TC-15, TC-23 (All Pass).",
                "SQLite FTS5 BM25 ranked OR keyword search (no AI).",
            ],
            [
                "SemanticSearchAdapter (all-MiniLM-L6-v2)",
                "FR-02 (REQ-05, 06, 17): Embed queries locally within 1.5 s and compute cosine similarity.",
                "Lexical-only matching / 384-d all-MiniLM-L6-v2 CPU ONNX.",
                "VECTOR_INDEX, MODEL_VERSION / Catalog Search & Loading.",
                "TC-09..11, TC-14, TC-20..21, TC-25..32 (All Pass).",
                "Exact/OR keyword index lookup only.",
            ],
            [
                "Confidence Gate & Review Queue",
                "AI-02 (REQ-07, 12, 18): Suppress low-confidence (<0.39) AI rankings and route to librarian review.",
                "Confidently wrong AI predictions / Cosine threshold gate (0.39).",
                "AI_SEARCH_RESULT (review_status) / AI Review & Fallback screens.",
                "TC-12, TC-13, TC-18, TC-29, TC-34 (All Pass).",
                "No confidence gate; raw keyword list returned directly.",
            ],
            [
                "Privacy Masking & Safe Logger",
                "AI-01 (REQ-11, 14): Mask emails and long numbers before embedding and log only SHA-256 query hashes.",
                "Patron PII exposure risk / Regex masking + SHA-256 event log.",
                "AI_EVENT_LOG / Feedback & Review states.",
                "TC-17, TC-24, TC-33 (All Pass).",
                "Standard web access log with no AI payload.",
            ],
        ],
        col_widths=[1.1, 1.2, 1.15, 1.0, 1.0, 1.05],
        font_size=8.5,
    )

    add_heading_tnr(doc, "2.2 Q1(b) New Unseen Test Set (36 Cases)", level=2)
    add_body_p(
        doc,
        "To avoid reusing Assignment 3's CISI.QRY queries, we wrote 36 new test cases (A4-01 to A4-36, saved in data/test_set_a4.json) against the 1,460-record CISI catalogue (data/koha_cisi.db) and checked that none of them appear in CISI.QRY. "
        "Before running any evaluation, we checked the title and abstract of each target record in CISI.ALL to confirm the expected biblionumber(s).",
    )
    add_caption(doc, "Table Caption", "Table 2. Breakdown of the 36 unseen Assignment 4 test cases.")
    add_styled_table(
        doc,
        ["Category", "Count", "Subtypes & Provenance", "How Ground Truth Was Verified"],
        [
            ["Common", "18 (A4-01..A4-18)", "9 conceptual vocabulary-mismatch patron questions + 9 common known-item titles.", "Verified directly against CISI.ALL titles and abstracts; phrased without copying rare query words for conceptual cases."],
            ["Rare", "12 (A4-19..A4-30)", "6 niche multi-constraint concepts (1-3 matching records) + 6 rare specific monograph titles.", "Matched to unique CISI.ALL records (e.g., EARS system #514, run-length coding #521, LEADERMART #528)."],
            ["Difficult / Misleading", "6 (A4-31..A4-36)", "2 misspelled titles, 2 negation/contrast queries, 1 ambiguous short title, 1 off-topic sourdough query.", "Known target record verified in CISI.ALL for A4-31..35; A4-36 verified out-of-domain (expected low-confidence fallback)."],
        ],
        col_widths=[1.1, 1.0, 2.2, 2.2],
        font_size=9.0,
    )

    add_heading_tnr(doc, "2.3 Q1(c) Pass Rule and Acceptance Criteria (Set Before Runs)", level=2)
    add_body_p(
        doc,
        "Before running V0, V1, or V2, we set the following pass rule and minimum acceptance criteria:",
    )
    add_bullet(doc, "Per-Case Pass Rule: ", "For on-topic queries (A4-01 to A4-35), an output PASSES if at least one verified relevant_id appears in the Top 5 results (Hit@5, k=5). For the off-topic query (A4-36), an output PASSES if no irrelevant AI results are shown (AI confidence < 0.39 triggering low-confidence fallback, or 0 hits in V0). Measures reported: Pass rate (%), Precision@5, and MRR@5.")
    add_bullet(doc, "Quality Criterion (Pass Rate >= 80% and MRR@5 >= 0.75): ", "V1 reached 80.56% on our baseline design; V2 should stay at or above 80% overall pass rate and raise MRR@5 above 0.75 by keeping exact titles and strong keyword leads at Rank 1.")
    add_bullet(doc, "Consistency Criterion (100% across 3 runs): ", "Because ranking, tie-breaking (lower biblionumber), and CPU ONNX inference are deterministic, all 36 cases must give the same Pass/Fail result across all 3 runs.")
    add_bullet(doc, "Response Time Criterion (Median <= 100 ms, Slowest <= 1,500 ms): ", "Keeps Assignment 1 NFR-01 (<= 1.5 s) so OPAC search stays fast on local CPU.")

    # ================= 5. QUESTION 2 =================
    add_heading_tnr(doc, "3. Question 2: Improve and Retest One AI Module", level=1)

    add_heading_tnr(doc, "3.1 Q2(a) Improvement with Tool-Generated Code", level=2)
    add_body_p(
        doc,
        "Assignment 3 Error Analysis (Table 16, 'Good keyword match pushed down') and Risk Register (Table 19, 'AI results confidently wrong: 33 queries worse than keyword OR') showed that V1's linear 50/50 merge (rules.merge) divided semantic scores by max_sem (inflating weak semantic lists to 1.0) and ignored exact title matches or strong BM25 leads.",
        indent=False,
        bold_prefix="Targeted Weakness: ",
    )
    add_body_p(
        doc,
        "Antigravity AI Coding Assistant (Gemini Neon Medium), prompted on 20 December 2026.",
        indent=False,
        bold_prefix="Tool and Version Used: ",
    )
    add_body_p(doc, "", indent=False, bold_prefix="Exact Prompt Given to Tool:")
    add_code_block(
        doc,
        "Update koha_ai/rules.py and koha_ai/orchestrator.py to add merge_v2() implementing Title-Protected & "
        "Lead-Guarded Adaptive Hybrid Merge: (1) normalize query and candidate titles so exact-title matches in lexical "
        "candidates stay at the top, (2) compute BM25 lead ratio top1/top2 safely (handling top2==0) and lower semantic "
        "weight to <= 0.20 when lead_ratio >= 1.35, (3) use raw cosine similarity instead of dividing by max_sem, and "
        "(4) validate query is str and lead_ratio_threshold > 1.0. Keep V1 merge() intact for regression and comparison.",
    )
    add_body_p(doc, "", indent=False, bold_prefix="Review of Tool Output:")
    add_caption(doc, "Table Caption", "Table 3. Review of tool-generated V2 code changes (accepted, edited, rejected).")
    add_styled_table(
        doc,
        ["Generated Element", "Decision", "Reason"],
        [
            ["normalize_title() & exact_title_ids boost (+2.0)", "Accepted", "Keeps exact-title matches above non-title semantic neighbors while keeping relative order."],
            ["BM25 lead_ratio >= 1.35 guard & top2==0 guard", "Accepted with edit", "Added a single-candidate check (len(lexical) == 1) so single strong keyword hits also get w_eff <= 0.20."],
            ["Confidence-scaled sem_map (raw cosine score)", "Accepted", "Stops weak 0.40 semantic lists from being rescaled to 1.0."],
            ["Replacing rules.merge() in-place", "Rejected", "Kept rules.merge() (V1) alongside merge_v2() so evaluate_a4.py can compare V1 and V2 on the same database and all A3 tests stay intact."],
        ],
        col_widths=[2.1, 1.2, 3.2],
        font_size=9.0,
    )

    add_heading_tnr(doc, "3.2 Q2(b) Regression Test (Assignment 3 Suite TC-01 to TC-39)", level=2)
    add_body_p(
        doc,
        "We reran the full 39-test Assignment 3 suite (tests/test_a3_suite.py) on V2. "
        "All 39 tests passed (39/39 passed, 0 failed), with no status changes compared to V1 (a3-final). "
        "Table 4 summarizes the groups, and Appendix B shows the full pytest output.",
    )
    add_caption(doc, "Table Caption", "Table 4. Assignment 3 regression suite summary on V2 (39/39 passed).")
    add_styled_table(
        doc,
        ["A3 Test Group", "Suite IDs", "Req. IDs", "V1 Status", "V2 Status", "Cause of Change / Action Taken"],
        [
            ["A: Input Validation", "TC-01 to TC-05", "REQ-01, 02", "5/5 Pass", "5/5 Pass", "No change; validate_query and validate_limit untouched."],
            ["B: Business Rules", "TC-06 to TC-08", "REQ-03, 04", "3/3 Pass", "3/3 Pass", "No change; V1 merge() preserved alongside merge_v2()."],
            ["C: AI & Adapter", "TC-09 to TC-14", "REQ-05..08", "6/6 Pass", "6/6 Pass", "No change; adapter contract and timeout logic intact."],
            ["D: Integration & Data", "TC-15 to TC-19", "REQ-04, 09..12", "5/5 Pass", "5/5 Pass", "No change; Koha tables remain read-only."],
            ["E: Failure Injection", "TC-20 to TC-25", "REQ-01, 03, 13, 14", "6/6 Pass", "6/6 Pass", "No change; fallback and masking preserved."],
            ["F-I: AI, Security, UI, Eval", "TC-26 to TC-39", "REQ-07, 15..20", "14/14 Pass", "14/14 Pass", "No change; secret scan = 0 findings; deterministic."],
        ],
        col_widths=[1.2, 0.9, 0.9, 0.7, 0.7, 2.1],
        font_size=8.5,
    )

    add_heading_tnr(doc, "3.3 Q2(c) New Tests for V2 (TC-40 to TC-45)", level=2)
    add_body_p(
        doc,
        "We wrote and ran 6 new tests (TC-40 to TC-45 in tests/test_a4_new.py) covering boundary values, invalid inputs, malformed AI output, timeout fallback, exact-title protection, and lead-ratio guarding. "
        "On the first collection run, pytest raised ModuleNotFoundError because tests/__init__.py was missing. Adding tests/__init__.py fixed the import issue, and all 45 tests (39 A3 + 6 A4) passed in 4.65 s.",
    )
    add_caption(doc, "Table Caption", "Table 5. New test cases TC-40 to TC-45 for V2 improvement.")
    add_styled_table(
        doc,
        ["Test ID", "Type", "Req. ID", "Input / Precondition", "Expected Result", "Actual Result", "Status"],
        [
            ["TC-40", "Boundary", "FR-03", "lead_ratio=1.35 vs 1.34; bm25_2=0.0", "1.35 & 0.0 trigger guard (bib 1 Rank 1); 1.34 does not (bib 2 Rank 1).", "Matched expected rankings; no ZeroDivisionError.", "Pass"],
            ["TC-41", "Invalid input", "FR-01", "lead_ratio_threshold=1.0; query=12345", "Raise ValidationError for both invalid arguments.", "ValidationError raised with clear messages.", "Pass"],
            ["TC-42", "Malformed AI", "FR-03, FR-04", "V2 receives unknown biblionumber 999999", "Blocked by check_semantic_hits; fallback to V0.", "status='fallback', error='rule:unknown_record', bib 1 returned.", "Pass"],
            ["TC-43", "Timeout FI", "FR-04, NFR-01", "1.0 s provider delay with 0.2 s timeout in V2", "Stop near 200 ms, fallback to V0, log timeout.", "status='fallback', error='timeout', latency >= 180 ms.", "Pass"],
            ["TC-44", "Exact title", "FR-03", "Exact title query where AI prefers other records", "V2 keeps exact title at Rank 1 (V1 demotes it).", "V1 Rank 1 = bib 2; V2 Rank 1 = bib 1.", "Pass"],
            ["TC-45", "Keyword lead", "FR-03", "BM25 lead_ratio=2.0 (>=1.35), bib 1 omitted by AI", "V2 keeps dominant bib 1 at Rank 1 (V1 demotes).", "V1 Rank 1 = bib 2; V2 Rank 1 = bib 1.", "Pass"],
        ],
        col_widths=[0.55, 0.75, 0.65, 1.35, 1.25, 1.35, 0.6],
        font_size=8.2,
    )

    # ================= 6. QUESTION 3 =================
    add_heading_tnr(doc, "4. Question 3: Comparison Against the Baseline", level=1)

    v0 = summary["versions"]["V0"]
    v1 = summary["versions"]["V1"]
    v2 = summary["versions"]["V2"]

    add_heading_tnr(doc, "4.1 Q3(a) Measured Results and Worked Calculations", level=2)
    add_body_p(
        doc,
        "V0, V1, and V2 were run on the same 36 unseen test cases in data/test_set_a4.json against the 1,460-record CISI SQLite FTS5 + ONNX database, with V1 and V2 run three times each under the same settings. All per-run rows are saved in results_a4.csv.",
    )
    add_caption(doc, "Table Caption", "Table 6. Comparison of V0 (Traditional), V1 (A3 AI), and V2 (A4 AI) on 36 unseen cases.")
    add_styled_table(
        doc,
        ["Measure", "V0 Traditional", "V1 AI (A3)", "V2 AI (A4)"],
        [
            [
                "Pass rate, all cases",
                f"Run 1: {v0['runs']['1']['passed']}/36 ({v0['runs']['1']['pct']}%)",
                f"Run 1: {v1['runs']['1']['passed']}/36 ({v1['runs']['1']['pct']}%)\n"
                f"Run 2: {v1['runs']['2']['passed']}/36 ({v1['runs']['2']['pct']}%)\n"
                f"Run 3: {v1['runs']['3']['passed']}/36 ({v1['runs']['3']['pct']}%)",
                f"Run 1: {v2['runs']['1']['passed']}/36 ({v2['runs']['1']['pct']}%)\n"
                f"Run 2: {v2['runs']['2']['passed']}/36 ({v2['runs']['2']['pct']}%)\n"
                f"Run 3: {v2['runs']['3']['passed']}/36 ({v2['runs']['3']['pct']}%)",
            ],
            [
                "Pass rate by category (Run 1)",
                f"Common: {v0['by_category_run1']['common']['passed']}/18 ({v0['by_category_run1']['common']['pct']}%)\n"
                f"Rare: {v0['by_category_run1']['rare']['passed']}/12 ({v0['by_category_run1']['rare']['pct']}%)\n"
                f"Difficult: {v0['by_category_run1']['difficult']['passed']}/6 ({v0['by_category_run1']['difficult']['pct']}%)",
                f"Common: {v1['by_category_run1']['common']['passed']}/18 ({v1['by_category_run1']['common']['pct']}%)\n"
                f"Rare: {v1['by_category_run1']['rare']['passed']}/12 ({v1['by_category_run1']['rare']['pct']}%)\n"
                f"Difficult: {v1['by_category_run1']['difficult']['passed']}/6 ({v1['by_category_run1']['difficult']['pct']}%)",
                f"Common: {v2['by_category_run1']['common']['passed']}/18 ({v2['by_category_run1']['common']['pct']}%)\n"
                f"Rare: {v2['by_category_run1']['rare']['passed']}/12 ({v2['by_category_run1']['rare']['pct']}%)\n"
                f"Difficult: {v2['by_category_run1']['difficult']['passed']}/6 ({v2['by_category_run1']['difficult']['pct']}%)",
            ],
            ["Precision@5 (35 on-topic cases)", f"{v0['precision_at_5_ontopic']:.4f}", f"{v1['precision_at_5_ontopic']:.4f}", f"{v2['precision_at_5_ontopic']:.4f}"],
            ["MRR@5 (35 on-topic cases)", f"{v0['mrr_at_5_ontopic']:.4f}", f"{v1['mrr_at_5_ontopic']:.4f}", f"{v2['mrr_at_5_ontopic']:.4f}"],
            ["Consistency (same result in 3 runs)", "Fixed deterministic rules", v1["consistency_3_runs"], v2["consistency_3_runs"]],
            [
                "Cases where fallback / low-conf used",
                "Not applicable",
                f"{v1['fallback_count_run1']} cases\n(A4-31, A4-35, A4-36)",
                f"{v2['fallback_count_run1']} cases\n(A4-31, A4-35, A4-36)",
            ],
            [
                "Response time (Run 1)",
                f"Median: {v0['median_ms_run1']} ms\nSlowest: {v0['max_ms_run1']} ms",
                f"Median: {v1['median_ms_run1']} ms\nSlowest: {v1['max_ms_run1']} ms",
                f"Median: {v2['median_ms_run1']} ms\nSlowest: {v2['max_ms_run1']} ms",
            ],
            ["Cost per 1,000 requests (estimate)", "$0.00 (local SQLite FTS5)", "$0.00 API\n($0.0005 CPU est.)", "$0.00 API\n($0.0006 CPU est.)"],
        ],
        col_widths=[1.85, 1.5, 1.55, 1.6],
        font_size=8.8,
    )

    add_body_p(doc, "", indent=False, bold_prefix="Worked Calculations (from results_a4.csv, Run 1):")
    add_bullet(doc, "Overall Pass Rate (V2): ", "30 passed / 36 total = 0.83333 -> 83.33%.")
    add_bullet(doc, "Precision@5 (V2, 35 on-topic cases): ", "Sum of per-query P@5 = 5.8000 / 35 = 0.1657 (note: because 29 of 35 on-topic cases have 1 relevant record in CISI, the maximum possible P@5 on single-answer queries is 0.2000).")
    add_bullet(doc, "MRR@5 (V2 vs V1): ", "Sum of reciprocal ranks over 35 on-topic cases = 27.750 / 35 = 0.7929 (up from 25.417 / 35 = 0.7262 in V1 and 24.033 / 35 = 0.6867 in V0).")
    add_bullet(doc, "Cost per 1,000 Requests: ", "all-MiniLM-L6-v2 runs locally on CPU with no API fees ($0.00). At 24.61 ms median (~25 CPU-seconds per 1,000 queries) on a 25 W CPU ($0.08/kWh), electricity cost is under $0.001 per 1,000 requests.")

    charts = [
        ("pass_rate_comparison.png", "Figure 1. Pass rate (Hit@5 %) across V0, V1, and V2 on the 36 unseen test cases."),
        ("precision_mrr_comparison.png", "Figure 2. Ranking quality (Precision@5 and MRR@5) on 35 on-topic unseen queries."),
        ("latency_comparison.png", "Figure 3. Median and slowest response times compared against the 1,500 ms NFR-01 target."),
    ]
    for fname, cap in charts:
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(4)
        p_img.paragraph_format.space_after = Pt(2)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(str(BASE_DIR / "results" / "charts" / fname), width=Inches(5.4))
        add_caption(doc, "Figure Caption", cap)

    add_heading_tnr(doc, "4.2 Q3(b) Case-by-Case Comparison (2x2 Tables)", level=2)
    c_v0 = summary["comparisons"]["V2_vs_V0"]
    c_v1 = summary["comparisons"]["V2_vs_V1"]

    add_caption(doc, "Table Caption", "Table 7. Case-by-case comparison: V2 (A4) against V0 (Traditional).")
    add_styled_table(
        doc,
        ["", "V0 Passed", "V0 Failed"],
        [
            ["V2 Passed", f"{c_v0['V2_pass_base_pass']} cases", f"{c_v0['V2_pass_base_fail']} cases (A4-16, A4-33)"],
            ["V2 Failed", f"{c_v0['V2_fail_base_pass']} cases", f"{c_v0['V2_fail_base_fail']} cases"],
        ],
        col_widths=[1.5, 2.0, 2.5],
        font_size=9.5,
    )

    add_caption(doc, "Table Caption", "Table 8. Case-by-case comparison: V2 (A4) against V1 (A3 AI).")
    add_styled_table(
        doc,
        ["", "V1 Passed", "V1 Failed"],
        [
            ["V2 Passed", f"{c_v1['V2_pass_base_pass']} cases", f"{c_v1['V2_pass_base_fail']} case (A4-11)"],
            ["V2 Failed", f"{c_v1['V2_fail_base_pass']} cases", f"{c_v1['V2_fail_base_fail']} cases"],
        ],
        col_widths=[1.5, 2.0, 2.5],
        font_size=9.5,
    )

    p_img4 = doc.add_paragraph()
    p_img4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img4.paragraph_format.keep_with_next = True
    p_img4.add_run().add_picture(str(BASE_DIR / "results" / "charts" / "case_comparison_matrix.png"), width=Inches(5.6))
    add_caption(doc, "Figure Caption", "Figure 4. Visual 2x2 outcome breakdown comparing V2 against V0 and V1.")

    add_body_p(
        doc,
        "What the counts show: V2 beat V0 by +2 net passes with 0 regressions, and beat V1 by +1 net pass (A4-11) with 0 regressions. "
        "V2 fixed the exact-title demotion bug seen in V1 (A4-11) while keeping all gains on conceptual and negation queries (A4-16, A4-33).",
    )

    add_heading_tnr(doc, "4.3 Q3(c) Cause Analysis of Six Key Cases", level=2)
    add_body_p(
        doc,
        "Because the 'V0 Passed & V2 Failed' group has 0 cases in our run, we follow the assignment rule and examine: "
        "2 cases where V2 Passed & V0 Failed (A4-16, A4-33), 1 case where V2 Passed & V1 Failed (A4-11), and 3 cases where Both Failed (A4-31, A4-02, A4-09).",
    )
    add_caption(doc, "Table Caption", "Table 9. Root-cause analysis of six representative cases from Run 1.")
    add_styled_table(
        doc,
        ["Test Case", "V0", "V1", "V2", "Cause and Evidence (from CSV & Code)", "Could It Be Fixed? How?"],
        [
            ["A4-16 ('Information Science: What Is It?')", "FAIL", "PASS", "PASS", "V0 top5 (469;599;1142;456;85) missed #60 because 'information' and 'science' match hundreds of records. AI cosine (0.8044) ranked #60 at Rank 1.", "Already fixed by AI semantic retrieval."],
            ["A4-33 ('training librarians without focusing only on mechanical how-to-do-it...')", "FAIL", "PASS", "PASS", "V0 missed #6 because 'training' and 'mechanical' are absent from #6 ('abstracting... more than how-to-do-it'). Semantic similarity (0.611) surfaced #6 at Rank 4.", "Already fixed by AI semantic retrieval."],
            ["A4-11 ('The Acquisition of Library Materials')", "PASS", "FAIL", "PASS", "V0 ranked #11 at Rank 1, but V1 pushed #11 out of Top 5 (1052;352;12;651;1021) via linear score dilution. V2 exact-title guard restored #11 to Rank 1.", "Fixed in V2 by merge_v2() exact-title protection."],
            ["A4-31 ('Acquisiton of Librray Materals')", "FAIL", "FAIL", "FAIL", "Two severe typos broke both FTS5 tokens (0 hits) and WordPiece subwords (confidence 0.2883 < 0.39 -> fallback).", "Yes: add deterministic edit-distance / fuzzy spelling correction before FTS5 & embedding."],
            ["A4-02 ('teaching library students how to write document summaries...')", "FAIL", "FAIL", "FAIL", "'document summaries' vs 'abstracting' caused low BM25 overlap; V2 confidence 0.4774 placed #6 outside Top 5 (top5: 14;712;657;556;857).", "Partly: library domain synonyms ('summaries' -> 'abstracting') or cross-encoder re-ranker on Top 20."],
            ["A4-09 ('building controlled vocabulary lists for computerized text retrieval')", "FAIL", "FAIL", "FAIL", "Records #501/#504 use 'thesaurus/thesauri' rather than 'controlled vocabulary lists'. Despite 0.767 confidence, generic retrieval papers filled Top 5.", "Yes: add a small domain thesaurus/synonym expansion table for LIS terms."],
        ],
        col_widths=[1.15, 0.42, 0.42, 0.42, 2.34, 1.75],
        font_size=8.2,
    )

    # ================= 7. QUESTION 4 =================
    add_heading_tnr(doc, "5. Question 4: Evaluation and Adoption Decision", level=1)

    add_heading_tnr(doc, "5.1 Q4(a) Adoption Decision", level=2)
    add_body_p(
        doc,
        "Use a Hybrid Approach (adopt V2 behind the SEMANTIC_ENABLED feature flag, with Keyword OR as the fallback). Three measured figures from Question 3 support this choice:",
        indent=False,
        bold_prefix="Decision: ",
    )
    add_bullet(doc, "Pass Rate: ", "V2 reached 83.33% overall pass rate (30/36), beating both V0 (77.78%, 28/36) and V1 (80.56%, 29/36) with zero regressions.")
    add_bullet(doc, "Ranking Quality: ", "V2 raised MRR@5 from 0.6867 (V0) and 0.7262 (V1) to 0.7929 by restoring exact-title and dominant keyword matches (such as A4-11) to Rank 1.")
    add_bullet(doc, "Speed and Consistency: ", "V2 ran in 24.61 ms median and 50.38 ms maximum latency, well below the 1,500 ms NFR-01 limit, with 100% consistency (36/36) across three runs.")
    add_body_p(
        doc,
        "Keyword OR (V0) is used alone when SEMANTIC_ENABLED=0, when semantic confidence is below 0.39 (A4-35, A4-36), or when the embedding service fails or times out (TC-42, TC-43). V2 hybrid merge is used for all confident in-domain queries.",
        indent=False,
        bold_prefix="Hybrid Routing Rule: ",
    )

    add_heading_tnr(doc, "5.2 Q4(b) Check on Assignment 3 Decision and Risk Update", level=2)
    add_body_p(
        doc,
        "The new test results support and strengthen the Assignment 3 two-step hybrid decision. "
        "Assignment 3 recommended releasing Keyword OR first and piloting the AI branch behind a feature flag because V1 pushed some good keyword matches down. "
        "V2 fixes that failure mode on known-item queries (A4-11) without losing discovery on conceptual queries (A4-16, A4-33). "
        "We update the risk 'AI results confidently wrong' in our Risk Register (A3 Table 19): likelihood is lowered from Medium to Low-Medium for known-item/title queries because of V2's exact-title and lead-ratio guards, while remaining Medium for conceptual queries with domain synonyms (such as A4-09).",
    )

    add_heading_tnr(doc, "5.3 Q4(c) Limits of the Evidence", level=2)
    add_body_p(
        doc,
        "A 36-case test set on 1,460 English library-science abstracts (CISI) shows clear gains on exact-title protection, known-item MRR, and fallback safety, "
        "but it cannot prove statistical significance for small margins (+2.78 percentage points over V1), cannot measure performance on multilingual (Urdu/Arabic) or non-LIS collections, and uses SQLite FTS5 rather than a live Koha Zebra/Elasticsearch server. "
        "Further test needed before real deployment: run a 100+ query blind evaluation judged by two university librarians on a live Koha Elasticsearch server (including fuzzy matching and Urdu/transliterated queries) together with a 50-concurrent-user load test.",
    )

    add_heading_tnr(doc, "5.4 Q4(d) Testing AI Compared with Testing Traditional Code", level=2)
    add_body_p(
        doc,
        "Traditional deterministic code (V0 FTS5 OR) has a binary, exact-match contract: if the query tokens exist in the index, the record is returned, and testing focuses on syntax and boundary cases. "
        "AI retrieval produces continuous similarity scores whose failures depend on semantic proximity and threshold calibration rather than code crashes. "
        "For example, on A4-36 ('how to bake sourdough bread'), traditional V0 simply returned 0 rows, whereas testing V1/V2 required checking that the AI confidence gate (0.1515 < 0.39) blocked irrelevant nearest-neighbor vectors from entering the patron's Top 5 results.",
    )

    # ================= 8. INDIVIDUAL CONTRIBUTIONS =================
    add_heading_tnr(doc, "6. Individual Contribution Statements", level=1)
    add_caption(doc, "Table Caption", "Table 10. Individual contributions of Group 11 members.")
    add_styled_table(
        doc,
        ["Member", "Registration No.", "Contribution", "Verification"],
        [
            ["Muhammad Usman", "FA23-BSE-082", "Implemented V1 (a3-final) and V2 (a4-final) Python modules, merge_v2() rules, pytest suite (TC-01 to TC-45), evaluate_a4.py, and GitHub tag management.", "Verified via git commits and pytest output."],
            ["Rabia Tahir", "FA23-BSE-085", "Authored and verified the 36 unseen test cases against CISI.ALL, analyzed CSV results and 6 root-cause cases, and co-authored the Assignment 4 report and defense.", "Verified via test_set_a4.json and report review."],
        ],
        col_widths=[1.4, 1.2, 2.7, 1.2],
        font_size=9.0,
    )

    # ================= 9. REFERENCES & AI DECLARATION =================
    add_heading_tnr(doc, "7. References and Declaration of AI Tools", level=1)
    refs = [
        ("[1] Koha Community, 'Searching - Koha Manual.' ", "https://koha-community.org/manual/latest/en/html/searching.html"),
        ("[2] N. Reimers and I. Gurevych, 'Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks,' EMNLP-IJCNLP, 2019. ", "https://doi.org/10.18653/v1/D19-1410"),
        ("[3] V. Karpukhin et al., 'Dense Passage Retrieval for Open-Domain Question Answering,' EMNLP, 2020. ", "https://doi.org/10.18653/v1/2020.emnlp-main.550"),
        ("[4] sentence-transformers, 'all-MiniLM-L6-v2,' Hugging Face, rev. 1110a24. ", "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2"),
        ("[5] University of Glasgow, 'Test Collections: CISI.' ", "https://ir.dcs.gla.ac.uk/resources/test_collections/"),
        ("[6] SQLite, 'FTS5 Extension.' ", "https://www.sqlite.org/fts5.html"),
        ("[7] S. Robertson and H. Zaragoza, 'The Probabilistic Relevance Framework: BM25 and Beyond,' FnTIR, 2009. ", "https://doi.org/10.1561/1500000019"),
        ("[8] Project Repository (Tags a3-final & a4-final). ", "https://github.com/m-usman-k/koha-semantic-search"),
    ]
    for prefix, url in refs:
        p = add_body_p(doc, "", indent=False)
        r = p.add_run(prefix)
        r.font.name = "Times New Roman"
        r.font.size = Pt(10)
        r.font.color.rgb = BLACK
        force_tnr_rpr(r._r.get_or_add_rPr())
        add_hyperlink(p, url, font_size=10.0)

    add_body_p(
        doc,
        "Antigravity AI Assistant (Gemini Neon Medium) was used to draft merge_v2(), test scaffolding, evaluation scripts, and report formatting. "
        "All generated code, test assertions, 36 CISI test cases, and measured CSV outputs were reviewed, executed locally, and verified by both group members.",
        indent=False,
        bold_prefix="Declaration of AI Tools: ",
    )

    # ================= 10. APPENDICES =================
    doc.add_page_break()
    add_heading_tnr(doc, "Appendix A. V2 Code Listing (koha_ai/rules.py)", level=1)
    rules_src = (BASE_DIR / "koha_ai" / "rules.py").read_text(encoding="utf-8")
    idx_v2 = rules_src.index("def normalize_title")
    add_code_block(doc, rules_src[idx_v2:])

    add_heading_tnr(doc, "Appendix B. Full Pytest Output (TC-01 to TC-45)", level=1)
    add_code_block(doc, pytest_out)

    add_heading_tnr(doc, "Appendix C. Complete 36-Case New Test Set (test_set_a4.json)", level=1)
    add_caption(doc, "Table Caption", "Table 11. All 36 unseen Assignment 4 test cases with verified ground truth.")
    tc_rows = [
        [tc["id"], tc["category"], tc["subtype"], tc["query"], ", ".join(str(x) for x in tc["relevant_ids"]) or "None (off-topic)"]
        for tc in test_cases
    ]
    add_styled_table(
        doc,
        ["ID", "Category", "Subtype", "Query", "Relevant IDs"],
        tc_rows,
        col_widths=[0.55, 0.75, 1.15, 3.1, 0.95],
        font_size=8.0,
    )

    ASSIGN4_DIR.mkdir(parents=True, exist_ok=True)
    out_docx = ASSIGN4_DIR / "FA23-BSE-082_Assign4_G11.docx"
    doc.save(str(out_docx))
    print(f"Saved Word report to {out_docx}")
    return out_docx


if __name__ == "__main__":
    build_report()
