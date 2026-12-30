#!/usr/bin/env python3
"""Generic JSONL batch runner for GitHub Actions."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

SUPPORTED_TYPES = ("summarize", "classify", "tag", "format")

MOCK_LABELS = {
    "summarize": "要約モック",
    "classify": "分類モック",
    "tag": "タグ抽出モック",
    "format": "整形モック",
}


def process_job(job: dict[str, Any]) -> str:
    """Process a single job and return its result.

    Replace the body of this function when integrating a real backend
    (e.g., an LLM API, local model, or custom processing pipeline).

    Args:
        job: Parsed job dictionary with keys:
            - id (str): Unique job identifier.
            - type (str): One of SUPPORTED_TYPES.
            - text (str): Input text to process.
            - options (dict): Optional type-specific settings.

    Returns:
        Result value for the job (JSON-serializable, typically str).

    Raises:
        ValueError: If the job type is unsupported.
    """
    job_type = job["type"]
    if job_type not in SUPPORTED_TYPES:
        raise ValueError(
            f"Unsupported job type '{job_type}'. "
            f"Expected one of: {', '.join(SUPPORTED_TYPES)}"
        )

    text = job["text"]
    preview = text[:100].replace("\r\n", " ").replace("\n", " ")
    label = MOCK_LABELS[job_type]
    return f"[MOCK:{job_type}] {label}: {preview}"


def validate_job(raw: Any, line_number: int) -> dict[str, Any]:
    """Validate and normalize a single parsed JSON job entry."""
    if not isinstance(raw, dict):
        raise ValueError(f"Line {line_number}: job entry must be a JSON object")

    job_id = raw.get("id")
    job_type = raw.get("type")
    text = raw.get("text")
    options = raw.get("options", {})

    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError(f"Line {line_number}: 'id' must be a non-empty string")
    if not isinstance(job_type, str) or not job_type.strip():
        raise ValueError(f"Line {line_number}: 'type' must be a non-empty string")
    if not isinstance(text, str):
        raise ValueError(f"Line {line_number}: 'text' must be a string")
    if options is None:
        options = {}
    if not isinstance(options, dict):
        raise ValueError(f"Line {line_number}: 'options' must be a JSON object")

    return {
        "id": job_id,
        "type": job_type,
        "text": text,
        "options": options,
    }


def run_batch(input_path: Path, output_dir: Path) -> list[dict[str, Any]]:
    """Read jobs from a JSONL file, process each job, and write outputs."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    results: list[dict[str, Any]] = []

    with input_path.open("r", encoding="utf-8") as infile:
        for line_number, raw_line in enumerate(infile, start=1):
            line = raw_line.strip()
            if not line:
                continue

            job_id = f"line-{line_number}"
            job_type = "unknown"

            try:
                parsed = json.loads(line)
                if isinstance(parsed, dict):
                    if isinstance(parsed.get("id"), str) and parsed["id"].strip():
                        job_id = parsed["id"]
                    if isinstance(parsed.get("type"), str) and parsed["type"].strip():
                        job_type = parsed["type"]

                job = validate_job(parsed, line_number)
                output = process_job(job)
                results.append(
                    {
                        "id": job["id"],
                        "type": job["type"],
                        "status": "success",
                        "result": output,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                results.append(
                    {
                        "id": job_id,
                        "type": job_type,
                        "status": "error",
                        "result": f"Error: {exc}",
                    }
                )

    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / "results.jsonl"
    summary_path = output_dir / "summary.md"

    with results_path.open("w", encoding="utf-8", newline="\n") as outfile:
        for entry in results:
            outfile.write(json.dumps(entry, ensure_ascii=False) + "\n")

    summary_md = build_summary_markdown(results, input_path)
    summary_path.write_text(summary_md, encoding="utf-8", newline="\n")

    return results


def build_summary_markdown(results: list[dict[str, Any]], input_path: Path) -> str:
    """Build a Markdown summary report from batch execution results."""
    total = len(results)
    success_count = sum(1 for r in results if r["status"] == "success")
    error_count = total - success_count
    success_rate = (success_count / total * 100.0) if total > 0 else 0.0

    type_totals: Counter[str] = Counter()
    type_success: Counter[str] = Counter()
    type_errors: Counter[str] = Counter()

    for r in results:
        job_type = str(r.get("type", "unknown"))
        type_totals[job_type] += 1
        if r.get("status") == "success":
            type_success[job_type] += 1
        else:
            type_errors[job_type] += 1

    lines = [
        "# Batch Run Summary",
        "",
        f"- **Input file**: `{input_path.as_posix()}`",
        f"- **Total jobs**: {total}",
        f"- **Succeeded**: {success_count}",
        f"- **Failed**: {error_count}",
        f"- **Success rate**: {success_rate:.1f}%",
        "",
        "## Breakdown by Type",
        "",
        "| Type | Total | Succeeded | Failed |",
        "| --- | ---: | ---: | ---: |",
    ]

    ordered_types = list(SUPPORTED_TYPES) + sorted(
        t for t in type_totals if t not in SUPPORTED_TYPES
    )
    for job_type in ordered_types:
        if type_totals[job_type] == 0:
            continue
        lines.append(
            f"| `{job_type}` | {type_totals[job_type]} | "
            f"{type_success[job_type]} | {type_errors[job_type]} |"
        )

    if total == 0:
        lines.append("| _(none)_ | 0 | 0 | 0 |")

    lines.extend(
        [
            "",
            "## Job Status",
            "",
            "| ID | Type | Status |",
            "| --- | --- | --- |",
        ]
    )

    for r in results:
        lines.append(f"| `{r['id']}` | `{r['type']}` | `{r['status']}` |")

    if total == 0:
        lines.append("| _(none)_ | - | - |")

    failed_jobs = [r for r in results if r["status"] != "success"]
    if failed_jobs:
        lines.extend(["", "## Errors", ""])
        for r in failed_jobs:
            lines.append(f"- `{r['id']}` (`{r['type']}`): {r['result']}")

    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Run batch jobs from a JSONL file and write results and summary."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("jobs/jobs.jsonl"),
        help="Path to the input JSONL file (default: jobs/jobs.jsonl)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("results"),
        help="Directory for output files (default: results)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    results = run_batch(args.input, args.output_dir)
    total = len(results)
    succeeded = sum(1 for r in results if r["status"] == "success")
    failed = total - succeeded
    print(
        f"Processed {total} job(s): {succeeded} succeeded, {failed} failed. "
        f"Outputs written to '{args.output_dir.as_posix()}/'."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
