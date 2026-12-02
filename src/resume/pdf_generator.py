"""Selectable resume PDFs. The default is the original, compact layout.

Input is the project's markdown-like text (see ResumeDocument): three header lines, then `## Section`, `### Job or school`,
`- bullet` and plain lines. Beyond the plain format it understands:

* `*italic*`, `**bold**`, and `***both***` spans inside resume lines.
* Pipe-separated contacts can be plain text or `[Display text](destination)`.
* `#### Project | optional description` within a job groups the following bullets without creating another employer.
* A line that is only `*italic text*` straight after a `###` job line: an employer descriptor, shown on the employer line.
* A `###` line without dates but with a pipe (`Open Shelves | FastAPI, React`): a project header, bold name and italic stack.
* `Group: a, b, c` lines in a skills section: an aligned two-column table.

Named layouts promote whole sections without altering the draft. `max_pages` fits within a
small range of readable sizes; content that still needs another page flows onto it.

Two-column PDFs write the masthead once, then the main column before the side column
on each page, even when the side column is on the left. Some applicant tracking systems
sort text by coordinates instead and may interleave columns; use a single column when
machine reading order matters.
"""

import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    MultiCol,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .emphasis import emphasis_runs, plain_emphasis
from .selection import included_markdown
from .templates import DEFAULT_TEMPLATE, Layout, ResumeFormat, get_format, section_kind
from .typography import Typography

_BLUE = colors.HexColor("#183A8F")
_MUTED = colors.HexColor("#4A4A4A")
_FONT, _FONT_BOLD, _FONT_ITALIC = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"

# Body type at scale 1.0 is 9.5pt; the floor of 0.95 keeps it at about 9pt, the size of the resume this style follows.
_FIT_SCALES = (1.0, 0.98, 0.96, 0.95)


def _register_lato() -> None:
    """Use Lato when installed, while keeping PDF generation portable."""
    roots = (
        Path("C:/Windows/Fonts"),
        Path("/usr/share/fonts/truetype/lato"),
        Path("/usr/share/fonts/truetype/google-fonts/lato"),
        Path("/usr/local/share/fonts"),
    )
    for root in roots:
        regular = root / "Lato-Regular.ttf"
        bold = root / "Lato-Bold.ttf"
        italic = root / "Lato-Italic.ttf"
        if all(path.is_file() for path in (regular, bold, italic)):
            pdfmetrics.registerFont(TTFont("ResumeLato", str(regular)))
            pdfmetrics.registerFont(TTFont("ResumeLato-Bold", str(bold)))
            pdfmetrics.registerFont(TTFont("ResumeLato-Italic", str(italic)))
            both = root / "Lato-BoldItalic.ttf"
            if both.is_file():
                pdfmetrics.registerFont(TTFont("ResumeLato-BoldItalic", str(both)))
            pdfmetrics.registerFontFamily(
                "ResumeLato",
                normal="ResumeLato",
                bold="ResumeLato-Bold",
                italic="ResumeLato-Italic",
                boldItalic="ResumeLato-BoldItalic" if both.is_file() else "ResumeLato-Italic",
            )
            return


_register_lato()
if "ResumeLato" in pdfmetrics.getRegisteredFontNames():
    _FONT, _FONT_BOLD, _FONT_ITALIC = "ResumeLato", "ResumeLato-Bold", "ResumeLato-Italic"


