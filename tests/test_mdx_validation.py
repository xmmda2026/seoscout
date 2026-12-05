import unittest

from seoscout.core.mdx import validate_mdx_article


def article_with(metadata: str) -> str:
    return f"""export const metadata = {{
{metadata}
}};

This article body is deliberately longer than the validator minimum. It represents
an otherwise valid generated article, so the test isolates metadata validation.
It includes enough natural prose to exceed two hundred characters without relying
on the production validator to calculate its expected result or shape.
"""


class MdxMetadataValidationTests(unittest.TestCase):
    def test_rejects_a_homoglyph_in_required_title_key(self):
        """A Unicode lookalike key must not silently omit the required title."""
        content = article_with('  titlе: "Broken title",\n  description: "Description",\n  category: "guide",\n  date: "2026-12-05",')

        valid, error = validate_mdx_article(content, minimum_length=200)

        self.assertFalse(valid)
        self.assertIn("ASCII", error)

    def test_rejects_missing_required_metadata_fields(self):
        """Saving an article without a required metadata field would break consumers."""
        content = article_with('  title: "Valid title",\n  description: "Description",\n  category: "guide",')

        valid, error = validate_mdx_article(content, minimum_length=200)

        self.assertFalse(valid)
        self.assertIn("date", error)

    def test_accepts_complete_ascii_metadata(self):
        """A complete normal metadata block remains eligible for generation output."""
        content = article_with('  title: "Valid title",\n  description: "Description",\n  category: "guide",\n  date: "2026-12-05",')

        valid, error = validate_mdx_article(content, minimum_length=200)

        self.assertTrue(valid)
        self.assertEqual("", error)
