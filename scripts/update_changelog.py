"""Add the section of a release to CHANGELOG.md.

Called by semantic-release (.releaserc.json) before it commits the file:

    python3 scripts/update_changelog.py <section file> <new tag> <previous tag>

The section file holds the notes git-cliff wrote for the release (the
"## [x.y.z] - date" heading and the groups of Keep a Changelog). The section
goes below an empty "## [Unreleased]" heading, and the compare links at the end
of the file follow: Unreleased compares the new tag with HEAD, the new version
the previous tag with the new one. Older sections are left as they are.
"""

import re
import sys
from pathlib import Path

REPOSITORY = "https://github.com/Swiss-Budo-Event-Organisation/SwissRef"
UNRELEASED = "## [Unreleased]"


def add_release(
    changelog: str, section: str, tag: str, previous_tag: str | None
) -> str:
    """Return the changelog with the section of the release added."""
    version = tag.removeprefix("v")
    head, separator, rest = changelog.partition(UNRELEASED)
    if not separator:
        raise ValueError(f"CHANGELOG.md has no {UNRELEASED!r} heading")
    # The old Unreleased section runs up to the next version heading. The
    # entries are written from the commits now, so it is replaced.
    match = re.search(r"^## \[", rest, flags=re.MULTILINE)
    older = rest[match.start() :] if match else ""
    links_at = re.search(r"^\[[^\]]+\]: \S+$", older, flags=re.MULTILINE)
    if links_at:
        body, links = older[: links_at.start()], older[links_at.start() :]
    else:
        body, links = older, ""
    # Drop the link of Unreleased; the other links stay.
    links = re.sub(r"^\[Unreleased\]: .*\n?", "", links, flags=re.MULTILINE)
    new_links = [f"[Unreleased]: {REPOSITORY}/compare/{tag}...HEAD"]
    if previous_tag:
        new_links.append(f"[{version}]: {REPOSITORY}/compare/{previous_tag}...{tag}")
    else:
        new_links.append(f"[{version}]: {REPOSITORY}/releases/tag/{tag}")
    return f"{head}{UNRELEASED}\n\n{section.strip()}\n\n{body}{chr(10).join(new_links)}\n{links}"


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__, file=sys.stderr)
        return 2
    section_file, tag = argv[1], argv[2]
    previous_tag = argv[3] if len(argv) == 4 and argv[3] else None
    path = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    section = Path(section_file).read_text(encoding="utf-8")
    path.write_text(
        add_release(path.read_text(encoding="utf-8"), section, tag, previous_tag),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
