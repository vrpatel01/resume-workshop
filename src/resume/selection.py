"""Printable projection of a workshop draft. Hidden bullets remain in the saved Markdown."""
import re


def included_markdown(md: str) -> str:
    marker = "<!-- workshop:off "
    if marker not in md and not re.search(r"^#### ", md, re.MULTILINE):
        return md
    result = []
    for section in re.split(r"(?=^## )", md, flags=re.MULTILINE):
        if marker not in section and not re.search(r"^#### ", section, re.MULTILINE):
            result.append(section)
            continue
        heading, sep, body = section.partition("\n") if section.startswith("## ") else ("", "", section)
        parts = []
        for group in re.split(r"(?=^### )", body, flags=re.MULTILINE):
            kept = []
            for block in re.split(r"(?=^#### )", group, flags=re.MULTILINE):
                visible = [l for l in block.splitlines(keepends=True) if not l.lstrip().startswith(marker)]
                if block.startswith("#### ") and not any(l.strip() for l in visible[1:]):
                    continue
                kept.extend(visible)
            if group.startswith("### ") and (marker in group or "\n#### " in group):
                # When the last bullet is off, don't print the job/project heading or its italic descriptor alone.
                if not any(s.strip() and not re.fullmatch(r"\*(?!\*).+(?<!\*)\*", s.strip()) for s in kept[1:]):
                    continue
            parts.extend(kept)
        body = "".join(parts)
        if body.strip():
            result.append(heading + sep + body)
    return "".join(result)
