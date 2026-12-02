"""The data-only format shared by the workshop, local agents and the PDF build."""
import json
import re
from pathlib import Path

from src.config_loader import get_project_root
from .templates import Layout, ResumeFormat

CUSTOM_ID = re.compile(r"custom-[0-9a-f]{12}\Z")
KINDS = ("summary", "experience", "skills", "projects", "education", "research", "publications",
         "leadership", "impact", "engagements", "service")
CHOICES = {
    "columns": ("single", "left", "right"),
    "body_font": ("sans", "serif"),
    "heading_font": ("sans", "serif", "mono"),
    "masthead": ("centre", "editorial", "cap", "split", "right", "inset"),
    "headings": ("underline", "short", "plain", "centred", "band", "overline"),
    "dates": ("inline", "below", "margin"),
    "skills": ("inline", "stacked", "columns"),
}


def starter_recipe():
    return {"version": 1, "name": "My layout", "columns": "single", "sidebar_percent": 32,
            "sidebar_sections": ["skills", "education"], "first_sections": ["experience", "projects"],
            "body_font": "sans", "heading_font": "serif", "masthead": "editorial", "headings": "underline",
            "dates": "inline", "skills": "inline", "accent": "#264C47"}


def usable_accent(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        return False
    rgb = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [n / 12.92 if n <= .04045 else ((n + .055) / 1.055) ** 2.4 for n in rgb]
    return 1.05 / (.05 + sum(w * n for w, n in zip((.2126, .7152, .0722), linear))) >= 4.5


def validate_recipe(value):
    base = starter_recipe()
    if not isinstance(value, dict) or set(value) != set(base):
        raise ValueError("Use exactly the fields in the starter recipe; scripts and file paths are not supported.")
    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError("Only recipe version 1 is supported.")
    name = value["name"]
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64 or not name.isprintable():
        raise ValueError("Give the layout a single-line name of 1 to 64 characters.")
    for key, choices in CHOICES.items():
        if value[key] not in choices:
            raise ValueError(f"{key}: choose one of {', '.join(choices)}.")
    percent = value["sidebar_percent"]
    if type(percent) is not int or not 26 <= percent <= 42:
        raise ValueError("Sidebar width must be a whole percentage from 26 to 42.")
    for key in ("first_sections", "sidebar_sections"):
        seq = value[key]
        if (not isinstance(seq, list) or len(seq) > len(KINDS) or any(x not in KINDS for x in seq)
                or len(set(seq)) != len(seq)):
            raise ValueError(f"{key}: use each supported section at most once.")
    if value["columns"] != "single" and not value["sidebar_sections"]:
        raise ValueError("Choose at least one section for the sidebar.")
    if not usable_accent(value["accent"]):
        raise ValueError("Choose a six-digit hex colour dark enough to read on white (4.5:1 contrast).")
    return {**value, "name": name.strip(), "accent": value["accent"].upper()}


def format_from_recipe(template_id, recipe):
    r = validate_recipe(recipe)
    side = r["columns"]
    description = ("One text column." if side == "single" else
                   f"A {r['sidebar_percent']}% {side} sidebar for {', '.join(r['sidebar_sections'])}.")
    return ResumeFormat(
        template_id, r["name"], description, "Drafts using your own design.",
        ", then ".join(r["first_sections"]) or "Draft order", "custom", tuple(r["first_sections"]),
        Layout(r["masthead"], r["headings"], r["dates"], r["body_font"], r["heading_font"], r["skills"],
               r["accent"], rail="none" if side == "single" else side, rail_share=r["sidebar_percent"] / 100,
               rail_sections=tuple(r["sidebar_sections"])))


def recipe_for(fmt):
    """Make an editable starting point without mutating the source layout."""
    r = starter_recipe()
    if not fmt.layout:
        return {**r, "masthead": "centre", "heading_font": "sans", "accent": "#183A8F", "first_sections": []}
    lay = fmt.layout
    return {**r, "columns": "single" if lay.rail == "none" else lay.rail, "sidebar_percent": round(100 * lay.rail_share),
            "sidebar_sections": list(lay.rail_sections), "first_sections": list(fmt.priority), "body_font": lay.body_face,
            "heading_font": lay.display_face, "masthead": lay.masthead, "headings": lay.heading,
            "dates": lay.dates, "skills": lay.skills, "accent": lay.accent}


def catalog_dir(root=None):
    return Path(root or get_project_root()) / "data" / "resumes" / "workshop" / "custom_templates"


def load_custom_format(template_id):
    if not isinstance(template_id, str) or not CUSTOM_ID.fullmatch(template_id):
        raise ValueError("Unknown custom template.")
    path = catalog_dir() / (template_id + ".json")
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 8192:
        raise ValueError("Custom template is missing or invalid.")
    return format_from_recipe(template_id, json.loads(path.read_text(encoding="utf-8")))


def list_custom_formats():
    result = []
    for path in sorted(catalog_dir().glob("custom-*.json")):
        try:
            result.append(load_custom_format(path.stem))
        except (ValueError, OSError):
            continue  # one damaged local recipe must not prevent opening the built-in gallery
    return result
