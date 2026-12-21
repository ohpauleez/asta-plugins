"""Deterministic proposal application; no fallback after form detection."""

import re

from .config import COMMENTS
from .errors import EvolveError
from .formats import loads, text
from .schemas import validate


def regions(content: bytes, language: str) -> tuple[list[bytes], list[bytes]]:
    text(content)
    prefix = COMMENTS.get(language)
    if prefix is None:
        raise EvolveError("out_of_region: no_comment_prefix")
    pattern = re.compile(
        rb"^[ \t]*"
        + re.escape(prefix.encode())
        + rb"[ \t]*EVOLVE-BLOCK-(START|END)[ \t]*$"
    )
    protected, editable = [], []
    segment, inside = bytearray(), False
    lines = content.split(b"\n")
    for index, value in enumerate(lines):
        line = value + (b"\n" if index < len(lines) - 1 else b"")
        body = (
            line[:-2]
            if line.endswith(b"\r\n")
            else line[:-1]
            if line.endswith(b"\n")
            else line
        )
        match = pattern.fullmatch(body)
        if match and match[1] == b"START":
            if inside:
                raise EvolveError("out_of_region: nested_start")
            segment.extend(line)
            protected.append(bytes(segment))
            segment.clear()
            inside = True
        elif match:
            if not inside:
                raise EvolveError("out_of_region: unmatched_end")
            editable.append(bytes(segment))
            segment = bytearray(line)
            inside = False
        else:
            segment.extend(line)
    if inside or not editable:
        raise EvolveError("out_of_region: missing_marker")
    protected.append(bytes(segment))
    return protected, editable


def protect(parent: bytes, child: bytes, language: str, outside: str):
    old, _ = regions(parent, language)
    new, edits = regions(child, language)
    if len(new) != len(old):
        raise EvolveError("out_of_region: block_count")
    restored = old != new
    if restored and outside == "reject":
        raise EvolveError("out_of_region: protected_bytes")
    return b"".join(part for pair in zip(old, [*edits, b""]) for part in pair), restored


def _fences(message: str, single: str | None):
    lines = message.splitlines(keepends=True)
    blocks, prose, index = [], [], 0
    while index < len(lines):
        opening = re.fullmatch(r" {0,3}(`{3,}|~{3,})([^\r\n]*)\r?\n?", lines[index])
        if not opening:
            prose.append(lines[index])
            index += 1
            continue
        index += 1
        fence, info = opening[1], opening[2]
        if fence.startswith("`") and "`" in info:
            raise EvolveError("parse_failed: malformed_fence")
        content = []
        while index < len(lines):
            line = lines[index]
            index += 1
            if re.fullmatch(
                r" {0,3}"
                + re.escape(fence[0])
                + "{"
                + str(len(fence))
                + r",}[ \t]*\r?\n?",
                line,
            ):
                break
            content.append(line)
        else:
            raise EvolveError("parse_failed: unclosed_fence")
        path_match = re.search(r"(?:^|\s)path=([^\s]+)", info)
        blocks.append((path_match[1] if path_match else None, "".join(content)))
    if single and len(blocks) == 1 and blocks[0][0] is None:
        blocks[0] = (single, blocks[0][1])
    files = [
        {"path": path, "content": content}
        for path, content in blocks
        if path is not None
    ]
    summary = re.sub(r"\n{3,}", "\n\n", "".join(prose).strip())[:4000]
    return files, summary


JSON_FENCE = re.compile(
    r"(?P<fence>`{3,}|~{3,})[ \t]*json[ \t]*\r?\n(?P<body>.*?)\r?\n[ \t]*(?P=fence)[`~]*[ \t]*",
    re.S,
)


