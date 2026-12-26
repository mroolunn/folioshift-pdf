"""Run hidden Windows release checks on one or more FolioShift PDF executables.

    python release_checks.py "dist/FolioShift PDF/FolioShift PDF.exe" "C:/.../FolioShift PDF.exe"

Run from the build Python environment. No user documents or installed app data
are needed. The search fixture is sent directly to the executable over stdin.
"""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pymupdf as pdf

_NEEDLE = "FolioNeedle"
_MARKER = b"FOLIO_RESULTS:"


def search_fixture():
    """Return a 60-page PDF and a point inside each expected, rotated match."""
    points = []
    with pdf.open() as doc:
        for index in range(60):
            page = doc.new_page(width=420, height=595)
            page.insert_text((32, 48), f"Release check, page {index + 1}")
            x, y = 50 + index, 90 + 5 * index
            page.insert_text((x, y), _NEEDLE, fontsize=14)
            page.set_rotation(90 * (index % 4))
            points.append(tuple(pdf.Point(x + 4, y - 4) * page.rotation_matrix))
        return doc.tobytes(), points


def child_environment():
    # A bootloader inherited from another bundled build must not cause this
    # executable to reuse the parent's temporary directory or shared libraries.
    blocked = {
        "_MEIPASS2",
        "PYTHONHOME",
        "PYTHONPATH",
        "PYTHONOPTIMIZE",
        "QT_PLUGIN_PATH",
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        "QML2_IMPORT_PATH",
    }
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() not in blocked
        and not key.upper().startswith(("_PYI_", "PYINSTALLER_"))
    }
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def invoke(exe, flag, timeout, payload=b""):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    try:
        result = subprocess.run(
            [str(exe), flag],
            cwd=exe.parent,
            env=child_environment(),
            input=payload,
            capture_output=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=startup,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{flag} exceeded {timeout} seconds") from error
    if result.returncode:
        detail = result.stderr[-1500:].decode("utf-8", "replace").strip()
        raise RuntimeError(
            f"{flag} exited with code {result.returncode}. {detail}".strip()
        )
    return result.stdout


def verify_worker(exe, timeout, data, term, points):
    payload = json.dumps(term).encode() + b"\n" + data
    output = invoke(exe, "--find-worker", timeout, payload)
    _, marker, value = output.rpartition(_MARKER)
    if not marker:
        raise RuntimeError("--find-worker returned no result marker")
    try:
        hits = json.loads(value)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeError("--find-worker returned malformed JSON") from error
    if not isinstance(hits, list) or len(hits) != len(points):
        raise RuntimeError(f"--find-worker expected {len(points)} matches for {term!r}")
    for page, (hit, (x, y)) in enumerate(zip(hits, points)):
        if not isinstance(hit, list) or len(hit) != 2 or hit[0] != page:
            raise RuntimeError(f"Unexpected search result on page {page + 1}")
        rect = hit[1]
        if (
            not isinstance(rect, list)
            or len(rect) != 4
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in rect)
            or not (rect[0] < x < rect[2] and rect[1] < y < rect[3])
        ):
            raise RuntimeError(f"Incorrect search position on page {page + 1}")


def main():
    parser = argparse.ArgumentParser(description="Verify FolioShift Windows releases.")
    parser.add_argument("executables", nargs="+", type=Path, metavar="EXE")
    parser.add_argument(
        "--timeout", type=int, default=60, help="Seconds per child process"
    )
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Run release checks on Windows.")
    if not 1 <= args.timeout <= 600:
        parser.error("--timeout must be between 1 and 600 seconds")

    data, points = search_fixture()
    failed = 0
    for path in args.executables:
        print(f"Checking {path}", flush=True)
        try:
            exe = path.resolve(strict=True)
            if not exe.is_file() or exe.suffix.lower() != ".exe":
                raise ValueError("Expected an executable file ending in .exe")
            invoke(exe, "--self-test", args.timeout)
            print("  PASS  --self-test", flush=True)
            verify_worker(exe, args.timeout, data, _NEEDLE, points)
            print(
                "  PASS  --find-worker  60 matches, including rotated pages", flush=True
            )
            verify_worker(exe, args.timeout, data, "MissingTerm", [])
            print("  PASS  --find-worker  no matches", flush=True)
        except (OSError, RuntimeError, ValueError) as error:
            print(f"  FAIL  {path}  {error}", file=sys.stderr, flush=True)
            failed += 1
    print(
        f"Verified {len(args.executables) - failed} of {len(args.executables)} executables."
    )
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
