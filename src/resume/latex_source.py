"""Editable LaTeX source from the owner's Markdown; no TeX engine is invoked."""
import io
import re
import zipfile
from urllib.parse import quote

from .emphasis import emphasis_runs
from .pdf_generator import _ordered_blocks, link_parts
from .selection import included_markdown
from .templates import get_format
from .typography import Typography

_ESCAPE = str.maketrans({
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#", "$": r"\$", "%": r"\%",
    "&": r"\&", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "<": r"\textless{}", ">": r"\textgreater{}", "\u2013": "--", "\u2014": "---",
})


def _inline(line):
    out = []
    for part, style in emphasis_runs(line):
        value = part.translate(_ESCAPE)
        if style & 1:
            value = r"\textit{" + value + "}"
        if style & 2:
            value = r"\textbf{" + value + "}"
        out.append(value)
    return "".join(out)


def _section(title, lines):
    out = [r"\section*{" + _inline(title) + "}"]
    bullets = False
    for line in lines:
        if line.startswith(("- ", "\u2022 ")):
            if not bullets:
                out.append(r"\begin{itemize}")
            bullets = True
            out.append(r"\item " + _inline(line[2:]))
            continue
        if bullets:
            out.append(r"\end{itemize}")
            bullets = False
        if line.startswith("### "):
            out.append(r"\subsection*{" + _inline(line[4:]) + "}")
        elif line.startswith("#### "):
            out.append(r"\subsubsection*{" + _inline(line[5:]) + "}")
        elif re.fullmatch(r"\*(?!\*).+(?<!\*)\*", line):
            out.append(r"\textit{" + _inline(line[1:-1]) + r"}\par")
        else:
            out.append(_inline(line) + r"\par")
    if bullets:
        out.append(r"\end{itemize}")
    return "\n".join(out) + "\n"


def _contact(line):
    out = []
    for label, href in link_parts(line, contact=True):
        visible = label.translate(_ESCAPE)
        if href:
            target = quote(href, safe=":/?=&%#@+").replace("%", r"\%").replace("#", r"\#").replace("&", r"\&")
            out.append(r"\href{" + target + "}{" + visible + "}")
        else:
            out.append(visible)
    return "".join(out)


def source_kit(md, template_id, typography=None):
    if not isinstance(md, str) or not md.strip():
        raise ValueError("Choose a non-empty draft first.")
    fmt = get_format(template_id)
    prefs = Typography.parse(typography)
    lines = [line.strip() for line in included_markdown(md).splitlines() if line.strip()]
    header, sections = _ordered_blocks(lines, fmt.priority)
    header_tex = "".join((r"{\LARGE\bfseries " + _inline(line) + "}" if i == 0 else
                          _contact(line) if i == 2 else _inline(line)) + "\\par\n"
                         for i, line in enumerate(header))
    layout = fmt.layout
    split = layout and layout.rail != "none"
    parts = [(kind, _section(title, entries)) for title, kind, entries in sections]
    rail = "".join(text for kind, text in parts if split and kind in layout.rail_sections)
    main = "".join(text for kind, text in parts if not split or kind not in layout.rail_sections)
    kit = {"resume-content.tex": header_tex + "".join(text for _, text in parts),
           "resume-header.tex": header_tex, "resume-main.tex": main, "resume-sidebar.tex": rail}
    preamble = ("\\documentclass[10pt,a4paper]{article}\n" + rf"\usepackage[margin={prefs.margin_mm or 16:g}mm]{{geometry}}" + "\n"
                "\\usepackage[T1]{fontenc}\n\\pagestyle{empty}\n\\setlength{\\parindent}{0pt}\n")
    if rail and main:
        left, right = ("resume-sidebar", "resume-main") if layout.rail == "left" else ("resume-main", "resume-sidebar")
        ratio = layout.rail_share if layout.rail == "left" else 1 - layout.rail_share
        preamble += "\\usepackage{paracol}\n"
        body = (f"\\input{{resume-header.tex}}\n\\columnratio{{{ratio:.2f}}}\n\\begin{{paracol}}{{2}}\n"
                f"\\input{{{left}.tex}}\n\\switchcolumn\n\\input{{{right}.tex}}\n\\end{{paracol}}")
    else:
        body = "\\input{resume-content.tex}"
    accent = layout.accent.lstrip("#") if layout else "183A8F"
    preamble += "\\usepackage{xcolor}\n\\definecolor{contactlink}{HTML}{" + accent + "}\n\\usepackage[colorlinks=true,urlcolor=contactlink]{hyperref}\n"
    size = prefs.body_pt or 10
    type_command = (rf"\fontsize{{{size:g}pt}}{{{size * (prefs.line_height or 1.2):g}pt}}\selectfont" + "\n"
                    if prefs.body_pt or prefs.line_height else "")
    kit["resume.tex"] = preamble + "\\begin{document}\n" + type_command + body + "\n\\end{document}\n"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in kit.items():
            archive.writestr(name, text.encode("utf-8"))
    return out.getvalue()
