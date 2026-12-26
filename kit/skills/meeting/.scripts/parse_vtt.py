#!/usr/bin/env python3
"""Zero-dependency WebVTT (.vtt) transcript parser for ShuhariSpec /meeting.

Collapses consecutive cues by the same speaker, unescapes HTML entities,
preserves [HH:MM:SS] anchor timestamps, and reports basic meeting stats
so LLMs can read long (1h+) Teams/Meet transcripts completely and accurately.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

TIME_RE = re.compile(
    r"^(\d{2}:\d{2}:\d{2})\.\d{3}\s*-->\s*(\d{2}:\d{2}:\d{2})\.\d{3}"
)
VOICE_RE = re.compile(r"<v\s+([^>]+)>(.*?)(?:</v>)?$", re.DOTALL)
TAG_RE = re.compile(r"</?[^>]+>")


def parse_vtt(content: str) -> Dict[str, object]:
    lines = content.splitlines()
    turns: List[Tuple[str, str, str]] = []  # (timestamp, speaker, text)
    speakers_set = set()
    first_ts = None
    last_ts = None
    cue_count = 0

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].strip()
        m = TIME_RE.match(line)
        if not m:
            i += 1
            continue

        start_ts, end_ts = m.group(1), m.group(2)
        if first_ts is None:
            first_ts = start_ts
        last_ts = end_ts
        cue_count += 1
        i += 1

        cue_lines: List[str] = []
        while i < n and lines[i].strip() != "":
            cue_lines.append(lines[i].strip())
            i += 1

        raw_text = " ".join(cue_lines).strip()
        if not raw_text:
            continue

        speaker = "Unknown"
        vm = VOICE_RE.match(raw_text)
        if vm:
            speaker = html.unescape(vm.group(1)).strip()
            text = vm.group(2)
        else:
            text = raw_text

        text = html.unescape(TAG_RE.sub("", text))
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue

        speakers_set.add(speaker)

        if turns and turns[-1][1] == speaker:
            prev_ts, prev_spk, prev_txt = turns[-1]
            turns[-1] = (prev_ts, prev_spk, f"{prev_txt} {text}")
        else:
            turns.append((start_ts, speaker, text))

    return {
        "cues": cue_count,
        "turns_count": len(turns),
        "start": first_ts or "00:00:00",
        "end": last_ts or "00:00:00",
        "speakers": sorted(speakers_set),
        "turns": turns,
    }


def format_dialogue(parsed: Dict[str, object]) -> str:
    header = [
        f"# Collapsed Transcript ({parsed['start']} -> {parsed['end']})",
        f"Speakers: {', '.join(parsed['speakers'])}",
        f"Raw cues: {parsed['cues']} | Collapsed turns: {parsed['turns_count']}",
        "",
    ]
    body = [f"[{ts}] {spk}: {txt}" for ts, spk, txt in parsed["turns"]]
    return "\n".join(header + body) + "\n"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Parse WebVTT transcript into clean speaker turns.")
    parser.add_argument("vtt_path", help="Path to the .vtt file")
    parser.add_argument("--out", help="Optional output file path for the collapsed dialogue")
    parser.add_argument("--stats-only", action="store_true", help="Print JSON stats only")
    args = parser.parse_args()

    path = Path(args.vtt_path)
    if not path.is_file():
        print(f"ERROR: File not found: {path}", file=sys.stderr)
        return 1

    content = path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_vtt(content)

    stats = {
        "file": str(path),
        "start": parsed["start"],
        "end": parsed["end"],
        "cues": parsed["cues"],
        "turns_count": parsed["turns_count"],
        "speakers": parsed["speakers"],
    }

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(format_dialogue(parsed), encoding="utf-8")
        stats["out"] = str(out_path)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0

    if args.stats_only:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0

    print(format_dialogue(parsed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
