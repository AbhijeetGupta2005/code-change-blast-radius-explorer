from __future__ import annotations

import posixpath
from pathlib import Path


def is_js_identifier_start(char: str) -> bool:
    return char.isalpha() or char in {"_", "$"}


def is_js_identifier_part(char: str) -> bool:
    return char.isalnum() or char in {"_", "$"}


def skip_js_template(text: str, start: int) -> int:
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "`":
            return index + 1
        index += 1
    return len(text)


def skip_js_comment(text: str, start: int) -> int:
    if text.startswith("//", start):
        index = start + 2
        while index < len(text) and text[index] not in "\r\n":
            index += 1
        return index
    if text.startswith("/*", start):
        end = text.find("*/", start + 2)
        return len(text) if end == -1 else end + 2
    return start


def skip_js_whitespace_and_comments(text: str, start: int) -> int:
    index = start
    while index < len(text):
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if text.startswith("//", index) or text.startswith("/*", index):
            next_index = skip_js_comment(text, index)
            if next_index == index:
                return index
            index = next_index
            continue
        break
    return index


def read_js_identifier(text: str, start: int) -> tuple[str, int]:
    index = start
    while index < len(text) and is_js_identifier_part(text[index]):
        index += 1
    return text[start:index], index


def read_js_string_literal(text: str, start: int) -> tuple[str | None, int]:
    if start >= len(text) or text[start] not in {"'", '"'}:
        return None, start

    quote = text[start]
    index = start + 1
    chunks: list[str] = []

    while index < len(text):
        char = text[index]
        if char == "\\":
            if index + 1 < len(text):
                chunks.append(text[index + 1])
                index += 2
                continue
            break
        if char == quote:
            return "".join(chunks), index + 1
        chunks.append(char)
        index += 1

    return None, len(text)


def find_js_matching_paren(text: str, start: int) -> int:
    index = start
    depth = 1

    while index < len(text):
        char = text[index]
        if text.startswith("//", index) or text.startswith("/*", index):
            index = skip_js_comment(text, index)
            continue
        if char in {"'", '"'}:
            _, index = read_js_string_literal(text, index)
            continue
        if char == "`":
            index = skip_js_template(text, index)
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1

    return len(text)


def parse_js_call_string_argument(text: str, start: int) -> tuple[str | None, int]:
    index = skip_js_whitespace_and_comments(text, start)
    if index >= len(text) or text[index] != "(":
        return None, start

    index = skip_js_whitespace_and_comments(text, index + 1)
    target, index = read_js_string_literal(text, index)
    if target is None:
        return None, start

    index = skip_js_whitespace_and_comments(text, index)
    if index < len(text) and text[index] == ")":
        return target, index + 1
    if index < len(text) and text[index] == ",":
        return target, find_js_matching_paren(text, index + 1)

    return None, start


def parse_js_require_like_call(text: str, start: int) -> tuple[str | None, int]:
    index = skip_js_whitespace_and_comments(text, start)
    if text.startswith(".resolve", index):
        index = skip_js_whitespace_and_comments(text, index + len(".resolve"))
    return parse_js_call_string_argument(text, index)


def should_end_js_statement_on_newline(last_significant_char: str | None) -> bool:
    return last_significant_char in {"'", '"', ")", "]", "}"}


def parse_js_keyword_statement(
    text: str, start: int, keyword: str
) -> tuple[list[str], int]:
    index = skip_js_whitespace_and_comments(text, start)
    targets: list[str] = []
    last_significant_char: str | None = None
    nesting = 0

    if keyword == "import":
        if index < len(text) and text[index] == "(":
            target, next_index = parse_js_call_string_argument(text, index)
            if target:
                return [target], next_index
        if index < len(text) and text[index] in {"'", '"'}:
            target, next_index = read_js_string_literal(text, index)
            if target:
                return [target], next_index

    while index < len(text):
        char = text[index]

        if text.startswith("//", index) or text.startswith("/*", index):
            index = skip_js_comment(text, index)
            continue
        if char in {"'", '"'}:
            _, next_index = read_js_string_literal(text, index)
            last_significant_char = char
            index = next_index
            continue
        if char == "`":
            last_significant_char = "`"
            index = skip_js_template(text, index)
            continue
        if char in "([{":
            nesting += 1
            last_significant_char = char
            index += 1
            continue
        if char in ")]}":
            nesting = max(0, nesting - 1)
            last_significant_char = char
            index += 1
            continue
        if char == ";":
            return targets, index + 1
        if char in "\r\n":
            if nesting == 0 and should_end_js_statement_on_newline(last_significant_char):
                return targets, index + 1
            index += 1
            continue
        if char.isspace():
            index += 1
            continue

        if is_js_identifier_start(char):
            identifier, next_index = read_js_identifier(text, index)

            if identifier == "from":
                target_index = skip_js_whitespace_and_comments(text, next_index)
                target, after_target = read_js_string_literal(text, target_index)
                if target:
                    targets.append(target)
                    return targets, after_target
            elif identifier == "require":
                target, after_target = parse_js_require_like_call(text, next_index)
                if target:
                    targets.append(target)
                    return targets, after_target

            last_significant_char = identifier[-1]
            index = next_index
            continue

        last_significant_char = char
        index += 1

    return targets, index


def extract_js_import_targets(text: str) -> list[str]:
    targets: list[str] = []
    index = 0

    while index < len(text):
        index = skip_js_whitespace_and_comments(text, index)
        if index >= len(text):
            break

        char = text[index]
        if char in {"'", '"'}:
            _, index = read_js_string_literal(text, index)
            continue
        if char == "`":
            index = skip_js_template(text, index)
            continue
        if not is_js_identifier_start(char):
            index += 1
            continue

        identifier, next_index = read_js_identifier(text, index)
        if identifier in {"import", "export"}:
            parsed_targets, index = parse_js_keyword_statement(text, next_index, identifier)
            targets.extend(parsed_targets)
            continue
        if identifier == "require":
            parsed_target, after_target = parse_js_require_like_call(text, next_index)
            if parsed_target:
                targets.append(parsed_target)
                index = after_target
                continue

        index = next_index

    return targets


def resolve_js_import(
    importer: str, import_target: str, files: dict[str, Path]
) -> str | None:
    if not import_target.startswith("."):
        return None

    base_dir = Path(importer).parent
    candidate_base = Path(posixpath.normpath((base_dir / import_target).as_posix()))

    candidates: list[str] = []
    if candidate_base.suffix:
        candidates.append(candidate_base.as_posix())
    else:
        for extension in (".js", ".jsx", ".ts", ".tsx"):
            candidates.append(candidate_base.with_suffix(extension).as_posix())
        for extension in (".js", ".jsx", ".ts", ".tsx"):
            candidates.append((candidate_base / f"index{extension}").as_posix())

    for candidate in candidates:
        if candidate in files:
            return candidate

    return None
