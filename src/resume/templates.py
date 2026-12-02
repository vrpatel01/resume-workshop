"""The original layouts. Source keys identify format guidance, not branded designs."""

import re
from dataclasses import dataclass


DEFAULT_TEMPLATE = "original"


@dataclass(frozen=True)
class Layout:
    masthead: str
    heading: str
    dates: str
    body_face: str
    display_face: str
    skills: str = "inline"
    accent: str = "#25394D"
    feature_summary: bool = False
    rail: str = "none"
    rail_sections: tuple[str, ...] = ("skills", "education")
    rail_share: float = 0.32


@dataclass(frozen=True)
class ResumeFormat:
    id: str
    name: str
    description: str
    best_for: str
    lead: str
    source: str
    priority: tuple[str, ...] = ()
    layout: Layout | None = None

    def metadata(self) -> dict[str, str | int]:
        fields = {key: getattr(self, key) for key in ("id", "name", "description", "best_for", "lead", "source")}
        return {**fields, "columns": 2 if self.layout and self.layout.rail != "none" else 1}


_FORMATS = {item.id: item for item in (
    ResumeFormat(
        DEFAULT_TEMPLATE, "Original", "Keeps the draft order, centred name and ruled section headings.",
        "Anyone keeping the original format.", "Your first section", "local",
    ),
    ResumeFormat(
        "chronological", "Classic Chronological", "Puts work history first, with dates aligned in the margin.",
        "People showing progression through related roles.", "Work experience", "careeronestop",
        ("experience", "education", "skills", "projects"),
        Layout("centre", "underline", "margin", "serif", "serif", accent="#282828"),
    ),
    ResumeFormat(
        "profile", "Professional Profile", "Opens with the existing summary in a larger, inset paragraph.",
        "Experienced professionals introducing a specialism.", "Profile or summary", "yale",
        ("summary", "experience", "skills", "projects", "education"),
        Layout("editorial", "short", "below", "sans", "serif", feature_summary=True),
    ),
    ResumeFormat(
        "technical", "Technical Skills", "Lines up skill groups and follows them with projects that use those skills.",
        "Engineers and other technical specialists.", "Skills, then projects", "yale",
        ("skills", "projects", "experience", "research", "education"),
        Layout("cap", "band", "margin", "sans", "mono", "columns", "#183E4B"),
    ),
    ResumeFormat(
        "portfolio", "Project Portfolio", "Leads with projects and distinguishes project names from their tools.",
        "Builders whose projects are their strongest evidence.", "Projects or portfolio", "mit",
        ("projects", "skills", "experience", "education"),
        Layout("split", "short", "below", "sans", "sans", accent="#3A3260"),
    ),
    ResumeFormat(
        "graduate", "Graduate", "Pairs education with projects under centred section headings.",
        "Students and recent graduates.", "Education, then projects", "mit",
        ("education", "projects", "research", "experience", "skills"),
        Layout("centre", "centred", "inline", "serif", "sans", accent="#273E55"),
    ),
    ResumeFormat(
        "research", "Research to Industry", "Groups research and publications ahead of applied projects and methods.",
        "Researchers moving into industry.", "Research and publications", "mit",
        ("research", "publications", "projects", "skills", "experience", "education"),
        Layout("editorial", "overline", "below", "serif", "serif", "stacked", "#303A34"),
    ),
    ResumeFormat(
        "leadership", "Leadership Brief", "Brings leadership and outcomes forward, with a right-aligned nameplate.",
        "Team leads and managers showing the scope of their work.", "Leadership and achievements", "harvard",
        ("leadership", "impact", "summary", "experience", "projects"),
        Layout("right", "overline", "margin", "serif", "sans", accent="#262F3C"),
    ),
    ResumeFormat(
        "consulting", "Consulting Engagements", "Presents client assignments and case studies before employment history.",
        "Consultants, contractors and fractional specialists.", "Client engagements or projects", "harvard",
        ("engagements", "projects", "impact", "experience", "skills"),
        Layout("split", "underline", "margin", "sans", "serif", "columns", "#25434D"),
    ),
    ResumeFormat(
        "hybrid", "Career Change Hybrid", "Pairs transferable skill groups with the work history behind them.",
        "People moving into a new field or returning to work.", "Skills, then work experience", "careeronestop",
        ("skills", "experience", "projects", "summary", "education"),
        Layout("cap", "plain", "inline", "sans", "sans", "stacked"),
    ),
    ResumeFormat(
        "service", "Community & Service", "Gives volunteer and community roles the same prominence as paid work.",
        "People pursuing public-interest or community-facing roles.", "Community service or volunteering", "yale",
        ("service", "leadership", "experience", "education", "projects"),
        Layout("inset", "plain", "below", "serif", "serif", accent="#344B40"),
    ),
    ResumeFormat(
        "margin-notes", "Margin Notes", "Sets work history in a wide column, with skills and education in the right margin.",
        "People who want the reader to follow a career timeline.", "Work experience", "local",
        ("experience", "projects", "summary", "skills", "education"),
        Layout("split", "underline", "margin", "sans", "serif", rail="right", rail_share=0.30),
    ),
    ResumeFormat(
        "studio-rail", "Studio Rail", "Sets projects beside a narrow left column for tools, education and highlights.",
        "Designers and builders presenting a selection of work.", "Projects or portfolio", "local",
        ("projects", "experience", "summary", "skills", "education", "impact"),
        Layout("cap", "band", "inline", "sans", "mono", "stacked", "#3B3650",
               rail="left", rail_sections=("skills", "education", "impact"), rail_share=0.28),
    ),
    ResumeFormat(
        "research-spread", "Research Spread", "Pairs applied work with a wider right column for research and publications.",
        "Researchers showing how their work connects to industry.", "Experience and projects", "local",
        ("experience", "projects", "summary", "research", "publications", "education"),
        Layout("centre", "overline", "below", "serif", "serif", accent="#30483F",
               rail="right", rail_sections=("research", "publications", "education"), rail_share=0.40),
    ),
)}


