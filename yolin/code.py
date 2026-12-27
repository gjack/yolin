"""Get code ready to show: pick the lines, and find what each word is for its color."""

import re
from pathlib import Path

from pygments.lexers import get_lexer_by_name, get_lexer_for_filename
from pygments.lexers.special import TextLexer
from pygments.token import Token
from pygments.util import ClassNotFound

from yolin import YolinError

WIDEST = 100  # characters that still fit at a readable size
LONGEST = 300  # lines
TAB = 4

# The first match wins. Anything else stays the color of plain text.
KINDS = (
    (Token.Comment, "comment"),
    (Token.Literal.String, "string"),
    (Token.Literal.Number, "number"),
    (Token.Keyword.Constant, "number"),
    (Token.Keyword.Type, "type"),
    (Token.Keyword, "keyword"),
    (Token.Operator.Word, "keyword"),
    (Token.Name.Function, "function"),
    (Token.Name.Decorator, "function"),
    (Token.Name.Class, "type"),
    (Token.Name.Builtin, "type"),
    (Token.Name.Tag, "keyword"),
    (Token.Name.Attribute, "function"),
)


def line_range(text: str) -> tuple[int, int]:
    """Read "4" or "4-9" as the first and last line."""
    match = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", text)
    first, last = (int(match[1]), int(match[2] or match[1])) if match else (0, 0)
    if not 1 <= first <= last:
        raise ValueError(f"'{text}' isn't a line or a range of lines, such as 4 or 4-9")
    return first, last


def find_lexer(language: str | None, name: str | None):
    try:
        if language:
            return get_lexer_by_name(language, stripnl=False)
        if name:
            return get_lexer_for_filename(name, stripnl=False)
    except ClassNotFound:
        if language:
            raise YolinError(f"Don't know the language '{language}'. Leave it out for plain text.") from None
    return TextLexer(stripnl=False)


def tokens(text: str, lexer) -> list[list[list[str]]]:
    """Split code into lines of [kind, text] pieces."""
    lines = [[]]
    for token, value in lexer.get_tokens(text):
        kind = next((kind for parent, kind in KINDS if token in parent), "")
        for n, part in enumerate(value.split("\n")):
            if n:
                lines.append([])
            if part:
                lines[-1].append([kind, part])
    return lines[:text.count("\n") + 1]


def read(project: Path, name: str) -> str:
    path = (project / name).resolve()
    if not path.is_relative_to(project / "inputs"):
        raise YolinError(f"'{name}' must be inside the project's inputs folder")
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise YolinError(f"Can't find '{name}' in {project}") from None
    except (UnicodeDecodeError, IsADirectoryError):
        raise YolinError(f"'{name}' isn't a text file") from None


def prepare(project: Path, props: dict, _blur: dict | None = None) -> dict:
    """Replace a code scene's text or file with colored lines for the page."""
    source = props["code"] if props["file"] is None else read(project, props["file"])
    text = source.expandtabs(TAB).replace("\r\n", "\n").rstrip()
    if not text:
        raise YolinError("A code scene has no code in it")
    # Color the whole text first, since a range can start inside a comment or string.
    lines = tokens(text, find_lexer(props["language"], props["file"] or props["title"]))
    first, last = line_range(props["lines"]) if props["lines"] else (1, len(lines))
    if last > len(lines):
        raise YolinError(f"The code has {len(lines)} lines, so it can't show lines {props['lines']}")
    if last - first >= LONGEST:
        raise YolinError(f"A code scene can show up to {LONGEST} lines. Choose some with 'lines'.")
    shown = lines[first - 1:last]
    for number, line in enumerate(shown, first):
        width = sum(len(part) for _, part in line)
        if width > WIDEST:
            raise YolinError(f"Line {number} of the code has {width} characters. "
                             f"Break it up to fit {WIDEST}, so it's big enough to read.")
    steps = []
    for step in props["steps"]:
        start, end = line_range(step["lines"])
        if start < first or end > last:
            raise YolinError(f"Can't highlight lines {step['lines']}: the scene shows {first}-{last}")
        steps.append({"from": start - first, "to": end - first, "note": step["note"]})
    title = props["title"] or (Path(props["file"]).name if props["file"] else None)
    return {"heading": props["heading"], "title": title, "first": first, "lines": shown,
            "steps": steps, "typing": props["typing"]}
