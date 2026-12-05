"""The name and version of the readable text, shared by the printer and the parser. Pure.

Kept apart so that the two never have to import each other (docs/technical/pipeline.md)."""

FORMAT = "rpg-story-text"
VERSION = 1
HEADER = f"#! {FORMAT} {VERSION}"
INDENT = "  "
BASE_WORD = "#! base"            # the optional second line: `#! base sha256:<64 hex digits>`
