"""Offline functional probe. Requires installed Argos EN→ES, no editorial writes."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from traducir_papers import EnglishSentences, ROOT

TITLE = "Public investment and effective demand in a two-sector economy"
SENTENCES = [
    "We study the effects of public investment on employment and effective demand.",
    "Following Kalecki (1968), we assume that workers spend all their wages.",
    "When investment rises by 3.75%, employment increases in both sectors.",
]


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(path):
    output = subprocess.check_output(
        [sys.executable, str(Path(__file__).with_name("traducir_papers.py"))],
        env={**os.environ, "CLEP_CANDIDATES_PATH": str(path),
             "TORCH_FORCE_WEIGHTS_ONLY_LOAD": "1"}, text=True,
    )
    metrics = json.loads(output.strip().splitlines()[-1])
    print(metrics)
    return metrics


def main():
    summary = " ".join(SENTENCES)
    corpus = (ROOT / "data/editorial/candidatos.csv").read_text(encoding="utf-8")
    for source, parts in [(TITLE, [TITLE]), (summary, SENTENCES)]:
        check(source.casefold() not in corpus.casefold(), "Probe already in corpus")
        check(EnglishSentences().split_sentences(source) == parts, "Bad boundaries")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "probe.csv"
        row = dict(content_type="paper", language="en", authors="CLEP",
                   candidate_id="health", title=TITLE, summary=summary)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=row)
            writer.writeheader()
            writer.writerow(row)
        first = run(path)
        check(first["cache_hits"] == 0 and all(first[key] == 2 for key in
              ("attempted_fields", "completed_fields", "persisted_fields")), "Cold run failed")
        with path.open(encoding="utf-8", newline="") as stream:
            saved, = csv.DictReader(stream)
        check(saved["translation_status"] == "VERIFIED" and saved["title_original"] == TITLE
              and saved["summary"] == summary and saved["authors"] == row["authors"]
              and saved["summary_es"] == saved["source_summary_es"], "Record mismatch")
        title, abstract = saved["title_es"], saved["summary_es"]
        print(title, abstract, sep="\n")
        for field, anchors in [(title, ["inversión pública", "demanda efectiva", "dos sectores"]),
                               (abstract, ["inversión pública", "demanda efectiva", "Kalecki",
                                           "1968", "salarios", "3,75%", "ambos sectores"])]:
            positions = [field.lower().find(word.lower()) for word in anchors]
            check(positions == sorted(positions) and all(
                field.lower().count(word.lower()) == 1 for word in anchors), "Content mismatch")
        snapshot = path.read_bytes()
        second = run(path)
        check(second["existing_articles"] == 1 and second["attempted_fields"] == 0
              and second["cache_hits"] == 0 and second["persisted_fields"] == 0
              and snapshot == path.read_bytes(), "Replay changed the record")


if __name__ == "__main__":
    main()
