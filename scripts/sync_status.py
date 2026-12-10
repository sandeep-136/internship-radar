#!/usr/bin/env python3
"""Fold application-status issues from the repo into data/status.json.

The dashboard writes status changes by opening a GitHub issue whose title starts
with "[status]" and whose body holds one `posting-id|status` line per change.
This script is the write path that turns those issues into dashboard data.
"""
import datetime as dt
import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
VALID = {"none", "applied", "interview", "offer", "rejected", "skipped"}
LINE = re.compile(r"^([a-f0-9]{8,40})\s*\|\s*([a-z]+)\s*$")


def api(url):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Accept": "application/vnd.github+json",
        "User-Agent": "internship-radar",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def main():
    repo = os.environ.get("GITHUB_REPOSITORY", "sandeep-136/internship-radar")
    statuses, history = {}, []
    try:
        issues = api("https://api.github.com/repos/%s/issues?state=all&per_page=100&sort=created&direction=asc" % repo)
    except Exception as exc:  # noqa: BLE001 - keep the previous file on failure
        print("issue sync skipped: %s" % str(exc)[:160])
        return
    for issue in issues:
        if "pull_request" in issue or not str(issue.get("title", "")).startswith("[status]"):
            continue
        for line in str(issue.get("body") or "").splitlines():
            match = LINE.match(line.strip())
            if not match:
                continue
            posting_id, status = match.group(1), match.group(2)
            if status not in VALID:
                continue
            statuses[posting_id] = status
            history.append({
                "id": posting_id,
                "status": status,
                "issue": issue.get("number"),
                "at": issue.get("created_at"),
            })
    payload = {
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "statuses": statuses,
        "history": history[-200:],
    }
    DATA.mkdir(exist_ok=True)
    (DATA / "status.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print("status entries: %d" % len(statuses))


if __name__ == "__main__":
    main()