def _styles(scale: float, prefs: Typography = Typography()) -> SimpleNamespace:
    def sz(value: float) -> float:
        return round(value * scale, 2)

    def style(name: str, size: float, **kw) -> ParagraphStyle:
        kw.setdefault("fontName", _FONT)
        custom_leading = prefs.line_height if name in {"Body", "Bullet", "Company", "SkillText", "SkillLabel"} else None
        kw.setdefault("leading", sz(size * (custom_leading or 1.22)))
        return ParagraphStyle(name, fontSize=sz(size), **kw)

    sub = style("SubHeader", 10.5, fontName=_FONT_BOLD, keepWithNext=1)
    project = sub.clone("Project", fontName=_FONT, spaceAfter=sz(2))
    return SimpleNamespace(
        header=(
            style("Name", 22, fontName=_FONT_BOLD, alignment=TA_CENTER, leading=sz(26), spaceAfter=sz(2)),
            style("Subtitle", 10.5, alignment=TA_CENTER, spaceAfter=sz(1.5)),
            style("Contact", 9.5, alignment=TA_CENTER, spaceAfter=sz(3)),
        ),
        section=style("Section", 11, fontName=_FONT_BOLD, textColor=_BLUE, spaceBefore=sz(7), spaceAfter=sz(1.5),
                      keepWithNext=1),
        sub=sub, project=project,
        work_project=project.clone("WorkProject", leftIndent=sz(4), spaceBefore=sz(2.5), spaceAfter=sz(1)),
        dates=style("Dates", 9.5, alignment=TA_RIGHT),
        company=style("Company", 9.5, fontName=_FONT_ITALIC, textColor=_MUTED, spaceAfter=sz(1.5)),
        body=style("Body", 9.5, spaceAfter=sz(2)),
        bullet=style("Bullet", 9.5, leftIndent=sz(10), firstLineIndent=sz(-7), spaceAfter=sz(1.6)),
        skill_label=style("SkillLabel", 9.5, fontName=_FONT_BOLD),
        skill_text=style("SkillText", 9.5),
        scale=scale,
    )


_RE_TITLE_COMPANY_DATES = re.compile(r"^(.+?),\s+(.+?)\s+\((.+)\)\s*$")
_RE_TITLE_DATES = re.compile(r"^(.+?)\s+\((.+)\)\s*$")
_RE_HAS_DATE = re.compile(r"\b(?:19|20)\d\d\b|\bPresent\b|\bCurrent\b", re.I)
_RE_DESCRIPTOR = re.compile(r"^\*(?!\*)(.+?)(?<!\*)\*$")

# Emails, explicit http(s) URLs, and bare linkedin/github paths become clickable links.
_RE_LINK = re.compile(
    r"(?:mailto:)?[\w.+-]+@[\w-]+\.[\w.-]+"
    r"|https?://[^\s|<>]+"
    r"|(?:[\w-]+\.)?(?:linkedin|github)\.com/[^\s|<>]+", re.I
)
_CONTACT_TOKENS = re.compile(r"(?:\\.|[^\\|]|\\$)+|\|")
_NAMED_CONTACT = re.compile(r"\[((?:\\.|[^\]\\])*)\]\((.*)\)")


def _unescape_contact(text):
    return re.sub(r"\\([\\|[\]()])", r"\1", text)


def _contact_uri(value):
    if not value or re.search(r'[\s<>"\\\x00-\x1f\x7f]', value):
        return None
    if re.fullmatch(r"mailto:[\w.+-]+@[\w-]+(?:\.[\w-]+)+|tel:\+?\d[\d().-]*", value, re.I):
        return value
    if re.match(r"https?://", value, re.I):
        try:
            url = urlsplit(value)
            if url.hostname and url.username is None and (url.port is None or url.port > 0):
                return value
        except ValueError:
            pass
    return None


def _bare_link_parts(text, contact=False):
    pos = 0
    for match in _RE_LINK.finditer(text):
        token = match.group(0).rstrip(".,;:)")
        end = match.start() + len(token)
        yield text[pos:match.start()], None
        label = token
        if token.lower().startswith("mailto:"):
            href, label = token, token[7:]
        elif "@" in token and "/" not in token:
            href = f"mailto:{token}"
        elif token.lower().startswith(("http://", "https://")):
            href = token
        else:
            href = f"https://{token}"
        if contact:
            href = _contact_uri(href)
            if href and href.lower().startswith(("http://", "https://")):
                url = urlsplit(href)
                if url.hostname == "linkedin.com" or url.hostname.endswith(".linkedin.com"):
                    label = "linkedin.com" + url.path.rstrip("/")
        yield label, href
        pos = end
    yield text[pos:], None


def link_parts(text: str, *, contact=False):
    """Return display text and URI separately. An empty explicit target stays plain text."""
    if not contact:
        yield from _bare_link_parts(text)
        return
    for token in _CONTACT_TOKENS.finditer(text):
        raw = token[0]
        named = _NAMED_CONTACT.fullmatch(raw.strip())
        if named:
            yield raw[:len(raw) - len(raw.lstrip())], None
            yield _unescape_contact(named[1]), _contact_uri(_unescape_contact(named[2]))
            yield raw[len(raw.rstrip()):], None
        else:
            yield from _bare_link_parts(_unescape_contact(raw), contact=True)


