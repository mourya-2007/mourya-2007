#!/usr/bin/env python3
"""Publish a content-versioned activity SVG and update the profile README."""
import hashlib
import pathlib
import re

IMAGE_REF = re.compile(r'src="art/crimson/(activity(?:-[0-9a-f]{16})?\.svg)"')
VERSIONED_NAME = re.compile(r"activity-[0-9a-f]{16}\.svg")


def publish(root: pathlib.Path) -> str:
    art_dir = root / "art" / "crimson"
    readme = root / "README.md"
    body = readme.read_text(encoding="utf-8")
    matches = list(IMAGE_REF.finditer(body))
    if len(matches) != 1:
        raise ValueError("Expected exactly one activity image in README.md")

    content = (art_dir / "activity.svg").read_bytes()
    digest = hashlib.sha256(content).hexdigest()[:16]
    name = f"activity-{digest}.svg"
    target = art_dir / name
    if target.exists():
        if target.read_bytes() != content:
            raise ValueError("Activity image version collision")
    else:
        target.write_bytes(content)

    previous_name = matches[0].group(1)
    updated = IMAGE_REF.sub(f'src="art/crimson/{name}"', body, count=1)
    if updated != body:
        readme.write_text(updated, encoding="utf-8")

    # Keep the current and immediately previous versions, so a temporarily
    # cached README still has a working image. Never delete other artwork.
    if previous_name != name:
        for path in art_dir.iterdir():
            if VERSIONED_NAME.fullmatch(path.name) and path.name not in {name, previous_name}:
                path.unlink()

    return name


if __name__ == "__main__":
    print("Published " + publish(pathlib.Path(__file__).resolve().parents[1]))
