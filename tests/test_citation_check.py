from deep_research.citation_check.core import _report_references_and_uses


def test_body_heading_and_nested_list_citations_exclude_contents_and_code():
    references, uses = _report_references_and_uses(
        """# Contents
### Outline [90]

# Findings
## Heading [1]
- Parent list item
    - Nested list citation [2]
    [3] Indented code

`[4]` and fenced code:
```markdown
[5]
```

## 2. References
[6] Listed reference
"""
    )

    assert [use.key for use in uses] == ["1", "2"]
    assert [use.citation for use in uses] == ["[1]", "[2]"]
    assert [reference.key for reference in references] == ["6"]


def test_setext_reference_heading_is_excluded_from_body_uses():
    references, uses = _report_references_and_uses(
        """# Findings
An ordinary heading [1]
-----------------------
Body citation [2].

3. References
=============
[3] Listed reference
"""
    )

    assert [use.key for use in uses] == ["1", "2"]
    assert [reference.key for reference in references] == ["3"]
