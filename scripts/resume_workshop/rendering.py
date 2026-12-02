"""On-device PDF builds and the public, fictional template samples."""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import pdfplumber

from scripts.resume_workshop.storage import checked_name, write_atomic
from src.resume.emphasis import plain_emphasis
from src.resume.pdf_generator import render_format_pdf
from src.resume.selection import included_markdown
from src.resume.templates import DEFAULT_TEMPLATE, get_format, get_template
from src.resume.typography import Typography

SOURCES = {
    "harvard": {"name": "Harvard Mignone Center", "url": "https://careerservices.fas.harvard.edu/resources/create-a-strong-resume/"},
    "mit": {"name": "MIT Career Advising", "url": "https://capd.mit.edu/resources/sample-resumes/"},
    "yale": {"name": "Yale Office of Career Strategy", "url": "https://ocs.yale.edu/resources/ocs-resume-template/"},
    "careeronestop": {"name": "CareerOneStop", "url": "https://www.careeronestop.org/JobSearch/Resumes/ResumeGuide/formatting.aspx"},
}


def parse_engine(stdout):
    out = {"truthfulness": [], "untraceable": [], "drift": []}
    key = None
    for line in stdout.splitlines():
        match = re.match(r"^(truthfulness flags|untraceable numbers|drift flags) \(\d+\)", line)
        if match:
            key = {"truthfulness flags": "truthfulness", "untraceable numbers": "untraceable",
                   "drift flags": "drift"}[match[1]]
        elif key and line.startswith("  - "):
            body = line[4:].strip()
            if key == "drift":
                parts = re.match(r"^\[(\w+)( BLOCKING)?\]\s*(.*?)\s*::\s*(.*)$", body)
                tag, blocking, msg, text = parts.groups() if parts else ("", None, body, "")
                out[key].append({"tag": tag, "msg": msg, "text": text, "blocking": bool(blocking)})
            else:
                out[key].append(body)
        elif line.strip() and not line.startswith(" "):
            key = None
    return out


def analyse_pdf(pdf, md):
    tails = set()
    for line in included_markdown(md).splitlines():
        if line.strip().startswith(("- ", "\u2022 ")):
            words = plain_emphasis(line.strip()[2:]).split()
            tails.update(tuple(words[-n:]) for n in (2, 3) if len(words) >= n)
    with pdfplumber.open(pdf) as doc:
        info = {"pages": len(doc.pages), "height": round(doc.pages[0].height), "orphans": [], "lines": 0}
        info["bottom"] = round(max((w["bottom"] for w in doc.pages[-1].extract_words()), default=0))
        previous = ""
        for page in doc.pages:
            lines = (page.extract_text() or "").splitlines()
            info["lines"] += len(lines)
            for line in lines:
                s = line.strip()
                if (previous, *s.split()) in tails and len(s) <= 35:
                    info["orphans"].append(s)
                previous = s.split()[-1] if s else ""
        return info


class RenderBusy(Exception):
    pass


class RenderService:
    def __init__(self, root, exports, previews):
        self.root, self.exports, self.previews = root, exports, previews
        self.slots = threading.BoundedSemaphore(2)
        self.samples = {}
        self.sample_lock = threading.Lock()

    def thumbnail(self, template):
        fmt = get_format(template)
        # PDFium, used by pdfplumber's rasterizer, must not rasterize on concurrent threads.
        with self.sample_lock:
            if template not in self.samples:
                if len(self.samples) >= 48:
                    self.samples.pop(next(iter(self.samples)))
                self.samples[template] = self._sample_image(fmt, 68)
            return self.samples[template]

    def proposal_image(self, fmt):
        with self.sample_lock:
            return self._sample_image(fmt, 96)

    def _sample_image(self, fmt, resolution):
        sample = Path(__file__).with_name("sample.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(dir=self.previews) as tmp:
            pdf = Path(tmp) / "sample.pdf"
            render_format_pdf(sample, str(pdf), fmt)
            with pdfplumber.open(pdf) as doc:
                image = doc.pages[0].to_image(resolution=resolution).original
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                return buffer.getvalue()

    def export_file(self, name, template):
        get_template(template)
        folder = self.exports if template == DEFAULT_TEMPLATE else self.exports / "templates" / template
        return folder / (checked_name(name) + ".pdf")

    def build(self, md, export_name="", template=DEFAULT_TEMPLATE, typography=None):
        get_template(template)
        options = Typography.parse(typography).options()
        if not isinstance(md, str) or not md.strip():
            raise ValueError("Nothing to render.")
        if not isinstance(export_name, str):
            raise ValueError("Export requires a draft name.")
        dest = self.export_file(export_name, template) if export_name else None
        if not self.slots.acquire(timeout=3):
            raise RenderBusy("Two PDFs are already building. Try again in a moment.")
        rid = uuid.uuid4().hex
        src, pdf = self.previews / (rid + ".md"), self.previews / (rid + ".pdf")
        try:
            for f in self.previews.glob("*.pdf"):
                try:
                    if time.time() - f.stat().st_mtime > 3600:
                        f.unlink()
                except OSError:
                    pass
            src.write_text(md, encoding="utf-8")
            r = subprocess.run(
                [sys.executable, "-m", "src.resume.build_flavor", str(src), "-o", str(pdf),
                 "--max-pages", "3", "--fit-pages", "1", "--template", template, "--typography", json.dumps(options)],
                cwd=self.root, env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2]),
                                        RESUME_HOME=str(self.root), PYTHONIOENCODING="utf-8"),
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
            if r.returncode or not pdf.exists():
                pdf.unlink(missing_ok=True)
                checks = parse_engine(r.stdout)
                skills = [s.removesuffix(" [BLOCKING]") for s in checks["truthfulness"] if s.endswith(" [BLOCKING]")]
                reasons = []
                if skills:
                    reasons.append("Not in your verified skills profile: " + ", ".join(dict.fromkeys(skills)) +
                                   ". Remove from Skills for this draft, or verify your experience before adding it to the profile.")
                reasons.extend(d["msg"] for d in checks["drift"] if d["blocking"])
                if not reasons:
                    failure = next((s for s in reversed(r.stdout.splitlines()) if s.startswith("FAIL:")), "")
                    reasons.append(failure or r.stderr.strip()[-900:] or "PDF build failed.")
                return {"ok": False, "error": " ".join(reasons), "blocking_skills": skills}
            result = {"ok": True, "url": f"/render/{rid}.pdf", "template": template, "checks": parse_engine(r.stdout)}
            try:
                result["pdf"] = analyse_pdf(pdf, md)
            except Exception:
                result["pdf"] = {"pages": 0, "error": "Could not inspect the generated PDF."}
            if dest:
                write_atomic(dest, pdf.read_bytes())
                rel = dest.relative_to(self.exports).as_posix()
                result["export"] = {"path": dest.relative_to(self.root).as_posix(), "url": "/exports/" + quote(rel)}
            return result
        except subprocess.TimeoutExpired:
            pdf.unlink(missing_ok=True)
            return {"ok": False, "error": "The PDF build took longer than 90 seconds."}
        finally:
            try:
                src.unlink(missing_ok=True)
            finally:
                self.slots.release()
