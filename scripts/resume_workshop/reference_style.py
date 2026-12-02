"""Read layout signals only. Uploaded TeX is text, never an executable document."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from src.resume.custom_templates import usable_accent


def _face(font):
    font = font.lower()
    if any(f in font for f in ("courier", "mono", "consol", "cmtt")):
        return "mono"
    if any(f in font for f in ("times", "serif", "garamond", "palat", "georgia", "baskerv", "cmr", "lmroman")) and "sans" not in font:
        return "serif"
    return "sans"


def _gutter(chars, width, height):
    # Look for a recurring empty strip with actual text on both sides. A
    # single aligned date or a gap between words is not a second column.
    rows = defaultdict(list)
    for c in chars:
        if height * .10 < c["top"] < height * .95 and c["text"].strip():
            rows[int(c["top"] // 20)].append((c["x0"], c["x1"]))
    if len(rows) < 4:
        return {}
    left = min(x for row in rows.values() for x, _ in row)
    right = max(y for row in rows.values() for _, y in row)
    span = right - left
    if span < width * .55:
        return {}
    best = None
    for percent in range(26, 75):
        x = left + span * percent / 100
        starts, wide, crossed = [], 0, 0
        for row in rows.values():
            if any(a < x + 4 and b > x - 4 for a, b in row):
                crossed += 1
                continue
            a = [(l, r) for l, r in row if r < x]
            b = [(l, r) for l, r in row if l > x]
            if len(a) < 5 or len(b) < 5:
                continue
            start = min(l for l, _ in b)
            starts.append(start)
            if max(r for _, r in b) - start >= .14 * span:
                wide += 1
        if len(starts) < 4 or wide < 2 or crossed > max(1, len(rows) // 10):
            continue
        typical = median(starts)
        aligned = sum(abs(v - typical) < 10 for v in starts)
        if aligned < 3 or typical - x > .12 * span:
            continue
        score = (aligned - 2 * crossed, wide, -abs(typical - x - 10))
        if best is None or score > best[0]:
            best = score, percent
    if not best:
        return {}
    percent = best[1]
    return {"columns": "left" if percent < 50 else "right",
            "sidebar_percent": min(42, max(26, min(percent, 100 - percent)))}


def pdf_style(path):
    import pdfplumber

    with pdfplumber.open(path, pages=[1]) as pdf:
        if pdf.doc.encryption:
            raise ValueError("Password-protected PDF")
        page = pdf.pages[0]
        chars = page.chars
        if len(chars) > 16000:
            raise ValueError("First page too complex")
        chars = [c for c in chars if c["text"].strip() and c["size"] > 0]
        if len(chars) < 18:
            return {}, ["No usable text layer on page one. Choose the settings manually or ask an agent to inspect the reference."]
        values = _gutter(chars, page.width, page.height)
        typical = median(c["size"] for c in chars)
        faces = Counter(_face(c["fontname"]) for c in chars)
        values["body_font"] = "serif" if faces.most_common(1)[0][0] == "serif" else "sans"
        top = [c for c in chars if c["top"] < page.height * .25 and c["size"] >= 1.25 * typical]
        if top:
            peak = max(c["size"] for c in top)
            name = [c for c in top if c["size"] >= peak * .96]
            middle = (min(c["x0"] for c in name) + max(c["x1"] for c in name)) / (2 * page.width)
            values["masthead"] = "centre" if .42 < middle < .58 else "right" if middle >= .58 else "editorial"
            values["heading_font"] = Counter(_face(c["fontname"]) for c in name).most_common(1)[0][0]
        tones = Counter()
        for c in chars:
            rgb = c.get("non_stroking_color")
            if isinstance(rgb, (list, tuple)) and len(rgb) == 3 and all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in rgb):
                colour = "#" + "".join(f"{round(n * 255):02X}" for n in rgb)
                if max(rgb) - min(rgb) > .07 and usable_accent(colour):
                    tones[colour] += 1
        if tones:
            values["accent"] = tones.most_common(1)[0][0]
        if any(line["width"] > page.width * .4 and line["height"] < 2 for line in page.lines):
            values["headings"] = "underline"
        return values, ["Estimated from first-page text positions and typography; no words, images or links were imported.",
                        "A repeating column gap was found." if "columns" in values else "No reliable column gap was found; the proposal starts with one column."]


def tex_style(data):
    try:
        source = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Use a UTF-8 LaTeX source file.") from exc
    if "\x00" in source:
        raise ValueError("This is not a text .tex file.")
    source = re.sub(r"(?<!\\)%[^\n]*", "", source)
    if not re.search(r"\\(?:documentclass|begin|usepackage|section|newcommand)\b", source):
        raise ValueError("No recognizable LaTeX document or template commands were found.")
    values = {"body_font": "serif", "heading_font": "serif", "masthead": "editorial", "headings": "plain"}
    ratio = re.search(r"\\columnratio\s*\{\s*(0?\.\d+)", source)
    minis = re.findall(r"\\begin\s*\{minipage\}\s*(?:\[[^\]\n]*\]\s*)?\{\s*(0?\.\d+)\s*\\(?:textwidth|linewidth)\s*\}", source)
    if ratio or len(minis) >= 2 or re.search(r"\\begin\s*\{(?:paracol|multicols\*?)\}\s*\{\s*2\s*\}|\\twocolumn\b|\\documentclass\s*\[[^\]]*\btwocolumn\b", source):
        share = float(ratio[1] if ratio else minis[0]) if ratio or len(minis) >= 2 else .65
        values.update(columns="left" if share < .5 else "right",
                      sidebar_percent=min(42, max(26, round(100 * min(share, 1 - share)))))
    if re.search(r"\\(?:sffamily|setsansfont)\b|\{\\familydefault\}\s*\{\\sfdefault\}", source):
        values.update(body_font="sans", heading_font="sans")
    if r"\begin{center}" in source or r"\centering" in source:
        values["masthead"] = "centre"
    if re.search(r"\\(?:titlerule|hrule|rule)\b", source):
        values["headings"] = "underline"
    for _, code in sorted(re.findall(r"\\definecolor\s*\{([\w-]+)\}\s*\{HTML\}\s*\{([A-Fa-f0-9]{6})\}", source),
                          key=lambda pair: pair[0].lower() not in ("accent", "heading", "primary")):
        if usable_accent("#" + code):
            values["accent"] = "#" + code.upper()
            break
    return values, ["Read literal layout declarations only. Packages, macros, includes, fonts and shell commands were not run.",
                    "Complex classes or equal-width columns may need manual adjustments; the workshop supports a 26-42% sidebar."]


if __name__ == "__main__":
    try:
        print(json.dumps(pdf_style(Path(sys.argv[1]))))
    except Exception:
        sys.exit(1)  # do not leak paths or strings from the uploaded file into an HTTP response
