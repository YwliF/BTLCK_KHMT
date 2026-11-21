import argparse
import os
import shutil
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Elsevier CAS manuscript")
    parser.add_argument("--tex-inputs", type=Path, action="append", default=[],
                        help="directory with Elsevier CAS or other local TeX files (repeatable)")
    parser.add_argument("--miktex", action="store_true", help="disable MiKTeX on-demand package installation")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    report = root / "report"
    output = root / "output/pdf/sgp-report.pdf"
    if not (report / "generated/counts.tex").is_file():
        parser.error("run python -m sgp analyze before building the report")

    env = os.environ.copy()
    if args.tex_inputs:
        env["TEXINPUTS"] = os.pathsep.join([*(str(path.resolve()) for path in args.tex_inputs),
                                          env.get("TEXINPUTS", "")])
    command = ["pdflatex", "-halt-on-error", "-interaction=nonstopmode", "-file-line-error"]
    if args.miktex:
        command.append("--disable-installer")
    command.append("main.tex")
    try:
        for invocation in (command, ["bibtex", "main"], command, command):
            subprocess.run(invocation, cwd=report, env=env, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Report build failed: {error}\n")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(report / "main.pdf", output)
    print(output)


if __name__ == "__main__":
    main()