def parse(message: bytes, parent: dict[str, bytes]):
    message_text = text(message)
    for value in parent.values():
        text(value)
    trimmed = message_text.strip()
    single = next(iter(parent)) if len(parent) == 1 else None
    # A reply that is nothing but one ```json block is the JSON form (§4.5).
    fenced = JSON_FENCE.fullmatch(trimmed)
    if fenced and fenced["body"].strip().startswith("{"):
        trimmed = fenced["body"].strip()
    if trimmed.startswith("{") and trimmed.endswith("}"):
        response = loads(trimmed)
        if not isinstance(response, dict):
            raise EvolveError("parse_failed: response_not_object")
        # The schema tag may be omitted in messages, per the grammar's examples.
        response = validate(
            "response", {"schema": "universal-evolve/response/1", **response}
        )
    elif "<<<<<<< SEARCH" in message_text.splitlines():
        lines = message_text.splitlines(keepends=True)
        edits, prose, index = [], [], 0
        while index < len(lines):
            if lines[index].rstrip("\r\n") != "<<<<<<< SEARCH":
                prose.append(lines[index])
                index += 1
                continue
            path = single
            if index and lines[index - 1].strip() in parent:
                path = lines[index - 1].strip()
                if prose and prose[-1] == lines[index - 1]:
                    prose.pop()
            if path is None:
                raise EvolveError("parse_failed: missing_path")
            index += 1
            chunks = []
            for ending in ("=======", ">>>>>>> REPLACE"):
                chunk = []
                while index < len(lines) and lines[index].rstrip("\r\n") != ending:
                    if lines[index].rstrip("\r\n") in {
                        "<<<<<<< SEARCH",
                        "=======",
                        ">>>>>>> REPLACE",
                    }:
                        raise EvolveError("parse_failed: malformed_search_replace")
                    chunk.append(lines[index])
                    index += 1
                if index == len(lines):
                    raise EvolveError("parse_failed: malformed_search_replace")
                chunks.append("".join(chunk))
                index += 1
            edits.append({"path": path, "search": chunks[0], "replace": chunks[1]})
        summary = re.sub(r"\n{3,}", "\n\n", "".join(prose).strip())[:4000]
        response = {"summary": summary, "edits": edits}
    else:
        files, summary = _fences(message_text, single)
        if not files:
            raise EvolveError("parse_failed: no_recognized_form")
        response = {"summary": summary, "files": files}
    items = response.get("files", response.get("edits", []))
    seen, result = set(), dict(parent)
    for item in items:
        path = item["path"]
        if path not in parent:
            raise EvolveError("parse_failed: unpermitted_path")
        # Ordered edits of the same path are intentional; duplicate full files are not.
        if "files" in response and path in seen:
            raise EvolveError("parse_failed: duplicate_path")
        seen.add(path)
        if "files" in response:
            result[path] = item["content"].encode()
        else:
            search, replace = item["search"].encode(), item["replace"].encode()
            if not search:
                raise EvolveError("parse_failed: empty_search")
            count = result[path].count(search)
            if count != 1:
                raise EvolveError(
                    "parse_failed: edit_no_match"
                    if not count
                    else "parse_failed: edit_ambiguous"
                )
            result[path] = result[path].replace(search, replace, 1)
    return result, response["summary"][:4000]


def apply(parent: dict[str, bytes], child: dict[str, bytes], config: dict):
    candidate, restored = config["candidate"], False
    if candidate["editable"] == "evolve-block":
        for path in parent:
            child[path], changed = protect(
                parent[path],
                child[path],
                candidate["language"],
                config["search"]["outside_edits"],
            )
            restored |= changed
    if candidate["kind"] == "prompt":
        for content in child.values():
            text(content)
    if sum(map(len, child.values())) > candidate["max_bytes"]:
        raise EvolveError("parse_failed: max_bytes")
    return child, restored


def check_syntax(files: dict[str, bytes], language: str) -> str | None:
    """Pure static syntax check (never executes candidate code)."""
    if language != "python":
        return None
    for path, content in sorted(files.items()):
        if not path.endswith(".py"):
            continue
        try:
            source = text(content)
            compile(source, path, "exec")
        except (
            EvolveError,
            SyntaxError,
            ValueError,
            RecursionError,
            MemoryError,
        ) as exc:
            if isinstance(exc, SyntaxError):
                location = f":{exc.lineno}" if exc.lineno else ""
                return f"syntax_error: {path}{location}: {exc.msg}"
            return f"syntax_error: {path}: {type(exc).__name__}: {exc}"
    return None
