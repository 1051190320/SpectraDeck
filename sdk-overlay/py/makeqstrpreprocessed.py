"""
Generate qstrdefs.preprocessed.h without cat/sed shell pipelines.

Windows' cmd.exe mangles the quoting used by the original pipeline, so this
helper does the same three steps in a portable way: quote Q() lines, run the
C preprocessor on stdin, then strip the quotes again.
"""

import subprocess
import sys


def main():
    compiler, cflags_file, output = sys.argv[1], sys.argv[2], sys.argv[3]
    inputs = sys.argv[4:]

    lines = []
    for path in inputs:
        with open(path, "r", encoding="utf-8") as source:
            for line in source:
                line = line.rstrip("\n")
                if line.startswith("Q("):
                    line = '"%s"' % line
                lines.append(line)

    payload = ("\n".join(lines) + "\n").encode("utf-8")
    completed = subprocess.run(
        [compiler, "-E", "@" + cflags_file, "-"],
        input=payload,
        stdout=subprocess.PIPE,
        check=True,
    )

    output_lines = []
    for line in completed.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith('"Q(') and line.endswith('"'):
            line = line[1:-1]
        output_lines.append(line)

    with open(output, "w", encoding="utf-8", newline="\n") as target:
        target.write("\n".join(output_lines) + "\n")


if __name__ == "__main__":
    main()
