"""
Parse HCAI/OSHPD published Standard Review Comment PDFs into knowledge-base entries.

Emits entries shaped for src/rag/knowledge_base.py:
    {id, text, source, section, type, discipline, ...provenance}

Regenerates data/hcai_standard_comments.json from HCAI's published PDFs.

Source PDFs: https://hcai.ca.gov/facilities/building-safety/building-and-construction-projects/comments-activities

    python scripts/parse_standard_comments.py data/hcai_standard_comments.json /path/to/*.pdf

Output feeds the RAG knowledge base, NOT hcai_rules.json — see CLAUDE.md.
"""
import json
import re
import sys
from pathlib import Path

import pdfplumber

# Lines that repeat as running headers/footers and must not land inside a comment body.
NOISE = re.compile(
    r"^(State of California|Office of Statewide|Facilities Development|400 R Street|"
    r"Sacramento, CA|\(916\) 440-8300|700 N\. Alameda|Los Angeles, CA|\(213\) 897-0166|"
    r"www\.oshpd\.ca\.gov|Standard (Structural|Geotechnical)[^\n]*|"
    r"The \d{4} California Building Standards Code|Page \d+|\d+\s*$)",
    re.IGNORECASE,
)

# A comment opener: "(14) Title", "(G5) Title" (OSHPD 1) or "(a) Title" (OSHPD 2)
OPENER = re.compile(r"^\((G?\d{1,3}|[a-z]{1,2})\)\s+(\S.{0,90})$")
REFERENCE = re.compile(r"^References?:\s*(.+)$", re.IGNORECASE)
# Trailing fillable-form block appended after the last comment in some documents.
FORM_TAIL = re.compile(r"^(Prepared By|Organization|Email|Phone|Ext)\s*:", re.IGNORECASE)
MAX_CHUNK = 1800


def ordinal(token: str) -> int:
    """Sequence position for '7', 'G7' or 'g' so out-of-run false openers are dropped."""
    if token.startswith("G") and token[1:].isdigit():
        return int(token[1:])
    if token.isdigit():
        return int(token)
    value = 0
    for ch in token:
        value = value * 26 + (ord(ch) - ord("a") + 1)
    return value


def chunk(text: str) -> list[str]:
    """Split an over-long comment on sentence boundaries so RAG embeddings stay sharp."""
    if len(text) <= MAX_CHUNK:
        return [text]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.;:])\s+", text):
        if current and len(current) + len(sentence) + 1 > MAX_CHUNK:
            parts.append(current.strip())
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current.strip():
        parts.append(current.strip())
    return parts


def meta_from_name(stem: str) -> dict:
    year = re.search(r"(20\d{2})", stem)
    if "geotech" in stem:
        discipline, slug = "Geotechnical", "GEO"
    elif "electrical" in stem:
        discipline, slug = "Electrical", "ELE"
    else:
        discipline, slug = "Structural", "STR"
    level = "OSHPD 2" if "oshpd-2" in stem else "OSHPD 1"
    if "oshpd-2" in stem:
        slug += "2"
    return {
        "discipline": discipline,
        "slug": slug,
        "code_edition": year.group(1) if year else "unknown",
        "oshpd_level": level,
    }


def clean_lines(pdf_path: Path) -> list[str]:
    out: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for raw in (page.extract_text() or "").split("\n"):
                line = raw.strip()
                if line and not NOISE.match(line):
                    out.append(line)
    return out


def split_comments(lines: list[str]) -> list[tuple[str, str, list[str]]]:
    """Return (number, title, body_lines). Keeps only a strictly increasing run."""
    starts = []
    last_num = 0
    for i, line in enumerate(lines):
        m = OPENER.match(line)
        if not m:
            continue
        token = m.group(1)
        num = ordinal(token)
        # Guard against body text that merely begins with "(2)" or "(e)".
        if num != last_num + 1:
            continue
        starts.append((i, token, m.group(2).strip()))
        last_num = num

    comments = []
    for idx, (line_no, token, title) in enumerate(starts):
        end = starts[idx + 1][0] if idx + 1 < len(starts) else len(lines)
        comments.append((token, title, lines[line_no + 1 : end]))
    return comments


def parse(pdf_path: Path) -> list[dict]:
    info = meta_from_name(pdf_path.stem)
    lines = clean_lines(pdf_path)
    entries = []

    for token, title, body in split_comments(lines):
        refs: list[str] = []
        kept: list[str] = []
        for line in body:
            if FORM_TAIL.match(line):
                break                           # appendix form, not comment text
            m = REFERENCE.match(line)
            if m:
                raw = m.group(1).rstrip(".")
                refs += [p.strip() for p in re.split(r"\s+and\s+|;\s*", raw) if p.strip()]
            else:
                kept.append(line)

        text = " ".join(kept).strip()
        if len(text) < 40:          # headers, stubs, signature blocks
            continue

        pieces = chunk(f"{title}. {text}")
        base_id = f"HCAI-SC-{info['slug']}-{info['code_edition']}-{token}"
        for n, piece in enumerate(pieces, start=1):
            entries.append({
                "id": base_id if len(pieces) == 1 else f"{base_id}-p{n}",
                "text": piece,
                "source": f"HCAI/OSHPD Standard {info['discipline']} Review Comments, "
                          f"{info['code_edition']} CBSC",
                "section": f"({token})",
                "type": "standard_comment",
                "discipline": info["discipline"],
                "title": title,
                "code_edition": info["code_edition"],
                "oshpd_level": info["oshpd_level"],
                "code_references": refs,
                "source_document": pdf_path.stem,
                "part": n,
                "parts": len(pieces),
            })
    return entries


def main() -> None:
    out_path = Path(sys.argv[1])
    all_entries: list[dict] = []
    for arg in sys.argv[2:]:
        p = Path(arg)
        found = parse(p)
        all_entries += found
        print(f"{p.stem:<58} {len(found):>4} comments")

    seen, deduped = set(), []
    for e in all_entries:
        if e["id"] in seen:
            continue
        seen.add(e["id"])
        deduped.append(e)

    out_path.write_text(json.dumps(deduped, indent=2, ensure_ascii=False))
    print(f"\nwrote {len(deduped)} entries -> {out_path}")


if __name__ == "__main__":
    main()
