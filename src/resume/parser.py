"""Resume parser - extracts content from PDF/DOCX resumes."""

import re
from pathlib import Path

# Precompile skill patterns once at module level
_SKILL_PATTERNS = [re.compile(p, re.IGNORECASE) for p in [
    r"\bPython\b", r"\bJava\b", r"\bJavaScript\b", r"\bTypeScript\b",
    r"\bReact\b", r"\bAngular\b", r"\bVue\.?js\b", r"\bNode\.?js\b",
    r"\bDjango\b", r"\bFlask\b", r"\bFastAPI\b", r"\bSpring\b",
    r"\bAWS\b", r"\bAzure\b", r"\bGCP\b", r"\bDocker\b", r"\bKubernetes\b",
    r"\bSQL\b", r"\bNoSQL\b", r"\bMongoDB\b", r"\bPostgreSQL\b", r"\bMySQL\b",
    r"\bRedis\b", r"\bElasticsearch\b", r"\bKafka\b",
    r"\bGit\b", r"\bCI/CD\b", r"\bJenkins\b", r"\bTerraform\b",
    r"\bMachine Learning\b", r"\bDeep Learning\b", r"\bNLP\b",
    r"\bTensorFlow\b", r"\bPyTorch\b", r"\bPandas\b", r"\bNumPy\b",
    r"\bREST\b", r"\bGraphQL\b", r"\bMicroservices\b",
    r"\bLinux\b", r"\bAgile\b", r"\bScrum\b",
    r"\bC\+\+\b", r"\bC#\b", r"\bGo\b", r"\bRust\b", r"\bSwift\b",
    r"\bHTML\b", r"\bCSS\b", r"\bSASS\b", r"\bTailwind\b",
]]


def parse_resume(file_path: str) -> str:
    """Parse a resume file and return its text content."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _parse_pdf(path)
    elif suffix in (".docx", ".doc"):
        return _parse_docx(path)
    elif suffix == ".txt":
        return path.read_text(encoding="utf-8")
    else:
        raise ValueError(f"Unsupported resume format: {suffix}. Use .pdf, .docx, or .txt")


def _parse_pdf(path: Path) -> str:
    """Extract text from a PDF file."""
    import pdfplumber
    text_parts = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
    return "\n".join(text_parts)


def _parse_docx(path: Path) -> str:
    """Extract text from a DOCX file."""
    from docx import Document
    doc = Document(str(path))
    return "\n".join(para.text for para in doc.paragraphs if para.text.strip())


def extract_skills(resume_text: str) -> list[str]:
    """Extract skills from resume text using keyword matching."""
    found_skills = set()
    for pattern in _SKILL_PATTERNS:
        for m in pattern.findall(resume_text):
            found_skills.add(m.strip())
    return sorted(found_skills)


def find_resume_file(data_dir: str | None = None) -> str | None:
    """Find the first resume file in the data directory (default: data/resumes in the data home)."""
    from src.config_loader import get_project_root
    resume_dir = Path(data_dir) if data_dir else get_project_root() / "data" / "resumes"
    if not resume_dir.exists():
        return None

    for ext in (".pdf", ".docx", ".doc", ".txt"):
        files = list(resume_dir.glob(f"*{ext}"))
        if files:
            return str(files[0])

    return None