def _linkify(text: str, contact_color: str | None = None) -> str:
    style = f' color="{contact_color}"' if contact_color else ""
    return "".join(f'<a href={quoteattr(href)}{style} underline="0">{escape(label)}</a>' if href else escape(label)
                   for label, href in link_parts(text, contact=bool(contact_color)))


def _inline_markup(text: str) -> str:
    """Render emphasis and links without accepting raw markup."""
    parts = []
    for part, style in emphasis_runs(text):
        markup = _linkify(part)
        if style & 1:
            markup = f"<i>{markup}</i>"
        if style & 2:
            markup = f"<b>{markup}</b>"
        parts.append(markup)
    return "".join(parts)


def _bullet(text, style, width, balance):
    def paragraph(s):
        return Paragraph("• " + _inline_markup(s), style)

    def measure(p):
        p.wrap(width, 100000)
        lines = p.blPara.lines
        last = lines[-1]
        # ReportLab represents plain lines as tuples and styled lines as text fragments.
        tail = "".join(f.text for f in last.words) if p.blPara.kind else " ".join(last[1])
        remaining = last.extraSpace if p.blPara.kind else last[0]
        return len(lines), tail.split(), width - style.leftIndent - style.rightIndent - remaining

    normal = paragraph(text)
    if not balance or len(text.split(None, 3)) < 4:
        return normal
    count, tail, used = measure(normal)
    if count < 2 or len(tail) > 2 or used > width * 0.35:
        return normal
    words = text.split()
    plain_words = plain_emphasis(text).split()
    # Prefer the last clause ("cutting average runtime by 60%"); otherwise keep a small phrase together.
    span = range(3, min(8, len(words)))
    n = next((i for i in span if words[-i-1].rstrip("*").endswith((",", ";", ":"))), 6)
    for keep in range(min(n, len(words) - 1), 2, -1):
        trial = paragraph(" ".join([*words[:-keep], "\u00a0".join(words[-keep:])]))
        new_count, new_tail, _ = measure(trial)
        # A long token in a narrow rail can itself split. Never accept half a word as a balanced ending.
        if new_count == count and new_tail[-keep:] == plain_words[-keep:]:
            return trial
    return normal


def _margins(prefs, side, top, bottom):
    if prefs.margin_mm is not None:
        side = top = bottom = prefs.margin_mm * mm - 6  # Frame adds 6pt of padding on every edge.
    return dict(leftMargin=side, rightMargin=side, topMargin=top, bottomMargin=bottom)


def _plain_table(rows, widths) -> Table:
    table = Table(rows, colWidths=widths)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return table


def _title_and_date_row(title: str, date: str, width: float, st: SimpleNamespace) -> Table:
    return _plain_table(
        [[Paragraph(_inline_markup(title), st.sub), Paragraph(_inline_markup(date), st.dates)]],
        [width * 0.68, width * 0.32],
    )


def _format_sub_header(text: str, width: float, st: SimpleNamespace, descriptor: str | None = None) -> list:
    """A role, school or project heading.

    `Title, Company (dates | place)`: bold title, right-aligned dates, italic employer line. With a descriptor the
    employer line reads `Company | descriptor` and the place is dropped (it is in the contact line).
    `Name | stack` with no dates: bold project name, italic stack.
    """
    match = _RE_TITLE_COMPANY_DATES.match(text)
    if match and _RE_HAS_DATE.search(match[3]):
        title, company, details = match.groups()
        parts = details.split(" | ")
        place = " | ".join(parts[1:])
        employer = f"{company} | {descriptor}" if descriptor else (f"{company} | {place}" if place else company)
        return [KeepTogether([_title_and_date_row(title, parts[0], width, st), Paragraph(_inline_markup(employer), st.company)])]

    match = _RE_TITLE_DATES.match(text)
    if match and _RE_HAS_DATE.search(match[2]):
        return [_title_and_date_row(match[1], match[2], width, st)]

    if " | " in text:
        return [_project_heading(text, st)]

    return [Paragraph(_inline_markup(text), st.sub)]


