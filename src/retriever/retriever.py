"""Find local Markdown skills with BM25 keyword ranking."""

from collections import Counter
from dataclasses import dataclass
from math import log1p
from pathlib import Path
import re


BUILTIN_SKILLS = Path(__file__).with_name("skills")
MAX_SKILL_CHARS = 12000
STOP_WORDS = frozenset("""
a about again all an and any are can could do does for from give have how i in is it
me my of on or please show tell that the these this those to use want we what when where
which with would you your
""".split())
ALIASES = {"rmove": "remove", "conetent": "content", "conent": "content", "fpt": "ftp"}
KEYWORDS = re.compile(r"^Keywords:[ \t]*(.+)$", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class Skill:
    name: str
    title: str
    content: str
    keywords: str


def tokenize(text: str) -> list[str]:
    terms = [ALIASES.get(term, term) for term in re.findall(r"[^\W_]+", text.casefold())]
    return [
        term[:-1] if len(term) > 4 and term.endswith("s") and not term.endswith("ss") else term
        for term in terms if term not in STOP_WORDS
    ]


def load_skills(directory: Path | None = None) -> list[Skill]:
    workspace = Path.cwd() if directory is None else Path(directory)
    skills = {}
    for folder in (BUILTIN_SKILLS, workspace / "skills"):
        for path in sorted(folder.glob("*.md")):
            try:
                if not path.is_file() or not path.resolve().is_relative_to(folder.resolve()):
                    continue
                with path.open(encoding="utf-8") as file:
                    content = file.read(MAX_SKILL_CHARS).strip()
            except (OSError, RuntimeError, UnicodeError):
                continue
            if content:
                title = next(
                    (line[2:].strip() for line in content.splitlines() if line.startswith("# ") and line[2:].strip()),
                    path.stem,
                )
                metadata = KEYWORDS.search(content)
                keywords = metadata.group(1).strip() if metadata else f"{path.stem} {title}"
                guidance = KEYWORDS.sub("", content, count=1)
                skills[path.stem] = Skill(path.stem, title, guidance, keywords)
    return sorted(skills.values(), key=lambda item: item.name)


def find_skills(query: str, directory: Path | None = None, *, limit: int = 3) -> list[Skill]:
    terms = set(tokenize(query))
    if not terms or limit < 1:
        return []
    skills = load_skills(directory)
    without_rank = [skill for skill in skills if query.strip().casefold() == skill.name.casefold()]
    if without_rank:
        return without_rank

    documents = [Counter(tokenize(skill.keywords)) for skill in skills]
    if not documents:
        return []
    average_length = max(1, sum(sum(doc.values()) for doc in documents) / len(documents))
    weights = {}
    for term in terms:
        count = sum(term in doc for doc in documents)
        weights[term] = log1p((len(documents) - count + 0.5) / (count + 0.5))

    ranked = []
    for skill, document in zip(skills, documents):
        length_factor = 1.2 * (0.25 + 0.75 * sum(document.values()) / average_length)
        score = sum(
            weights[term] * 2.2 * document[term] / (document[term] + length_factor)
            for term in terms if term in document
        )
        if score:
            ranked.append((score, skill))
    ranked.sort(key=lambda item: (-item[0], item[1].name))
    return [skill for _, skill in ranked[:limit]]


def search_skill(query: str, directory: Path | None = None) -> str:
    matches = find_skills(query, directory, limit=1)
    return matches[0].content if matches else ""
