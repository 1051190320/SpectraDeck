"""Set desktop and device application versions from the repository VERSION file."""
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = (root / "VERSION").read_text().strip()
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
    raise SystemExit("VERSION must be major.minor.patch")
parts = [int(part) for part in version.split(".")]
if any(part > 65535 for part in parts):
    raise SystemExit("Windows version components must be <= 65535")
changes = []
for relative, key in (("host/build_info.py", "MONITOR_VERSION"),
                      ("port-cyd28/src/esp32-s3/config.py", "FIRMWARE_VERSION"),
                      ("port-nicemcu-s3/src/config.py", "FIRMWARE_VERSION")):
    path = root / relative
    text, count = re.subn(r'^' + key + r' = "[^"\r\n]*"', key + ' = "' + version + '"', path.read_text(encoding="utf-8"), flags=re.M)
    if count != 1:
        raise SystemExit("Version field missing or ambiguous: " + relative)
    changes.append((path, text))
path = root / "host/windows_version_info.txt"
text = path.read_text(encoding="utf-8")
for name in ("filevers", "prodvers"):
    text, count = re.subn(name + r"=\([^)]*\)", name + "=" + str(tuple(parts + [0])), text)
    if count != 1:
        raise SystemExit("Windows version field missing: " + name)
for name in ("FileVersion", "ProductVersion"):
    text, count = re.subn(r'StringStruct\("' + name + r'", "[^"\r\n]*"\)', 'StringStruct("' + name + '", "' + version + '.0")', text)
    if count != 1:
        raise SystemExit("Windows string version missing: " + name)
changes.append((path, text))
for path, text in changes:
    path.write_text(text, encoding="utf-8")
print("SpectraDeck version: " + version)