def _project_heading(text: str, st: SimpleNamespace, *, nested: bool = False) -> Paragraph:
    name, sep, note = text.partition(" | ")
    markup = f"<b>{_inline_markup(name)}</b>"
    if sep:
        markup += f'<font size="{st.body.fontSize:g}"> | <i>{_inline_markup(note)}</i></font>'
    return Paragraph(markup, st.work_project if nested else st.project)


def _section_heading(text: str, st: SimpleNamespace) -> list:
    return [
        Paragraph(escape(text.upper()), st.section),
        HRFlowable(width="100%", thickness=0.55, color=_BLUE, spaceBefore=0, spaceAfter=max(2.0, 4 * st.scale)),
    ]


def _build(lines: list, output_path: str, scale: float, prefs: Typography) -> int:
    st = _styles(scale, prefs)
    doc = SimpleDocTemplate(output_path, pagesize=A4, **_margins(prefs, 29, 24, 24))
    # Frames carry 6pt padding on each side; tables must fit inside it or they hang out past the text.
    available_width = doc.width - 12
    elements = []
    skills_rows = []
    header_idx = 0
    in_skills = in_project = False
    nested_bullet = st.bullet.clone("ProjectBullet", leftIndent=st.bullet.leftIndent + 7 * scale)
    after_heading = False

    def flush_skills() -> None:
        if not skills_rows:
            return
        table = Table(skills_rows, colWidths=[120, available_width - 120], hAlign="LEFT")
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ]))
        elements.append(table)
        skills_rows.clear()

    skip = False
    for i, line in enumerate(lines):
        if skip:
            skip = False
            continue
        if header_idx < 3 and not line.startswith("#"):
            flush_skills()
            elements.append(Paragraph(_linkify(line, "#183A8F" if header_idx == 2 else None), st.header[header_idx]))
            header_idx += 1
        elif line.startswith("## "):
            header_idx = 3
            flush_skills()
            in_project = False
            in_skills = "skill" in line.lower()
            elements.extend(_section_heading(line[3:].strip(), st))
            after_heading = True
            continue
        elif line.startswith("### "):
            flush_skills()
            in_project = False
            descriptor = None
            if i + 1 < len(lines):
                found = _RE_DESCRIPTOR.match(lines[i + 1])
                if found:
                    descriptor, skip = found.group(1).strip(), True
            if not after_heading:
                elements.append(Spacer(1, round(3.5 * scale, 2)))
            after_heading = False
            elements.extend(_format_sub_header(line[4:].strip(), available_width, st, descriptor))
        elif line.startswith("#### "):
            flush_skills()
            in_project, after_heading = True, False
            elements.append(_project_heading(line[5:].strip(), st, nested=True))
        elif line[:2] in ("- ", "• "):
            flush_skills()
            after_heading = False
            elements.append(_bullet(line[2:].strip(), nested_bullet if in_project else st.bullet, available_width, prefs.balance))
        elif in_skills and ": " in line:
            label, rest = line.split(": ", 1)
            skills_rows.append([
                Paragraph(_inline_markup(label) + ":", st.skill_label),
                Paragraph(_inline_markup(rest), st.skill_text),
            ])
        else:
            flush_skills()
            elements.append(Paragraph(_inline_markup(line), st.skill_text if in_skills else st.body))

    flush_skills()
    doc.build(elements)
    return doc.page


_Blocks = tuple[list[str], list[tuple[str, str, list[str]]]]


def _ordered_blocks(lines: list[str], priority: tuple[str, ...]) -> _Blocks:
    header: list[str] = []
    current = header
    sections = []
    for line in lines:
        if line.startswith("## "):
            title = line[3:].strip()
            current = []
            sections.append((title, section_kind(title), current))
        else:
            current.append(line)
    rank = {kind: i for i, kind in enumerate(priority)}
    # Stable sort: equal-priority sections (including custom ones) keep their
    # relative order. No dictionary keyed by title: repeated headings survive.
    return header, sorted(sections, key=lambda section: rank.get(section[1], len(rank)))


def _layout_body(layout):
    if layout.rail != "none":
        return 9.75 if layout.body_face == "serif" else 9.5
    return 10.5 if layout.body_face == "serif" else 10


