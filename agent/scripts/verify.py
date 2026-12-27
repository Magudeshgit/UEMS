#!/usr/bin/env python
"""Usage (repo root, virtualenv active): python scripts/verify.py --phase N"""
import argparse, hashlib, os, pathlib, re, subprocess, sys

AGENT = pathlib.Path(__file__).resolve().parent.parent
ROOT = AGENT.parent
APPS = ["identity", "provision", "participate", "orchestrate", "audit"]
MANUAL = {"P6.5", "P7.1", "P7.2", "P7.3", "P7.4", "P7.5", "P7.6", "P8.1", "P8.3", "P9.1", "P9.3", "P10.5"}  # blocked; phase 7 is checked by hand

def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", type=int, required=True, choices=range(13))
    phase = parser.parse_args().phase
    problems = []

    for line in (AGENT / "scripts/verification.sha256").read_text().split("\n"):
        if line:
            expected, name = line.split()
            if not (AGENT / name).exists() or digest(AGENT / name) != expected:
                problems.append(f"protected file changed: {name}")

    tests = [p for app in APPS for p in (ROOT / app).glob("test*/**/*.py")]
    tests += [p for app in APPS for p in (ROOT / app).glob("tests.py")]
    for path in tests:
        if re.search(r"skip(Test|If|Unless)?\(|expectedFailure", path.read_text(encoding="utf-8")):
            problems.append(f"skipped test in {path.relative_to(ROOT)}")

    # Every task from phase 1 up to this one needs tests named test_pN_M*.py
    for n in range(1, min(phase, 10) + 1):
        doc = (AGENT / f"phases/phase-{n}.md").read_text(encoding="utf-8")
        for task in re.findall(r"^## (P\d+\.\d+)", doc, re.M):
            prefix = "test_" + task.lower().replace(".", "_")
            if n != 7 and task not in MANUAL and not any(re.match(prefix + r"(_|\.py)", p.name) for p in tests):
                problems.append(f"no tests for {task} ({prefix}_*.py)")

    labels = ["verification"] + [a for a in APPS if (ROOT / a).is_dir()]
    for args in (["check"], ["makemigrations", "--check", "--dry-run"], ["test", *labels, "--noinput"]):
        print("\n$ manage.py " + " ".join(args), flush=True)
        if subprocess.run(env={**os.environ, "PYTHONPATH": str(AGENT)}, args=[sys.executable, "manage.py", *args], cwd=ROOT).returncode:
            problems.append("failed: " + args[0])

    print("\n" + ("\n".join("FAIL " + p for p in problems) or f"PHASE {phase} AUTOMATED CHECKS PASS"))
    sys.exit(1 if problems else 0)

if __name__ == "__main__":
    main()
