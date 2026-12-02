"""Count commits and lines of code authored by the profile owner across local clones.

Only source-code files count toward lines of code (data dumps, notebooks, lockfiles and
build output are excluded), so the number reflects code written rather than data committed.
"""
import subprocess
from pathlib import Path

CODE_EXT = {
    ".java", ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".html", ".css", ".scss",
    ".sql", ".sh", ".yml", ".yaml", ".toml", ".kts", ".gradle", ".xml", ".c", ".cpp", ".h",
    ".go", ".rs", ".kt", ".dockerfile",
}
SKIP_PARTS = {"node_modules", "dist", "build", "bin", "target", "__pycache__", ".venv", "venv"}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock"}


def counts_code(path: str) -> bool:
    p = Path(path)
    if p.name in SKIP_NAMES or any(part in SKIP_PARTS for part in p.parts):
        return False
    return p.suffix.lower() in CODE_EXT or p.name == "Dockerfile"


def repo_stats(repo_dir: Path, emails: set[str]) -> tuple[int, int, int]:
    """Return (commits, lines_added, lines_deleted) authored by any of `emails`."""
    out = subprocess.run(
        ["git", "-C", str(repo_dir), "log", "--no-merges", "--numstat", "--format=@@%ae"],
        capture_output=True, text=True, check=False,
    ).stdout
    commits = added = deleted = 0
    mine = False
    for line in out.splitlines():
        if line.startswith("@@"):
            mine = line[2:].strip().lower() in emails
            commits += mine
            continue
        if not mine or not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 3 or parts[0] == "-":          # binary file
            continue
        if counts_code(parts[2].split(" => ")[-1].rstrip("}")):
            added += int(parts[0])
            deleted += int(parts[1])
    return commits, added, deleted