def _layout_styles(layout: Layout, scale: float, prefs: Typography) -> SimpleNamespace:
    faces = {
        "sans": (_FONT, _FONT_BOLD, _FONT_ITALIC),
        "serif": ("Times-Roman", "Times-Bold", "Times-Italic"),
        "mono": ("Courier", "Courier-Bold", "Courier-Oblique"),
    }
    regular, bold, italic = faces[layout.body_face]
    display = faces[layout.display_face][1]
    accent = colors.HexColor(layout.accent)
    body = _layout_body(layout)
    compact = layout.rail != "none"
    align = {"centre": TA_CENTER, "right": TA_RIGHT}.get(layout.masthead, TA_LEFT)
    inset = 14 if layout.masthead == "inset" else 0
    name_size = {"centre": 23, "editorial": 27, "cap": 22, "split": 25, "right": 27, "inset": 24}[layout.masthead]

    def style(name, size, face=regular, **kwargs):
        pt = max(9, round(size * scale, 2))
        custom = prefs.line_height if name in {"Body", "Bullet", "ProfileLead", "Descriptor", "SkillGroup", "SkillContents"} else None
        return ParagraphStyle(name, fontName=face, fontSize=pt,
                              leading=round(pt * (custom or (1.19 if compact else 1.28)), 2), **kwargs)

    band = layout.heading == "band"
    entry = style("Entry", body + 1, bold, spaceBefore=3, spaceAfter=1, keepWithNext=1)
    project = entry.clone("Project", fontName=regular, spaceAfter=2)
    return SimpleNamespace(
        name=style("Name", name_size - 2 if compact else name_size, display,
                   alignment=align, leftIndent=inset, spaceAfter=2),
        title=style("Title", 12, italic if layout.body_face == "serif" else regular,
                    alignment=align, leftIndent=inset, spaceAfter=2),
        contact=style("Contact", 9.5, alignment=TA_RIGHT if layout.masthead == "split" else align,
                      leftIndent=inset, textColor=_MUTED),
        section=style("Section", 11 if compact else 12, display, textColor=accent, keepWithNext=1,
                      alignment=TA_CENTER if layout.heading == "centred" else TA_LEFT,
                      spaceBefore=0 if layout.heading == "overline" else (6 if compact else 9),
                      spaceAfter=5 if band else 3,
                      leftIndent=6 if band else 0, rightIndent=6 if band else 0,
                      backColor=colors.HexColor("#E9EEF0") if band else None, borderPadding=(2, 6, 2, 6)),
        entry=entry, project=project,
        work_project=project.clone("WorkProject", leftIndent=4, spaceAfter=1),
        date=style("Date", 9.5, italic, alignment=TA_RIGHT if layout.dates == "margin" else TA_LEFT,
                   spaceAfter=2, textColor=_MUTED),
        descriptor=style("Descriptor", body, italic, spaceAfter=2, textColor=_MUTED),
        body=style("Body", body, spaceAfter=2 if compact else 3),
        intro=style("ProfileLead", body + 1.5, leftIndent=12, rightIndent=12, spaceAfter=5),
        bullet=style("Bullet", body, leftIndent=12 if compact else 15, firstLineIndent=-9,
                     spaceAfter=1.5 if compact else 2),
        label=style("SkillGroup", body, bold, keepWithNext=1),
        skill=style("SkillContents", body, leftIndent=12 if layout.skills == "stacked" else 0, spaceAfter=3),
        accent=accent, balance=prefs.balance,
    )


def _columns(left: Paragraph, right: Paragraph, width: float, left_share: float, *, keep_next=False) -> list:
    """Use a two-cell row only when both sides are short. Long text must be free to split across pages."""
    if width < 180:  # Side columns need not squeeze a second pair of columns inside themselves.
        return [left, right]
    gutter = 9
    widths = [(width - gutter) * left_share, gutter, (width - gutter) * (1 - left_share)]
    if any(p.wrap(w, 1000)[1] > 4 * p.style.leading for p, w in ((left, widths[0]), (right, widths[2]))):
        return [left, right]
    row = _plain_table([[left, "", right]], widths)
    row.spaceBefore = max(left.getSpaceBefore(), right.getSpaceBefore())
    row.spaceAfter = max(left.getSpaceAfter(), right.getSpaceAfter())
    row.keepWithNext = keep_next
    return [row]


def _rule(st, width="100%", thickness=0.65, *, align="LEFT", before=0, after=3):
    line = HRFlowable(width=width, thickness=thickness, color=st.accent, hAlign=align,
                      spaceBefore=before, spaceAfter=after)
    line.keepWithNext = True
    return line


