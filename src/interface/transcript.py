"""Styled terminal transcript with scrolling by screen row."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import zip_longest

from markdown_it import MarkdownIt
from prompt_toolkit.layout.controls import UIContent, UIControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.utils import get_cwidth


MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
INLINE_STYLES = {"em": "italic", "strong": "bold", "s": "strike", "link": "class:link"}


def clean(text):
    return "".join(c if c.isprintable() or c in "\n\t" else "�" for c in text)


def inline_fragments(tokens, block_style):
    styles = [block_style]
    for token in tokens:
        kind = token.type
        if kind.removesuffix("_open") in INLINE_STYLES and kind.endswith("_open"):
            styles.append(INLINE_STYLES[kind.removesuffix("_open")])
        elif kind.removesuffix("_close") in INLINE_STYLES and kind.endswith("_close"):
            styles.pop()
        elif kind == "code_inline":
            yield " ".join([*styles, "class:inline-code"]), token.content
        elif kind in {"softbreak", "hardbreak"}:
            yield "", "\n"
        elif kind in {"text", "image"}:
            yield " ".join(styles), token.content


def table_fragments(tokens, width):
    rows = []
    alignments = []
    for token in tokens:
        kind = token.type
        if kind == "table_close":
            break
        if kind == "tr_open":
            rows.append([])
        elif kind in {"th_open", "td_open"}:
            rows[-1].append([])
            if kind == "th_open":
                alignments.append((token.attrGet("style") or "").partition(":")[2].strip())
        elif kind == "inline":
            style = "class:table-header" if len(rows) == 1 else ""
            rows[-1][-1].extend(inline_fragments(token.children or [], style))

    columns = len(alignments)
    if not columns:
        return
    available = width - (3 * columns + 1)
    if available < 2 * columns:
        # A very narrow viewport can still show every value with its label.
        for row in rows[1:] or rows:
            for header, cell in zip(rows[0], row):
                if row is not rows[0]:
                    yield from header
                    yield "class:muted", ": "
                yield from cell
                yield "", "\n"
            yield "", "\n"
        return

    def cell_width(cell):
        return max(2, max(map(get_cwidth, "".join(text for _, text in cell).split("\n"))))

    natural = [max(cell_width(row[column]) for row in rows) for column in range(columns)]
    low, high = 2, max(natural)
    while low < high:
        limit = (low + high + 1) // 2
        if sum(min(value, limit) for value in natural) <= available:
            low = limit
        else:
            high = limit - 1
    sizes = [min(value, low) for value in natural]
    remaining = available - sum(sizes)
    for column, value in enumerate(natural):
        if value > sizes[column] and remaining:
            sizes[column] += 1
            remaining -= 1

    def border(left, middle, right):
        return "class:table-rule", left + middle.join("─" * (size + 2) for size in sizes) + right + "\n"

    yield border("┌", "┬", "┐")
    for index, row in enumerate(rows):
        wrapped = [wrap_fragments(cell, size) for cell, size in zip(row, sizes)]
        for line in zip_longest(*wrapped, fillvalue=[]):
            yield "class:table-rule", "│"
            for cell, size, alignment in zip(line, sizes, alignments):
                padding = size - sum(get_cwidth(text) for _, text in cell)
                left = padding if alignment == "right" else padding // 2 if alignment == "center" else 0
                yield "", " " * (left + 1)
                yield from cell
                yield "", " " * (padding - left + 1)
                yield "class:table-rule", "│"
            yield "", "\n"
        if index == 0 and len(rows) > 1:
            yield border("├", "┼", "┤")
    yield border("└", "┴", "┘")
    yield "", "\n"


def markdown_fragments(text, width):
    heading = False
    quotes = 0
    lists = []
    item_marker = ""
    tokens = iter(MARKDOWN.parse(text))
    for token in tokens:
        kind = token.type
        if kind == "inline":
            prefix = "│ " * quotes + item_marker
            if prefix:
                yield "class:muted", prefix
            item_marker = ""
            yield from inline_fragments(token.children or [], "class:heading" if heading else "")
        elif kind == "heading_open":
            heading = True
        elif kind == "heading_close":
            heading = False
            yield "", "\n\n"
        elif kind == "blockquote_open":
            quotes += 1
        elif kind == "blockquote_close":
            quotes -= 1
        elif kind in {"bullet_list_open", "ordered_list_open"}:
            lists.append(None if kind == "bullet_list_open" else int(token.attrGet("start") or 1))
        elif kind in {"bullet_list_close", "ordered_list_close"}:
            lists.pop()
            if not lists:
                yield "", "\n"
        elif kind == "list_item_open":
            number = lists[-1]
            marker = "• " if number is None else f"{number}. "
            item_marker = "  " * (len(lists) - 1) + marker
            if number is not None:
                lists[-1] += 1
        elif kind == "paragraph_close":
            yield "", "\n" if lists else "\n\n"
        elif kind in {"fence", "code_block"}:
            for line in token.content.splitlines():
                yield "class:code", f"  {line}\n"
            yield "", "\n"
        elif kind == "hr":
            yield "class:muted", "────────\n\n"
        elif kind == "table_open":
            yield from table_fragments(tokens, width)


@dataclass(frozen=True)
class Entry:
    text: str
    style: str = ""
    markdown: bool = False


@lru_cache(maxsize=256)
def screen_rows(entry, width):
    fragments = markdown_fragments(entry.text, width) if entry.markdown else [(entry.style, entry.text)]
    fill = entry.style if entry.style == "class:user-message" else ""
    return wrap_fragments(fragments, width, fill)


def wrap_fragments(fragments, width, fill=""):
    rows = []
    row = []
    column = 0

    def finish_row():
        if fill and column < width:
            row.append((fill, " " * (width - column)))
        rows.append(row.copy())
        row.clear()

    for style, text in fragments:
        for char in text:
            if char == "\n":
                finish_row()
                column = 0
                continue
            value = " " * (4 - column % 4) if char == "\t" else char
            size = get_cwidth(value)
            if column and column + size > width:
                finish_row()
                column = 0
            if size > width:
                value, size = " ", 1
            if row and row[-1][0] == style:
                row[-1] = (style, row[-1][1] + value)
            else:
                row.append((style, value))
            column += size
    if row or not rows:
        finish_row()
    return rows


class Transcript(UIControl):
    def __init__(self):
        self.entries = []
        self.startup_logo = ""
        self.top = 0
        self.follow = True
        self.last_top = 0
        self.height = 1

    def append(self, text, *, style="", markdown=False, follow=False, extend=False):
        text = clean(text)
        if extend and self.entries and self.entries[-1].markdown:
            old = self.entries.pop()
            text = old.text + text
        self.entries.append(Entry(text, style, markdown))
        if follow:
            self.follow = True

    def clear(self):
        self.entries.clear()
        self.top = 0
        self.follow = True

    def scroll(self, delta):
        self.top = min(max(self.top + delta, 0), self.last_top)
        self.follow = self.top == self.last_top

    def create_content(self, width, height):
        self.height = max(1, height or 1)
        if self.startup_logo:
            lines = self.startup_logo.splitlines()
            if len(lines) > self.height:
                artwork, caption = lines[:-4], lines[-3:]
                room = max(0, self.height - len(caption))
                start = max(0, (len(artwork) - room) // 2)
                lines = artwork[start:start + room] + caption
                lines = lines[-self.height:]
            art_width = max(map(get_cwidth, lines))
            if art_width > width:
                skip = (art_width - width) // 2
                lines = [line[skip:skip + width] for line in lines]
                art_width = max(map(get_cwidth, lines))
            left = " " * max(0, (width - art_width) // 2)
            padding = max(0, (self.height - len(lines)) // 2)
            visible = [[] for _ in range(padding)]
            visible.extend([("class:muted", left + line)] for line in lines)
            return UIContent(get_line=visible.__getitem__, line_count=len(visible), show_cursor=False)
        rows = [
            row for entry in self.entries
            for row in screen_rows(entry, max(1, width))
        ] or [[]]
        self.last_top = max(0, len(rows) - self.height)
        self.top = self.last_top if self.follow else min(self.top, self.last_top)
        visible = rows[self.top:self.top + self.height]
        return UIContent(get_line=visible.__getitem__, line_count=len(visible), show_cursor=False)

    def mouse_handler(self, mouse_event):
        if mouse_event.event_type == MouseEventType.SCROLL_UP:
            self.scroll(-3)
        elif mouse_event.event_type == MouseEventType.SCROLL_DOWN:
            self.scroll(3)
        else:
            return NotImplemented
        return None
