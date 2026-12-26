"""Check the current repository locally before publication. Never push."""

import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Only the reviewed README examples may bypass text decoding.
EXAMPLES = {
    "docs/examples/automation-morning.jpg": "1f56e4fa9dad8e06bc707ef733c65e81e15211b55fbd6c475f2e97a74c5a667b",
    "docs/examples/shortcut-morning.jpg": "ebb0a40762957988d67dae6bd79c3f40c0fdb3fa86cdb9225e095da9ed02c95f",
    "docs/examples/dune.jpg": "805ecdefbb17115808d951a9db3883ef55ccfb3721d6c6364464549dd1426d13",
    "docs/examples/skyscraper.jpg": "244bfc0d16b33a9e5ae77353cf98e91c153e6ee6a6b9effc1086df14a3c4a276",
    "docs/examples/translucent.jpg": "08d9d89ad29446404722e2d2d895fb635fd8f6412bc1f2af2d79126d489e8deb",
}
ALLOW = re.compile(
    r"(?:\.gitignore|\.github/workflows/pages\.yml|LICENSE|src/lexiscape/py\.typed|README\.md|pyproject\.toml|catalog\.json|"
    r"docs/(?:experiments/)?[\w-]+\.md|scripts/[\w-]+\.(?:py|html)|(?:tests|src/lexiscape)/\w+\.py|"
    r"fonts/editorial/cormorantgaramond(?:\.ttf|-OFL\.txt)|"
    r"(?:data/(?:cache|raw/(?:ecdict|unsplash))|fonts|tests/fixtures|output)/\.gitkeep)"
)
PRIVATE = re.compile(
    rb"(?:sk-[\w.-]{15,}|ws-[a-z0-9]{10,}|/(?:home|Users)/[^/\s]+/|"
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})"
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def check():
    if git("status", "--porcelain"):
        raise SystemExit("Review working tree changes before checking publication.")
    if git("ls-files", "-ci", "--exclude-standard"):
        raise SystemExit(
            "Ignored files are tracked. Review git ls-files -ci --exclude-standard."
        )
    emails = git("log", "--all", "--format=%ae%n%ce").splitlines()
    if any(
        not email.lower().endswith(b"@users.noreply.github.com") for email in emails
    ):
        raise SystemExit("Review author and committer emails in reachable history.")
    paths = git("ls-tree", "-r", "--name-only", "-z", "HEAD").decode().split("\0")[:-1]
    for name in paths:
        if name in EXAMPLES:
            if (
                hashlib.sha256(git("show", "HEAD:" + name)).hexdigest()
                != EXAMPLES[name]
            ):
                raise SystemExit(f"Review changed example image: {name}")
            continue
        if not ALLOW.fullmatch(name):
            raise SystemExit(f"Review unexpected path: {name}")
        blob = git("show", "HEAD:" + name)
        if name.endswith(".ttf"):
            if not blob.startswith(b"\x00\x01\x00\x00"):
                raise SystemExit("Unexpected font format")
        else:
            blob.decode("utf8")
            if PRIVATE.search(blob):
                raise SystemExit(f"Review private identifier in {name}")
    subprocess.run(
        [
            "gitleaks",
            "git",
            "--redact=100",
            "--no-banner",
            "--log-opts=--all --full-history",
            ".",
        ],
        cwd=ROOT,
        check=True,
    )
    print(
        f"Checked {len(paths)} tracked files and reachable Git history. Nothing pushed."
    )


if __name__ == "__main__":
    check()
