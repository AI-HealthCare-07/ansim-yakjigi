"""시험 전에 코드와 정답·채점 기준의 해시를 남긴다. 실행: uv run python scripts/persona_test_1226/freeze.py"""
import hashlib
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/persona_test_1226/frozen_before_run.txt"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    if OUT.exists():
        raise SystemExit("이미 고정했습니다. 첫 결과를 지키기 위해 다시 고정하지 않습니다.")
    code = hashlib.sha256()
    for p in sorted(q for q in (ROOT / "app").rglob("*") if q.is_file() and "__pycache__" not in q.parts):
        code.update(f"{p.relative_to(ROOT)} {sha(p)}\n".encode())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    files = [*sorted((ROOT / "scripts/persona_test_1226").glob("*.py")), ROOT / "data/persona_test_1226/cases.json", ROOT / "data/persona_test_1226/draw.json"]
    lines = [datetime.now().isoformat(timespec="seconds"), f"커밋 {head}", f"코드 {code.hexdigest()[:16]}", *[f"{sha(f)}  {f.relative_to(ROOT)}" for f in files]]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:3]))


if __name__ == "__main__":
    main()