def _masthead(header: list[str], layout: Layout, st, width: float) -> list:
    if not header:
        return []
    lines = [Paragraph(_linkify(line, layout.accent) if style is st.contact else _inline_markup(line), style)
             for line, style in zip(header, (st.name, st.title, st.contact))]
    if layout.masthead == "split" and len(lines) == 3:
        lines[1:] = _columns(lines[1], lines[2], width, 0.46)
    if layout.masthead == "cap":
        lines.insert(0, _rule(st, thickness=2.5, after=5))
    elif layout.masthead == "inset":
        lines.insert(0, _rule(st, 40, 2, after=5))
    elif layout.masthead in ("right", "split"):
        lines.append(_rule(st, "32%" if layout.masthead == "right" else "100%", 1.2, align="RIGHT", before=4))
    lines.extend(Paragraph(_inline_markup(line), st.body) for line in header[3:])
    return lines


def _layout_heading(title: str, layout: Layout, st) -> list:
    text = Paragraph(_inline_markup(title), st.section)
    if layout.heading == "overline":
        return [_rule(st, thickness=1, before=9), text]
    if layout.heading == "underline":
        return [text, _rule(st)]
    if layout.heading in ("short", "centred"):
        return [text, _rule(st, 38, 1.2, align="CENTER" if layout.heading == "centred" else "LEFT")]
    return [text]


def _layout_entry(text: str, layout: Layout, st, width: float) -> list:
    # A parenthesised date may also contain a location. Keep the whole suffix,
    # even when an employer descriptor follows on the next line.
    match = re.fullmatch(r"(.+?)\s+(\([^()]+\))", text)
    if match and _RE_HAS_DATE.search(match[2]):
        label, date = (_inline_markup(part) for part in match.groups())
        if layout.dates == "inline":
            return [Paragraph(f'{label} <font name="{st.date.fontName}" size="{st.date.fontSize}">{date}</font>',
                              st.entry)]
        left, right = Paragraph(label, st.entry), Paragraph(date, st.date)
        if layout.dates == "margin":
            return _columns(left, right, width, 0.62, keep_next=True)
        return [left, right]
    if " | " in text:
        return [_project_heading(text, st)]
    return [Paragraph(_inline_markup(text), st.entry)]


def _layout_skill(line: str, layout: Layout, st, width: float) -> list:
    label, rest = line.split(": ", 1)
    label = _inline_markup(label) + ":"
    rest = _inline_markup(rest)
    if layout.skills == "inline":
        return [Paragraph(f"<b>{label}</b> {rest}", st.body)]
    left, right = Paragraph(label, st.label), Paragraph(rest, st.skill)
    if layout.skills == "columns":
        return _columns(left, right, width, 0.27)
    return [left, right]


def _section_story(sections, layout: Layout, st, width: float) -> list:
    elements = []
    nested_bullet = st.bullet.clone("ProjectBullet", leftIndent=st.bullet.leftIndent + 7)
    for title, kind, entries in sections:
        in_project = False
        elements.extend(_layout_heading(title, layout, st))
        for line in entries:
            if line.startswith("### "):
                in_project = False
                elements.extend(_layout_entry(line[4:].strip(), layout, st, width))
            elif line.startswith("#### "):
                in_project = True
                elements.append(_project_heading(line[5:].strip(), st, nested=True))
            elif line.startswith(("- ", "• ")):
                elements.append(_bullet(line[2:], nested_bullet if in_project else st.bullet, width, st.balance))
            elif descriptor := _RE_DESCRIPTOR.fullmatch(line):
                elements.append(Paragraph(_inline_markup(descriptor[1]), st.descriptor))
            elif kind == "skills" and ": " in line:
                elements.extend(_layout_skill(line, layout, st, width))
            else:
                style = st.intro if kind == "summary" and layout.feature_summary else st.body
                elements.append(Paragraph(_inline_markup(line), style))
    return elements


