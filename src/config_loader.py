"""Where the person's data lives, and the few profile facts the resume engine needs.

The code in this repository contains no personal data. Everything about a person (profile, master source, resumes, drafts, reviews)
lives in one folder, the *workspace*, which git ignores. This module is the one place that knows where it is.

Finding the workspace, in this order:
  1. the RESUME_HOME environment variable (tests and throwaway runs point it at another folder);
  2. `workspace/` inside this repository.
If `workspace/` does not exist yet (a fresh clone), it is created from the fictional demo data in `examples/home/` and marked with a
`.demo-data` file. Replace its contents with your own data and delete that file; nothing in `workspace/` is ever committed.

Inside the workspace the engine expects:
    config/profile.yaml          name, years of experience, verified skills (the truthfulness gate reads these)
    data/resumes/                MASTER_SOURCE.md, flavors/, categories/, workshop/, bullet_library.yaml, panel_reviews.yaml
    data/tailored/               built PDFs
    docs/research/               review notes the workshop can show
    BULLET_REVIEW.md             optional source-of-truth notes the workshop can show
"""

from __future__ import annotations

import copy
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

CODE_ROOT = Path(__file__).resolve().parent.parent
DEMO_MARKER = ".demo-data"


def workspace_dir() -> Path:
    return CODE_ROOT / "workspace"


def demo_dir() -> Path:
    return CODE_ROOT / "examples" / "home"


def seed_workspace() -> Path:
    """Create workspace/ from the demo data. Never touches an existing workspace."""
    target = workspace_dir()
    if target.exists():
        return target
    shutil.copytree(demo_dir(), target)
    (target / DEMO_MARKER).write_text(
        "This workspace was created from the fictional demo data in examples/home/.\n"
        "Replace its contents with your own data, then delete this file.\n"
        "Nothing in workspace/ is ever committed (it is in .gitignore).\n", encoding="utf-8")
    print(f"Created {target} from the demo data (fictional person). Put your own data there to replace it.", file=sys.stderr)
    return target


def is_demo(home: Path | None = None) -> bool:
    return ((home or get_project_root()) / DEMO_MARKER).exists()


def get_project_root() -> Path:
    """The workspace folder (kept under this name because the engine and its tests already use it)."""
    override = os.environ.get("RESUME_HOME")
    if override:
        return Path(override)
    return seed_workspace()


_YAML_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}


def load_yaml(file_path: Path) -> dict[str, Any]:
    """Load a YAML file, parsed once per (path, size, modification time). A copy is returned so callers cannot change the cache."""
    key = str(file_path)
    st = os.stat(file_path)
    stamp = (st.st_size, st.st_mtime_ns)
    hit = _YAML_CACHE.get(key)
    if hit and hit[0] == stamp:
        return copy.deepcopy(hit[1])
    with open(file_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    _YAML_CACHE[key] = (stamp, data)
    return copy.deepcopy(data)


@dataclass
class UserProfile:
    """Only what the resume engine reads. The profile file may hold more; the engine ignores it."""
    first_name: str = ""
    last_name: str = ""
    years_of_experience: int = 0
    skills: list[str] = field(default_factory=list)
    education: list[dict] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def file_prefix(self) -> str:
        """Prefix of a flavor file name, for example `Ada_Example_` (empty when the profile has no name)."""
        parts = [p for p in (self.first_name, self.last_name) if p]
        return "_".join(parts).replace(" ", "_") + "_" if parts else ""


def load_profile() -> UserProfile:
    """Read config/profile.yaml from the data home."""
    data = load_yaml(get_project_root() / "config" / "profile.yaml")
    personal = data.get("personal") or {}
    professional = data.get("professional") or {}
    return UserProfile(
        first_name=personal.get("first_name", ""),
        last_name=personal.get("last_name", ""),
        years_of_experience=professional.get("years_of_experience", 0) or 0,
        skills=data.get("skills") or [],
        education=[e for e in (data.get("education") or []) if isinstance(e, dict)],
    )
