"""Run the companion demonstrations and validate their documented outputs."""
from pathlib import Path
import json
import subprocess
import sys

root=Path(__file__).resolve().parent / "examples"
for meta_path in sorted(root.glob("*.json")):
    stem=meta_path.stem
    meta=json.loads(meta_path.read_text(encoding="utf-8"))
    expected=meta["expected_output"]
    if isinstance(expected,list):
        expected="\n".join(expected)
    result=subprocess.run([sys.executable,stem+".py"],cwd=root,
                          check=True,capture_output=True,text=True)
    if result.stdout.strip()!=expected.strip():
        raise AssertionError(f"{stem}: documented output differs\n{result.stdout}")
    subprocess.run([sys.executable,"-m","unittest","-v","test_"+stem],cwd=root,check=True)
    print(f"{stem}: verified demonstration output and tests",flush=True)
