"""Bundle the renewal model and aggregate experiment results into one local HTML file."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def render():
    page = (ROOT / "template.html").read_text(encoding="utf-8")
    engine = (ROOT / "renewals" / "engine.js").read_text(encoding="utf-8")
    results = json.loads((ROOT / "offers" / "results.json").read_text(encoding="utf-8"))
    if results.get("synthetic") is not True:
        raise ValueError("The dashboard accepts only the synthetic demonstration.")

    data = json.dumps(results, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    for marker, replacement in (("/*__ENGINE__*/", engine), ("/*__EXPERIMENT__*/null", data)):
        if page.count(marker) != 1:
            raise ValueError(f"Expected one template marker {marker!r}.")
        page = page.replace(marker, replacement)
    return page.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare without writing.")
    check = parser.parse_args().check
    path = ROOT / "index.html"
    output = render()
    if check:
        if not path.is_file() or path.read_bytes() != output:
            raise SystemExit("Dashboard differs from its sources. Rebuild with python build.py.")
        print("Dashboard matches its sources byte for byte.")
    else:
        path.write_bytes(output)
        print("Built index.html.")


if __name__ == "__main__":
    main()
