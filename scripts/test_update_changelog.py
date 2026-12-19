import unittest

from update_changelog import UNRELEASED, add_release

REPO = "https://github.com/Swiss-Budo-Event-Organisation/SwissRef"

CHANGELOG = f"""# Changelog

Intro.

{UNRELEASED}

### Fixed

- Written by hand.

## [0.6.0] - 2026-12-17

### Added

- Something.

[Unreleased]: {REPO}/compare/v0.6.0...HEAD
[0.6.0]: {REPO}/releases/tag/v0.6.0
"""

SECTION = """## [0.7.0] - 2026-12-19

### Added

- A new thing.
"""


class AddReleaseTest(unittest.TestCase):
    def test_section_goes_below_an_empty_unreleased_heading(self):
        result = add_release(CHANGELOG, SECTION, "v0.7.0", "v0.6.0")
        self.assertIn(
            f"{UNRELEASED}\n\n## [0.7.0] - 2026-12-19\n\n### Added\n\n- A new thing.\n\n## [0.6.0]",
            result,
        )
        self.assertNotIn("Written by hand", result)
        self.assertTrue(result.startswith("# Changelog\n\nIntro.\n\n"))

    def test_links_follow_the_new_version(self):
        result = add_release(CHANGELOG, SECTION, "v0.7.0", "v0.6.0")
        self.assertTrue(
            result.endswith(
                f"[Unreleased]: {REPO}/compare/v0.7.0...HEAD\n"
                f"[0.7.0]: {REPO}/compare/v0.6.0...v0.7.0\n"
                f"[0.6.0]: {REPO}/releases/tag/v0.6.0\n"
            ),
            result,
        )
        self.assertEqual(result.count("[Unreleased]:"), 1)

    def test_first_release_links_to_its_tag(self):
        changelog = f"# Changelog\n\n{UNRELEASED}\n"
        result = add_release(changelog, SECTION, "v0.1.0", None)
        self.assertIn(f"[0.1.0]: {REPO}/releases/tag/v0.1.0", result)

    def test_missing_unreleased_heading_is_an_error(self):
        with self.assertRaises(ValueError):
            add_release("# Changelog\n", SECTION, "v0.7.0", "v0.6.0")


if __name__ == "__main__":
    unittest.main()
