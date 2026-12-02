"""Section-wise resume updater - parse, modify sections, render to PDF."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from .pdf_generator import generate_resume_pdf
from .selection import included_markdown
from .templates import DEFAULT_TEMPLATE
from .typography import Typography

_BULLET_PREFIXES = ("- ", "• ")


@dataclass
class ResumeDocument:
    """Structured resume supporting targeted section updates."""

    name: str = ""
    title: str = ""
    contact: str = ""
    sections: dict[str, list[str]] = field(default_factory=dict)
    _preamble: list[str] = field(default_factory=list, init=False, repr=False)
    _block_starts: list[tuple[str, int]] = field(default_factory=list, init=False, repr=False)

    @classmethod
    def parse(cls, content: str) -> ResumeDocument:
        doc = cls()
        header_fields = ["name", "title", "contact"]
        h = 0
        current = None
        starts = []

        for raw in included_markdown(content).strip().splitlines():
            line = raw.strip()
            if not line:
                continue
            if current is None and h < 3 and not line.startswith("#"):
                setattr(doc, header_fields[h], line)
                h += 1
            elif line.startswith("## "):
                current = line[3:].strip()
                starts.append((current, len(doc.sections.setdefault(current, []))))
            elif current is not None:
                doc.sections[current].append(line)
            else:
                doc._preamble.append(line)

        if len(starts) > len(doc.sections):
            doc._block_starts = starts
        return doc

    # ── Mutations ────────────────────────────────────────────

    def set_title(self, title: str) -> None:
        self.title = title

    def update_section(self, name: str, lines: list[str]) -> None:
        self.sections[self._resolve(name) or name] = lines

    def update_profile(self, text: str) -> None:
        self.update_section("Profile", [text])

    def update_bullets(self, section: str, bullets: list[str]) -> None:
        key = self._resolve(section)
        if not key:
            return
        if any(l.startswith("#### ") for l in self.sections[key]):
            raise ValueError("This section has project groups. Use update_section to specify which bullets belong to each project.")
        kept = [l for l in self.sections[key] if not l.startswith(_BULLET_PREFIXES)]
        self.sections[key] = kept + [f"- {b}" for b in bullets]

    def add_bullet(self, section: str, text: str, sub_header: str | None = None) -> None:
        key = self._resolve(section)
        if not key:
            return
        lines = self.sections[key]
        if sub_header:
            target = sub_header.strip().lower()
            for i, line in enumerate(lines):
                if line.startswith(("### ", "#### ")) and line.partition(" ")[2].strip().lower() == target:
                    j = i + 1
                    while j < len(lines) and not lines[j].startswith(("### ", "#### ")):
                        j += 1
                    lines.insert(j, f"- {text}")
                    return
        lines.append(f"- {text}")

    def remove_section(self, name: str) -> None:
        key = self._resolve(name)
        if key:
            del self.sections[key]

    def reorder_skills(self, skills: list[str]) -> None:
        self.update_section("Skills", [", ".join(skills)])

    # ── Output ───────────────────────────────────────────────

    def to_text(self) -> str:
        parts = [self.name, self.title, self.contact, *self._preamble, ""]
        for section, lines in self._blocks():
            parts.append(f"## {section}")
            parts.extend(lines)
            parts.append("")
        return "\n".join(parts)

    def to_pdf(self, output_path: str, max_pages: int | None = None, template_id: str = DEFAULT_TEMPLATE,
               typography: Typography = Typography()) -> str:
        return generate_resume_pdf(self.to_text(), output_path, max_pages=max_pages, template_id=template_id,
                                   typography=typography)

    # ── Internal ─────────────────────────────────────────────

    def _blocks(self) -> Iterator[tuple[str, list[str]]]:
        if not self._block_starts:
            yield from self.sections.items()
            return
        # Checks see all entries under each name. For output, keep the author's
        # repeated headings and their positions without keeping stale copies of text.
        ends, blocks = {}, []
        for name, start in reversed(self._block_starts):
            if name in self.sections:
                blocks.append((name, self.sections[name][start:ends.get(name)]))
                ends[name] = start
        yield from reversed(blocks)
        yield from ((name, lines) for name, lines in self.sections.items() if name not in ends)

    def _resolve(self, name: str) -> str | None:
        target = name.strip().lower()
        return next((k for k in self.sections if k.strip().lower() == target), None)
