"""Fail when the working tree differs from the commit (`make reproduce`, CI).

After the pipeline reruns, every regenerated file must match its committed bytes, and the
pipeline must not leave a new file that is neither committed nor ignored. This checks the
whole tree, not a list of paths, so a generated file added later is covered automatically.
"""

from __future__ import annotations

import subprocess
import sys

from runner.paths import REPO


def changed_files() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=all"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line for line in out.splitlines() if line.strip()]


def main() -> int:
    changed = changed_files()
    if changed:
        sys.stderr.write("the pipeline changed or added these files:\n")
        sys.stderr.write("".join(f"  {line}\n" for line in changed))
        sys.stderr.write("rerun make results, review the diff, and commit the outputs\n")
        return 1
    print("reproduce: every regenerated file matches the commit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
