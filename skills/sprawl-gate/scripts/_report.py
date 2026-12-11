"""One finding format for every check script: FAIL lines, JSON, exit code."""
from __future__ import annotations

import json


class Findings(list):
    def add(self, rule: str, msg: str) -> None:
        self.append({"rule": rule, "msg": msg})


def emit(findings: Findings, summary: str, as_json: bool, **info) -> int:
    if as_json:
        print(json.dumps({"ok": not findings, "errors": findings, **info}, ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print(f"FAIL {f['rule']} {f['msg']}")
        print(summary)
    return 1 if findings else 0
