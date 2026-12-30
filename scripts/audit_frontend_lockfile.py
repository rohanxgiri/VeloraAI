"""Check every package in frontend/pnpm-lock.yaml against the public OSV database.

Usage: python -I scripts/audit_frontend_lockfile.py frontend/pnpm-lock.yaml OUTPUT.json
Only package names and versions are sent to https://api.osv.dev. Nothing is installed.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

ENTRY = re.compile(r"^  '?(?P<name>@?[^@'\s]+)@(?P<version>[^('\s:]+)[^:]*'?:\s*$")


def packages(lockfile: Path) -> list[tuple[str, str]]:
    found, section = set(), None
    for line in lockfile.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(" "):
            section = line.rstrip(":")
            continue
        if section == "packages" and (m := ENTRY.match(line)):
            found.add((m.group("name"), m.group("version")))
    return sorted(found)


def query(items: list[tuple[str, str]]) -> list[dict]:
    results = []
    for start in range(0, len(items), 500):
        chunk = items[start:start + 500]
        body = json.dumps({"queries": [{"package": {"ecosystem": "npm", "name": n}, "version": v} for n, v in chunk]})
        request = urllib.request.Request("https://api.osv.dev/v1/querybatch", data=body.encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "dependency-audit"})
        with urllib.request.urlopen(request, timeout=60) as response:
            batch = json.load(response)["results"]
        for (name, version), result in zip(chunk, batch, strict=True):
            ids = [v["id"] for v in result.get("vulns", [])]
            if ids:
                results.append({"name": name, "version": version, "advisories": ids})
    return results


def main(lockfile: str, output: str) -> None:
    items = packages(Path(lockfile))
    findings = query(items)
    report = {"lockfile": lockfile, "packages": len(items), "vulnerable": findings}
    Path(output).write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    print(f"{len(items)} packages, {len(findings)} with advisories")
    for item in findings:
        print(item["name"], item["version"], ", ".join(item["advisories"]))


if __name__ == "__main__":
    main(*sys.argv[1:3])
