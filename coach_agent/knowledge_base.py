"""Book knowledge base loader, section chunker, BM25-style retriever, and recipe parser."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
    "your", "you", "can", "will", "not", "use", "if", "when", "per",
}

RECIPE_HEADER_RE = re.compile(r"^####\s+\d+\.\s+(.+?)\s*$")
MACRO_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*kcal\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*P\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*C\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*F",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SectionChunk:
    """A single heading-delimited section from a book chapter or template."""

    source: str
    chapter_title: str
    heading: str
    text: str
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class Recipe:
    """Structured recipe parsed directly from Chapter 11."""

    name: str
    category: str
    kcal: int
    protein_g: int
    carbs_g: int
    fat_g: int
    ingredients: str
    method: str
    plant_based: bool


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization excluding common English stopwords."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


class BookKnowledgeBase:
    """Indexes all Markdown chapters and templates for fast grounded retrieval."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = root_dir or Path(__file__).resolve().parent.parent
        self.chunks: list[SectionChunk] = []
        self.recipes: list[Recipe] = []
        self._doc_freq: Counter[str] = Counter()
        self._avg_len: float = 1.0
        self._load()

    def _load(self) -> None:
        files = sorted((self.root_dir / "chapters").glob("*.md")) + sorted(
            (self.root_dir / "templates").glob("*.md")
        )
        for path in files:
            rel = path.relative_to(self.root_dir).as_posix()
            text = path.read_text(encoding="utf-8")
            self.chunks.extend(self._chunk_markdown(rel, text))

        recipes_path = self.root_dir / "chapters" / "11-meal-templates-recipes.md"
        if recipes_path.exists():
            self.recipes = self._parse_recipes(recipes_path.read_text(encoding="utf-8"))

        if self.chunks:
            for chunk in self.chunks:
                for tok in set(chunk.tokens):
                    self._doc_freq[tok] += 1
            self._avg_len = sum(len(c.tokens) for c in self.chunks) / len(self.chunks)

    @staticmethod
    def _chunk_markdown(source: str, content: str) -> list[SectionChunk]:
        """Split a Markdown file into H2/H3-level semantic chunks."""
        lines = content.splitlines()
        chapter_title = source
        for line in lines:
            if line.startswith("# "):
                chapter_title = line[2:].strip()
                break

        sections: list[tuple[str, list[str]]] = []
        current_heading = chapter_title
        buf: list[str] = []

        for line in lines:
            if line.startswith(("## ", "### ")):
                if buf:
                    sections.append((current_heading, buf))
                current_heading = line.lstrip("#").strip()
                buf = [line]
            else:
                buf.append(line)
        if buf:
            sections.append((current_heading, buf))

        chunks: list[SectionChunk] = []
        for heading, sec_lines in sections:
            body = "\n".join(sec_lines).strip()
            if len(body.split()) < 15:
                continue
            tokens = tuple(tokenize(f"{chapter_title} {heading} {body}"))
            chunks.append(
                SectionChunk(
                    source=source,
                    chapter_title=chapter_title,
                    heading=heading,
                    text=body,
                    tokens=tokens,
                )
            )
        return chunks

    @staticmethod
    def _parse_recipes(content: str) -> list[Recipe]:
        """Extract structured recipes from Chapter 11 Markdown."""
        recipes: list[Recipe] = []
        category = "General"
        lines = content.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("### "):
                category = line[4:].strip()
                i += 1
                continue

            header_match = RECIPE_HEADER_RE.match(line)
            if not header_match:
                i += 1
                continue

            raw_name = header_match.group(1).strip()
            plant_based = "plant-based" in raw_name.lower()
            name = re.sub(r"\s*\*\(Plant-Based\)\*\s*", "", raw_name, flags=re.IGNORECASE).strip()

            kcal = protein = carbs = fat = 0
            ingredients = ""
            method = ""
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(("#", "---")):
                cur = lines[j].strip()
                m = MACRO_RE.search(cur)
                if m:
                    kcal, protein, carbs, fat = (int(float(x)) for x in m.groups())
                elif cur.startswith("- **Ingredients:**"):
                    ingredients = cur.replace("- **Ingredients:**", "").strip()
                elif cur.startswith("- **Method:**"):
                    method = cur.replace("- **Method:**", "").strip()
                j += 1

            if kcal > 0:
                recipes.append(
                    Recipe(
                        name=name,
                        category=category,
                        kcal=kcal,
                        protein_g=protein,
                        carbs_g=carbs,
                        fat_g=fat,
                        ingredients=ingredients,
                        method=method,
                        plant_based=plant_based,
                    )
                )
            i = j
        return recipes

    def search(self, query: str, top_k: int = 4) -> list[SectionChunk]:
        """Return top-k relevant book sections ranked with BM25."""
        q_tokens = tokenize(query)
        if not q_tokens or not self.chunks:
            return []

        n_docs = len(self.chunks)
        k1 = 1.5
        b = 0.75
        scored: list[tuple[float, SectionChunk]] = []

        for chunk in self.chunks:
            tf_counts = Counter(chunk.tokens)
            heading_tokens = set(tokenize(f"{chunk.chapter_title} {chunk.heading}"))
            doc_len = max(1, len(chunk.tokens))
            score = 0.0
            for qt in q_tokens:
                tf = tf_counts.get(qt, 0)
                if tf == 0:
                    continue
                df = self._doc_freq.get(qt, 0)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = tf + k1 * (1.0 - b + b * (doc_len / self._avg_len))
                term_score = idf * ((tf * (k1 + 1.0)) / denom)
                if qt in heading_tokens:
                    term_score *= 1.6
                score += term_score
            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [chunk for _, chunk in scored[:top_k]]