class _ColumnSpread(MultiCol):
    """Split each story independently but emit main, then rail, on every page."""

    def __init__(self, stories, widths, layout):
        super().__init__(stories, widths, spaceBefore=0, spaceAfter=0)
        self.layout = layout

    def wrap(self, width, height):
        _, self.height = super().wrap(width, height)
        self.width = width
        return width, self.height

    def split(self, width, height):
        parts = super().split(width, height)
        if not parts or not any(parts[0].contents):
            return []  # Not even one line fits below the masthead; try a fresh page.
        first, rest = (part.contents for part in parts)
        for original, head, tail in zip(self.contents, first, rest):
            if not tail:
                continue
            cut = len(head)
            while cut and head[cut - 1].getKeepWithNext() and head[cut - 1] in original:
                cut -= 1
            if 0 < cut < len(head):  # Keep headings with text; never defer an entire column indefinitely.
                tail[:0] = head[cut:]
                del head[cut:]
        first_page = _ColumnSpread(first, self.widths, self.layout)
        return [first_page, PageBreak(), _ColumnSpread(rest, self.widths, self.layout)] if any(rest) else [first_page]

    def drawOn(self, canv, x, y, _sW=0):
        main_w, gutter, rail_w = self.nWidths(self.width)
        main, _, rail = self.contents
        left_rail = self.layout.rail == "left"
        main_x, rail_x = (x + rail_w + gutter, x) if left_rail else (x, x + main_w + gutter)
        if main and rail:
            divider = x + (rail_w if left_rail else main_w) + gutter / 2
            canv.saveState()
            canv.setStrokeColor(colors.HexColor(self.layout.accent))
            canv.setLineWidth(0.45)
            canv.line(divider, y, divider, y + self.height)
            canv.restoreState()
        for story, start, width in ((main, main_x, main_w), (rail, rail_x, rail_w)):
            if story:
                column = MultiCol([story], [width])
                _, height = column.wrapOn(canv, width, self.height)
                column.drawOn(canv, start, y + self.height - height)


def _build_layout(blocks: _Blocks, output_path: str, scale: float, layout: Layout, prefs: Typography) -> int:
    st = _layout_styles(layout, scale, prefs)
    two_columns = layout.rail != "none"
    margin = 24 if two_columns else 38
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            **_margins(prefs, margin, 22 if two_columns else 30, 24 if two_columns else 32))
    width = doc.width - 12  # SimpleDocTemplate frame padding.
    header, sections = blocks
    elements = _masthead(header, layout, st, width)
    if two_columns and sections:
        gutter = 18
        rail_w = (width - gutter) * layout.rail_share
        main_w = width - gutter - rail_w
        rail_kinds = set(layout.rail_sections)
        main = [s for s in sections if s[1] not in rail_kinds]
        rail = [s for s in sections if s[1] in rail_kinds]
        if header:
            elements.append(Spacer(1, 5))
        # MultiCol compares cell widths without a rounding tolerance when it splits a page.
        stories = [_section_story(main, layout, st, main_w - 0.01), [],
                   _section_story(rail, layout, st, rail_w - 0.01)]
        elements.append(_ColumnSpread(stories, [main_w, gutter, rail_w], layout))
    else:
        elements.extend(_section_story(sections, layout, st, width))
    doc.build(elements or [Spacer(1, 1)])
    return doc.page


def generate_resume_pdf(content: str, output_path: str, max_pages: int | None = None,
                        template_id: str = DEFAULT_TEMPLATE, typography: Typography = Typography()) -> str:
    """Resolve a registered template before creating its PDF."""
    return render_format_pdf(content, output_path, get_format(template_id), max_pages, typography)


def render_format_pdf(content: str, output_path: str, template: ResumeFormat, max_pages: int | None = None,
                      typography: Typography = Typography()) -> str:
    """Render a resolved format, including an unregistered proposed recipe, without storing it.

    With `max_pages` the type steps down to a readable floor. The smallest attempt is
    kept, with all pages, if the content still does not fit.
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    lines = [raw.strip() for raw in included_markdown(content).strip().splitlines() if raw.strip()]
    if template.layout is not None:
        blocks = _ordered_blocks(lines, template.priority)
    scales = (1.0,) if max_pages is None else _FIT_SCALES
    if typography.body_pt is not None:
        scales = (typography.body_pt / (_layout_body(template.layout) if template.layout else 9.5),)
    for scale in scales:
        if template.layout is None:
            pages = _build(lines, output_path, scale, typography)
        else:
            pages = _build_layout(blocks, output_path, scale, template.layout, typography)
        if max_pages is None or pages <= max_pages:
            break
    return output_path
