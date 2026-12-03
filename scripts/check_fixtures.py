#!/usr/bin/env python
"""Scan fixture files for data that looks real.

This is a guard, not a proof: it flags common real-world patterns (non-example
domains, personal e-mail providers, mainland mobile numbers, 18-digit ID
numbers).  It intentionally accepts only the reserved ``example.com`` /
``example.org`` / ``example.net`` / ``example.test`` domains.

Usage::

    python scripts/check_fixtures.py --path tests/fixtures
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ALLOWED_DOMAINS = {"example.com", "example.org", "example.net", "example.test"}
URL_RE = re.compile(r"https?://([^/\s\"']+)")
EMAIL_RE = re.compile(r"[\w.+-]+@([\w.-]+\.[A-Za-z]{2,})")
MOBILE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")


def scan_text(text: str, source: str) -> list[str]:
    hits: list[str] = []
    for host in URL_RE.findall(text):
        hostname = host.split(":")[0].lower()
        if hostname not in ALLOWED_DOMAINS:
            hits.append(f"{source}: non-example URL host {hostname}")
    for domain in EMAIL_RE.findall(text):
        if domain.lower() not in ALLOWED_DOMAINS:
            hits.append(f"{source}: non-example e-mail domain {domain}")
    for number in MOBILE_RE.findall(text):
        hits.append(f"{source}: possible mainland mobile number {number}")
    for number in ID_CARD_RE.findall(text):
        hits.append(f"{source}: possible 18-digit ID number {number}")
    return hits


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default="tests/fixtures")
    args = parser.parse_args()

    root = Path(args.path)
    if not root.exists():
        print(f"path not found: {root}")
        return 2

    hits: list[str] = []
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        hits.extend(scan_text(text, str(path)))

    for hit in hits:
        print(hit)
    print(f"hits={len(hits)}")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
