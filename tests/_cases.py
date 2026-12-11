"""Output format shared by the case files: one "ok|bad<TAB>name" line per case, which
tests/run.sh turns into PASS/FAIL."""


def emit(name: str, passed: bool) -> None:
    print(("ok" if passed else "bad") + "\t" + name)


def expect(out: str, rule) -> bool:
    """A checker's output meets the expectation: no violations when rule is None, else rule fires."""
    return " 0 violations" in out if rule is None else f"FAIL {rule}" in out
