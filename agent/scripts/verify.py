#!/usr/bin/env python
"""Usage (repo root, virtualenv active): python scripts/verify.py --phase N"""
import argparse, hashlib, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
APPS = ["identity", "provision", "participate", "orchestrate", "audit"]
MANUAL = {"P6.5"}  # blocked; phase 7 is checked by hand

def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", type=int, required=True, choices=range(8))
    phase = parser.parse_args().phase
    problems = []

    for line in (ROOT / "scripts/verification.sha256").read_text().split("\n"):
        if line:
            expected, name = line.split()
            if not (ROOT / name).exists() or digest(ROOT / name) != expected:
                problems.append(f"protected file changed: {name}")

    tests = [p for app in APPS for p in (ROOT / app).glob("test*/**/*.py")]
    tests += [p for app in APPS for p in (ROOT / app).glob("tests.py")]
    for path in tests:
        if re.search(r"skip(Test|If|Unless)?\(|expectedFailure", path.read_text(encoding="utf-8")):
            problems.append(f"skipped test in {path.relative_to(ROOT)}")

    # Every task from phase 1 up to this one needs tests named test_pN_M*.py
    for n in range(1, min(phase, 6) + 1):
        doc = (ROOT / f"phases/phase-{n}.md").read_text(encoding="utf-8")
        for task in re.findall(r"^## (P\d\.\d+)", doc, re.M):
            prefix = "test_" + task.lower().replace(".", "_")
            if task not in MANUAL and not any(re.match(prefix + r"(_|\.py)", p.name) for p in tests):
                problems.append(f"no tests for {task} ({prefix}_*.py)")

    labels = ["verification"] + [a for a in APPS if (ROOT / a).is_dir()]
    for args in (["check"], ["makemigrations", "--check", "--dry-run"], ["test", *labels]):
        print("\n$ manage.py " + " ".join(args), flush=True)
        if subprocess.run([sys.executable, "manage.py", *args], cwd=ROOT).returncode:
            problems.append("failed: " + args[0])

    print("\n" + ("\n".join("FAIL " + p for p in problems) or f"PHASE {phase} AUTOMATED CHECKS PASS"))
    sys.exit(1 if problems else 0)

if __name__ == "__main__":
    main()