def get_format(template_id: str) -> ResumeFormat:
    if isinstance(template_id, str):
        if template_id in _FORMATS:
            return _FORMATS[template_id]
        if re.fullmatch(r"custom-[0-9a-f]{12}", template_id):
            from .custom_templates import load_custom_format
            return load_custom_format(template_id)
    raise ValueError(f"Unknown resume template: {template_id!r}")


def get_template(template_id: str) -> dict[str, str | int]:
    """Look up a catalogue entry without exposing mutable registry state."""
    return get_format(template_id).metadata()


def template_catalog() -> list[dict[str, str | int]]:
    from .custom_templates import list_custom_formats
    return [item.metadata() for item in (*_FORMATS.values(), *list_custom_formats())]


# Match whole headings, not substrings: e.g. "Volunteer Experience" is service,
# while an author's unrelated custom heading containing "experience" stays custom.
_ALIASES = {
    "experience": ("Experience", "Work Experience", "Professional Experience", "Relevant Experience",
                   "Industry Experience", "Employment", "Employment History", "Work History", "Career History",
                   "Relevant Work Experience", "Internships", "Internship Experience"),
    "education": ("Education", "Academic Background", "Academic Qualifications", "Education and Training",
                  "Education and Certifications"),
    "skills": ("Skills", "Technical Skills", "Transferable Skills", "Technical Expertise", "Core Skills",
               "Skills and Tools", "Tools and Technologies", "Skills and Technologies", "Competencies",
               "Core Competencies", "Core Capabilities", "Research Methods", "Key Skills", "Areas of Expertise",
               "Technical Competencies", "Technical Proficiencies"),
    "summary": ("Summary", "Profile", "Professional Summary", "Professional Profile", "Career Profile",
                "Career Summary", "Executive Summary", "Summary of Qualifications", "Objective", "Career Objective"),
    "projects": ("Projects", "Selected Projects", "Academic Projects", "Technical Projects", "Engineering Projects",
                 "Personal Projects", "Independent Projects", "Relevant Projects", "Applied Projects", "Selected Work",
                 "Project Highlights", "Project Experience", "Project Portfolio", "Portfolio"),
    "research": ("Research", "Research Experience", "Selected Research", "Applied Research", "Research Projects",
                 "Academic Research", "Research and Development", "Research and Publications"),
    "publications": ("Publications", "Selected Publications", "Publications and Presentations", "Presentations"),
    "leadership": ("Leadership", "Leadership Experience", "Leadership Roles", "Leadership and Activities",
                   "Leadership and Impact"),
    "impact": ("Achievements", "Selected Achievements", "Key Achievements", "Accomplishments", "Selected Impact",
               "Impact", "Career Highlights", "Leadership Highlights"),
    "engagements": ("Consulting", "Consulting Engagements", "Consulting Experience", "Engagements",
                    "Selected Engagements", "Selected Client Engagements", "Client Engagements", "Consulting Projects",
                    "Client Projects", "Client Experience", "Case Studies"),
    "service": ("Service", "Community and Service", "Community Service", "Community Engagement",
                "Community Involvement", "Community Experience", "Community Leadership", "Civic Engagement",
                "Public Service", "Volunteer Experience", "Volunteer Work", "Volunteering", "Volunteer Service",
                "Leadership and Service", "Volunteer and Community Service"),
}


def _normalise(title: str) -> str:
    return re.sub(r"[\W_]+", " ", title.casefold().replace("&", " and ")).strip()


_KINDS = {_normalise(alias): kind for kind, aliases in _ALIASES.items() for alias in aliases}


def section_kind(title: str) -> str:
    return _KINDS.get(_normalise(title), "")
