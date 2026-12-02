"""The resume's inline Markdown: paired *, ** and their combination. Other text stays literal."""
import re


def emphasis_runs(text):
    pairs, stack = {}, []
    for m in re.finditer(r"\*+", text):
        pos, end = m.span()
        n = end - pos
        opens = end < len(text) and not text[end].isspace()
        # Older drafts sometimes leave a space just before a closing bold marker.
        closes = pos > 0 and (not text[pos - 1].isspace() or (n >= 2 and not opens))
        if n > 6 or (n > 3 and not (opens and closes and stack)):
            continue
        while closes and stack and n:
            start, available = stack.pop()
            size = min(2, n, available)
            available -= size
            pairs[start + available] = pairs[pos] = size
            if available:
                stack.append((start, available))
            n, pos = n - size, pos + size
        if opens and 0 < n <= 3:
            stack.append((pos, n))
    start = style = 0
    for pos, size in sorted(pairs.items()):
        if pos > start:
            yield text[start:pos], style
        style ^= size  # 1: italic, 2: bold
        start = pos + size
    if start < len(text):
        yield text[start:], style


def plain_emphasis(text):
    return "".join(part for part, _ in emphasis_runs(text))
