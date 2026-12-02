"""Local draft text, layout preferences and recoverable edits."""
import hashlib
import json
import re
import threading
import time
import uuid
from pathlib import Path, PureWindowsPath

from src.resume.custom_templates import CUSTOM_ID
from src.resume.templates import DEFAULT_TEMPLATE, get_template
from src.resume.typography import Typography

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,59}\Z")


def checked_name(name):
    if not isinstance(name, str) or not NAME_RE.fullmatch(name) or PureWindowsPath(name + ".md").is_reserved():
        raise ValueError("Use a draft name of 1-60 letters, digits, spaces, dots, dashes or underscores.")
    return name


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_bytes(data)
        # Windows indexers can briefly hold the prior file without delete sharing.
        for attempt in range(5):
            try:
                tmp.replace(path)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 4:
                    raise
                time.sleep(0.025 * (2 ** attempt))
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path, value):
    write_atomic(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


class DraftConflict(ValueError):
    pass


def _revision(data):
    return hashlib.sha256(data).hexdigest()


def file_etag(path):
    return '"' + (_revision(path.read_bytes()) if path.is_file() else "absent") + '"'


class DraftStore:
    def __init__(self, workspace):
        self.drafts = workspace / "drafts"
        self.snapshots = workspace / "_history"
        self.trash = self.drafts / "_trash"
        self.lock = threading.RLock()

    def path(self, name):
        return self.drafts / (checked_name(name) + ".md")

    @staticmethod
    def _layout(p):
        meta = p.with_suffix(".template.json")
        return json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {"template": DEFAULT_TEMPLATE}

    def _write_layout(self, p, **changes):
        if not p.is_file():
            raise FileNotFoundError("No such draft.")
        old = self._layout(p)
        updated = {**old, **changes}
        if not updated.get("typography"):
            updated.pop("typography", None)
        if updated != old:
            write_json(p.with_suffix(".template.json"), updated)

    def list(self):
        return [{"name": p.stem, "modified": p.stat().st_mtime}
                for p in sorted(self.drafts.glob("*.md")) if p.is_file()]

    def load(self, name):
        p = self.path(name)
        with self.lock:
            data = p.read_bytes()
            layout = self._layout(p)
            template = layout["template"]
            result = {"name": name, "md": data.decode("utf-8"), "revision": _revision(data), "template": template,
                      "typography": Typography.parse(layout.get("typography")).options()}
            try:
                get_template(template)
            except ValueError:
                if not isinstance(template, str) or not CUSTOM_ID.fullmatch(template):
                    raise
                result.update(template=DEFAULT_TEMPLATE, missing_template=template)
            return result

    def set_template(self, name, template):
        p = self.path(name)
        get_template(template)
        with self.lock:
            self._write_layout(p, template=template)
        return {"name": name, "template": template}

    def set_typography(self, name, options, previous):
        p = self.path(name)
        if not isinstance(options, dict) or not isinstance(previous, dict):
            raise ValueError("Provide the new and previous PDF settings.")
        new, expected = Typography.parse(options).options(), Typography.parse(previous).options()
        with self.lock:
            current = self._layout(p).get("typography", {})
            if current != expected and current != new:
                raise DraftConflict("PDF settings changed in another tab. Reload the draft before applying them.")
            self._write_layout(p, typography=new)
        return {"name": name, "typography": new}

    def save(self, name, md, revision=None, template=None, typography=None):
        p = self.path(name)
        if not isinstance(md, str):
            raise ValueError("Draft text must be a string.")
        if template is not None:
            get_template(template)
        layout = {"template": template} if template is not None else {}
        if typography is not None:
            layout["typography"] = Typography.parse(typography).options()
        data = md.encode("utf-8")
        with self.lock:
            old = p.read_bytes() if p.exists() else None
            if revision is not None and revision != (_revision(old) if old is not None else ""):
                raise DraftConflict("This draft changed on disk. Duplicate your edits under a new name, or reload the saved version.")
            if old != data:
                if old is not None:
                    h = self.snapshots / name
                    existing = sorted(h.glob("*.md"))
                    if not existing or time.time() - existing[-1].stat().st_mtime > 90:
                        write_atomic(h / f"{time.strftime('%Y%m%d-%H%M%S')}.md", old)
                        for stale in sorted(h.glob("*.md"))[:-40]:
                            stale.unlink()
                write_atomic(p, data)
            if layout:
                self._write_layout(p, **layout)
            return {"saved": name, "modified": p.stat().st_mtime, "revision": _revision(data)}

    def delete(self, name):
        p = self.path(name)
        with self.lock:
            if p.exists():
                self.trash.mkdir(parents=True, exist_ok=True)
                dst = self.trash / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.md"
                p.rename(dst)
                meta = p.with_suffix(".template.json")
                if meta.exists():
                    meta.rename(dst.with_suffix(".template.json"))
        return {"deleted": name}

    def history(self, name, snapshot=None):
        h = self.snapshots / checked_name(name)
        if snapshot:
            if not re.fullmatch(r"\d{8}-\d{6}", snapshot):
                raise ValueError("Invalid snapshot ID.")
            return {"md": (h / (snapshot + ".md")).read_text(encoding="utf-8")}
        return [{"id": p.stem, "size": p.stat().st_size} for p in sorted(h.glob("*.md"), reverse=True)]
