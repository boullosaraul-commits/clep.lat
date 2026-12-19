#!/usr/bin/env python3
"""Traduce título y abstract EN→ES con Argos Translate antes de preparar papers.

No resume ni interpreta. Conserva autores literalmente. Omite registros archivados
y bloquea individualmente los metadatos incompletos sin abortar el lote.
"""
from __future__ import annotations

import csv
import json
import os
import re
import warnings
from importlib.metadata import version as package_version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = Path(os.getenv("CLEP_CANDIDATES_PATH", ROOT / "data/editorial/candidatos.csv"))

TRANSLATION_FIELDS = (
    "title_original", "title_es", "summary_es", "source_summary_es",
    "translation_status", "translation_method", "translation_engine",
    "translation_engine_version", "source_language", "target_language",
    "translation_disclosure", "translation_error",
)


def clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


class SegmentationError(RuntimeError):
    pass


class EnglishSentences:
    """Argos 1.11 SBD interface. Input has already been whitespace-normalized."""

    boundary = re.compile(r"""[.!?]["'”’)]*\s+(?=[A-Z0-9("“])""")
    abbreviation = re.compile(
        r"\b(?:Dr|Prof|Mr|Mrs|Ms|Fig|Figs|Eq|Eqs|Sec|Vol|No|pp|vs|e\.g|i\.e|et al)\.$",
        re.I,
    )

    def split_sentences(self, text):
        parts = []
        start = 0
        for match in self.boundary.finditer(text):
            part = text[start:match.end()].rstrip()
            if self.abbreviation.search(part) or re.search(r"\b[A-Z]\.$", part) and (
                len(part) == 2 or re.search(r"(?:\b[A-Z]\.){2,}$", part)
                or re.search(r"\b[A-Z][a-z]+ [A-Z]\.$", part)
            ):
                continue
            parts.append(part)
            start = match.end()
        parts.append(text[start:])
        if not all(parts) or " ".join(parts) != text:
            raise SegmentationError("PAPER_SEGMENTATION_LOSS")
        return parts


def _translator():
    try:
        import argostranslate.translate as translate
    except ImportError as exc:
        raise RuntimeError("ARGOS_NOT_INSTALLED") from exc
    installed = translate.get_installed_languages()
    source = next((lang for lang in installed if lang.code == "en"), None)
    target = next((lang for lang in installed if lang.code == "es"), None)
    if not source or not target:
        raise RuntimeError("ARGOS_EN_ES_MODEL_MISSING")
    translation = source.get_translation(target)
    if not isinstance(translation, translate.CachedTranslation) or not isinstance(
        translation.underlying, translate.PackageTranslation
    ):
        raise RuntimeError("ARGOS_DIRECT_EN_ES_REQUIRED")
    if not hasattr(translation.underlying, "sentencizer"):
        raise SegmentationError("ARGOS_SBD_INTERFACE_MISSING")
    translation.underlying.sentencizer = EnglishSentences()
    return translation


def translate_rows(rows, translate_fn, engine_version="installed", metrics=None):
    pending = []
    changed = 0
    for row in rows:
        if clean(row.get("content_type")).lower() != "paper":
            continue
        if clean(row.get("status")).upper() == "ARCHIVADO":
            continue
        language = clean(row.get("source_language") or row.get("language")).lower()
        if language not in {"en", "eng", "english", "inglés", "ingles"}:
            continue
        title = clean(row.get("title_original") or row.get("title"))
        authors = clean(row.get("authors"))
        abstract = clean(row.get("source_summary") or row.get("summary") or row.get("abstract") or row.get("description"))
        missing = next((code for value, code in (
            (title, "PAPER_TITLE_MISSING"),
            (authors, "PAPER_AUTHORS_MISSING"),
            (abstract, "PAPER_ABSTRACT_MISSING"),
        ) if not value), None)
        es = clean(row.get("title_es"))
        summary = clean(row.get("source_summary_es")) or clean(row.get("summary_es"))
        if es and summary:
            if metrics is not None:
                metrics["existing_articles"] += 1
            continue
        if missing:
            error = f"{missing}:{row.get('candidate_id', '')}"
            before = dict(row)
            row["translation_status"] = "BLOCKED"
            row["translation_error"] = error
            changed += row != before
            warnings.warn(error, RuntimeWarning)
            continue
        pending.append((row, title, abstract, es, summary))

    if metrics is not None:
        metrics["pending_articles"] = len(pending)
    for row, title, abstract, es, summary in pending:
        title_es = es or clean(translate_fn(title))
        summary_es = summary or clean(translate_fn(abstract))
        if not title_es or not summary_es:
            raise RuntimeError(f"PAPER_TRANSLATION_EMPTY:{row.get('candidate_id','')}")
        row["title_original"] = title
        if not es:
            row["title_es"] = title_es
        # meta_for currently consumes title; preserve both without touching author names.
        row["title"] = f"{title} — ES: {title_es}"
        for field in ("summary_es", "source_summary_es"):
            if not clean(row.get(field)):
                row[field] = summary_es
        row["source_language"] = "en"
        row["target_language"] = "es"
        row["translation_status"] = "VERIFIED"
        row["translation_error"] = ""
        row["translation_method"] = "machine_translation"
        row["translation_engine"] = "argos-translate"
        row["translation_engine_version"] = (metrics or {}).get("argos_version", engine_version)
        row["translation_disclosure"] = "ES · Traducción automática del abstract original"
        changed += 1
    return changed


def main():
    if not CANDIDATES.exists():
        raise SystemExit(f"no existe {CANDIDATES}")
    with CANDIDATES.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        fields = list(reader.fieldnames or [])
    for field in TRANSLATION_FIELDS:
        if field not in fields:
            fields.append(field)
    metrics = dict(received_rows=len(rows), received_articles=sum(
        clean(r.get("content_type")).lower() == "paper" for r in rows), pending_articles=0, existing_articles=0,
                   attempted_fields=0, completed_fields=0, cache_hits=0,
                   persisted_fields=0, segmentation_errors=0, translation_errors=0,
                   persistence_errors=0)
    engine = None

    def generate(text):
        nonlocal engine
        try:
            hit = engine is not None and len(engine.cache.get(text, [])) == 1
            metrics["cache_hits" if hit else "attempted_fields"] += 1
            if engine is None:
                engine = _translator()
                metrics["argos_version"] = package_version("argostranslate")
            result = clean(engine.translate(text))
            if not result:
                raise RuntimeError("PAPER_TRANSLATION_EMPTY")
            if not hit:
                metrics["completed_fields"] += 1
            return result
        except SegmentationError:
            metrics["segmentation_errors"] += 1
            raise
        except Exception:
            metrics["translation_errors"] += 1
            raise

    try:
        changed = translate_rows(rows, generate, metrics=metrics)
        if changed:
            tmp = CANDIDATES.with_suffix(".tmp")
            try:
                with tmp.open("w", encoding="utf-8", newline="") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
                tmp.replace(CANDIDATES)
                metrics["persisted_fields"] = metrics["completed_fields"]
            except Exception:
                metrics["persistence_errors"] += 1
                raise
    finally:
        print(json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main()
