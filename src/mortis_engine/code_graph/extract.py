"""Parse supplied bytes only. Never materialize or execute repository files."""

import bisect
import importlib
import itertools
import re
import resource
import sys
from pathlib import Path, PurePosixPath

from pydantic import ValidationError
from tree_sitter import Language, Parser

from mortis_engine.code_graph.contracts import (
    EXTRACTOR_VERSION,
    MAX_FACTS,
    MAX_REQUEST_BYTES,
    MAX_RESULT_BYTES,
    CodeGraphFile,
    CodeGraphImport,
    CodeGraphRequest,
    CodeGraphResult,
    CodeGraphSymbol,
    source_lines,
)
from mortis_engine.code_graph.syntax import LANGUAGES, descendants, import_target, python_module_targets


def location(path, node):
    return dict(file_path=path, start_byte=node.start_byte, end_byte=node.end_byte,
                start_line=node.start_point.row + 1,
                end_line=node.end_point.row + (node.end_point.column > 0))


def syntax_tree(parser, source, language):
    root = parser.parse(source).root_node
    if not root.has_error or language not in {"javascript", "typescript", "tsx", "c", "cpp", "python", "rust", "java"}:
        return root
    masked = bytearray(source)
    if language in {"typescript", "tsx"}:
        # shortcut: normalize import-type namespaces until tree-sitter-typescript#365 ships.
        calls = []
        for node in descendants(root):
            if node.type != "call_expression" or node.has_error or node.parent.type != "member_expression":
                continue
            function, arguments = node.child_by_field_name("function"), node.child_by_field_name("arguments")
            if (function is not None and function.type == "import" and arguments is not None
                and [child.type for child in arguments.children if not child.is_extra] == ["(", "string", ")"]):
                calls.append(node)
        for node in calls:
            mask(masked, node.start_byte, node.end_byte)
            masked[node.start_byte] = ord("_")
        typed = parser.parse(bytes(masked)).root_node if calls else root
        masked = bytearray(source)
        for node in calls:
            namespace = typed.named_descendant_for_byte_range(node.start_byte, node.start_byte + 1)
            if namespace.parent is not None and namespace.parent.type == "nested_type_identifier":
                mask(masked, node.start_byte, node.end_byte)
                masked[node.start_byte] = ord("_")
    if language == "c":
        # Retain both sides of optional boolean continuations and validate the absent branch too.
        starts = {node.start_byte for node in descendants(root) if node.type == "ERROR"}
        conditional = re.compile(rb"(?m)^[ \t]*#[ \t]*ifn?def[ \t]+[A-Za-z_][A-Za-z_0-9]*[ \t]*\r?\n"
                                 rb"(?P<body>[^#]*?)^[ \t]*#[ \t]*endif[ \t]*(?=\r?$)")
        blocks = [match for match in conditional.finditer(source)
                  if source.index(b"#", match.start(), match.start("body")) in starts
                  and match["body"].lstrip().startswith((b"||", b"&&"))]
        # shortcut: validate one optional expression block until branch-aware grammar support is available.
        if len(blocks) > 1:
            return root
        for block in blocks:
            mask(masked, block.start(), block.start("body"))
            mask(masked, block.end("body"), block.end())
        for block in blocks:
            absent = bytearray(masked)
            mask(absent, block.start("body"), block.end("body"))
            if parse_diagnostic(parser.parse(bytes(absent)).root_node, language) is not None:
                return root
    recover_grammar_gaps(root, source, masked, language)
    # Equal-length ASCII replacements preserve original UTF-8 byte and line positions.
    recovered = parser.parse(bytes(masked)).root_node if masked != source else root
    if language in {"typescript", "tsx"}:
        for node in descendants(recovered):
            if node.type == "arguments":
                children = [child for child in node.children if not child.is_extra]
                if any(child.type == "," and children[index - 1].type in {"(", ","}
                       for index, child in enumerate(children)):
                    return root
    return recovered if parse_diagnostic(recovered, language) is None else root


# Valid syntax that the pinned grammars reject, matched only where it touches an ERROR node.
LEXICAL_GAPS = (
    # Possessive quantifiers keep each scan linear in untrusted source.
    # Quoted JSX attribute text is literal, including a bare & before the quote or before braces.
    ({"javascript", "tsx"},
     rb"""(?<![\w$.:-])[A-Za-z_$][\w$.:-]*+[ \t]*+=[ \t]*+("[^"\n&]*+&[^"\n]*+"|'[^'\n&]*+&[^'\n]*+')""",
     lambda match: (match.start(1), match.end(1), "&")),
    ({"typescript", "tsx"},
     rb"""\bextends\s++(?:[\w$.]++\s*+,\s*+)*+(import\s*+\(\s*+(?:"[^"\n]*+"|'[^'\n]*+')\s*+\)\s*+\.)(?=\s*+[A-Za-z_$])""",
     lambda match: (match.start(1), match.end(1), None)),
    ({"cpp"}, rb"\bif\s++((?:![ \t]*+)?consteval)\b(?=\s*+\{)",  # same line, so no line break is replaced
     lambda match: (match.start(1), match.end(1), b"(1)".ljust(len(match[1])))),
    # Only `module` is masked, so the import keeps its fact; its text comes from the original bytes.
    ({"java"}, rb"(?m)^import\s++(module)\s++[\w.]++\s*+;", lambda match: (match.start(1), match.end(1), None)),
)


def recover_grammar_gaps(root, source, masked, language):
    """Rewrite newer valid syntax with equal-length ASCII; the caller keeps the original tree on any diagnostic."""
    # shortcut: each rule covers one grammar gap seen in valid code; drop a rule once its grammar release ships.
    # Node.parent and sibling lookups walk from the root, so one pass over error subtrees records them instead.
    links, errors, broken, pending = {}, [], [], [root]
    while pending:
        node = pending.pop()
        children = node.children
        for index, child in enumerate(children):
            links[child.id] = (node, children, index)
        errors += [node] if node.type == "ERROR" else []
        broken += [node] if children else []
        pending.extend(reversed([child for child in children if child.has_error]))

    def around(node):
        parent, siblings, index = links.get(node.id, (None, (), 0))
        return (parent, siblings[index - 1] if index > 0 else None,
                siblings[index + 1] if index + 1 < len(siblings) else None)

    spans = []
    for start, end in sorted((node.start_byte, node.end_byte) for node in errors):
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    starts = [start for start, _ in spans]
    for languages, pattern, rewrite in LEXICAL_GAPS:
        for match in re.finditer(pattern, source) if language in languages else ():
            index = bisect.bisect_left(starts, match.end()) - 1
            if index >= 0 and spans[index][1] > match.start():
                start, end, text = rewrite(match)
                if text is None:
                    mask(masked, start, end)
                elif text == "&":
                    # Rewrite only ampersands the parser rejected, never code past the attribute.
                    position = source.find(b"&", start, end)
                    while position != -1:
                        index = bisect.bisect_right(starts, position) - 1
                        if index >= 0 and position < spans[index][1]:
                            masked[position] = 32
                        position = source.find(b"&", position + 1, end)
                else:
                    masked[start:end] = text
    for node in errors:
        parent, previous, following = around(node)
        if parent is None:
            continue
        kinds = [child.type for child in node.children]
        if (language in {"javascript", "tsx"} and parent.type == "jsx_element" and b"&" in node.text
                and not any(char in node.text for char in (b"<", b">", b"{", b"}"))):
            # shortcut: recover only unambiguous JSX text until tree-sitter-typescript#371 ships.
            masked[node.start_byte:node.end_byte] = node.text.replace(b"&", b" ")
        if language == "python":
            if (node.text == b"lazy" and following is not None and following.start_point.row == node.end_point.row
                    and following.type in {"import_statement", "import_from_statement"}
                    and not any(child.type == "wildcard_import" for child in following.children)):
                masked[node.start_byte:node.end_byte] = b"_=0;"  # PEP 810 lazy import
            elif parent.type == "type_parameter" and "=" in kinds and following is not None and following.type == "type":
                mask(masked, node.children[kinds.index("=")].start_byte, following.end_byte)  # PEP 696 default
        if language in {"typescript", "tsx"}:
            if node.text == b"type" and parent.type == "export_statement" and following is not None and following.type in {"*", "namespace_export"}:
                mask(masked, node.start_byte, node.end_byte)
            elif parent.type == "template_literal_type" and set(kinds) == {"escape_sequence"}:
                masked[node.start_byte:node.end_byte] = bytes(char if char in {10, 13} else 95 for char in node.text)
            elif (parent.type in {"interface_body", "object_type", "class_body"} and kinds[1:] in (["?", ":"], [":"])
                  and not node.children[0].is_named):
                masked[node.start_byte] = ord("_")  # keyword property name; property names are not facts
            elif (parent.type == "expression_statement" and previous is not None and previous.text == b"export"
                  and [child.type for child in parent.children] in (["identifier", "ERROR", ";"], ["identifier", "ERROR"])
                  and [kind for kind in kinds if kind != "type_parameters"] in (
                      ["default", "function", "formal_parameters"], ["default", "function", "formal_parameters", "type_annotation"])
                  and not any(child.has_error for child in node.children)):
                mask(masked, parent.start_byte, parent.end_byte)  # anonymous default overload signature
        if language in {"javascript", "typescript", "tsx"}:
            if parent.type in {"export_clause", "export_specifier", "named_imports", "import_specifier"} and kinds[:1] == ["as"]:
                for child in node.children[1:]:
                    if child.text.isalpha():
                        masked[child.start_byte] = ord("_")  # reserved module export name
        if language == "rust" and node.text == b"safe" and following is not None and (
                following.type in {"fn", "static"} or following.type in {"function_signature_item", "static_item"}
                and following.children[0].type in {"fn", "static"}):
            block = around(parent)[0] if parent.type == "function_signature_item" else parent
            item = around(block)[0] if block is not None and block.type == "declaration_list" else None
            if item is not None and item.type == "foreign_mod_item" and item.children[0].type == "unsafe":
                mask(masked, node.start_byte, node.end_byte)  # Rust 1.82 safe item in an unsafe extern block
    for node in broken if language in {"c", "cpp", "javascript", "typescript", "tsx"} else ():
        first = node.children[0]
        parent, _, following = around(node)
        if (language in {"typescript", "tsx"} and node.type in {"ERROR", "expression_statement"} and first.text == b"global"
                and parent is not None and parent.type == "statement_block"
                and getattr(around(parent)[0], "type", None) == "module"
                and following is not None and following.type == "statement_block"):
            mask(masked, first.start_byte, first.end_byte)  # global augmentation inside an ambient module
        for previous, field in itertools.pairwise(node.children) if node.type == "class_body" else ():
            # A field before a computed key needs its implied ; (ASI applies, but the grammar does not see it).
            if (field.children and field.children[0].type == "computed_property_name"
                    and (previous.is_missing or previous.type in {"ERROR", "field_definition", "public_field_definition"})
                    and b"\n" in source[previous.end_byte:field.start_byte] and masked[field.start_byte - 1] in b" \t"):
                masked[field.start_byte - 1] = ord(";")
        if (node.type == "type_parameters" and language in {"typescript", "tsx"}
                and getattr(parent, "type", None) in {"class_declaration", "abstract_class_declaration", "class",
                                                      "interface_declaration", "type_alias_declaration"}):
            # Variance annotations: <in T>, <out T>, <in out T>; a parameter named in or out stays.
            tokens = [leaf for child in node.children for token in (child.children or [child])
                      for leaf in (token.children if token.type == "ERROR" and token.children else [token])
                      if leaf.type != "comment" and not leaf.is_missing]
            for before, token, after in zip(tokens, tokens[1:], tokens[2:], strict=False):
                if (token.text in {b"in", b"out"} and (before.text in {b"<", b","} or before.text == b"in" and token.text == b"out")
                        and re.match(rb"[A-Za-z_$]", after.text) and not after.text.startswith(b"extends")):
                    mask(masked, token.start_byte, token.end_byte)
        if (language == "c" and node.type == "declaration" and first.text == b"auto"
                and any(child.type == "init_declarator" and child.children[0].is_missing for child in node.children)):
            masked[first.start_byte:first.end_byte] = b"int "  # C23 inferred declaration
        if language == "cpp" and node.type == "parameter_declaration" and first.type == "type_identifier" and first.text == b"this":
            mask(masked, first.start_byte, first.end_byte)  # C++23 explicit object parameter


def mask(source, start, end):
    source[start:end] = bytes(char if char in {10, 13} else 32 for char in source[start:end])


def module_initializer(root, language):
    if language != "c" or not root.has_error:
        return None
    for node in descendants(root):
        name = node.child_by_field_name("name")
        directive, argument = node.child_by_field_name("directive"), node.child_by_field_name("argument")
        if ((node.type in {"preproc_def", "preproc_function_def"} and name is not None
             and name.text == b"NAPI_MODULE_INIT")
            or (node.type == "preproc_call" and directive is not None
                and directive.text.lstrip(b"#").strip() == b"undef"
                and argument is not None and b"NAPI_MODULE_INIT" in argument.text)):
            return None
    header, initializer, count = False, None, 0
    for node in root.named_children:
        path = node.child_by_field_name("path")
        if node.type == "preproc_include" and path is not None and path.text in {b'"node_api.h"', b"<node_api.h>"}:
            header = True
        if node.type == "expression_statement" and node.text.strip() == b"NAPI_MODULE_INIT()":
            count += 1
            following = node.next_named_sibling
            if header and following is not None and following.type == "compound_statement":
                initializer = node
    # Node-API permits one initializer declaration, supplied by its header macro.
    return initializer if count == 1 else None


def parse_diagnostic(root, language=None):
    initializer = module_initializer(root, language)
    # Track ancestors while walking: Node.parent walks from the root and is slow in deep trees.
    pending = [(root, None, None)]
    while pending:
        node, parent, named = pending.pop()
        if node.is_error or node.is_missing:
            if node.is_missing and node.type == ";" and initializer is not None and parent == initializer:
                continue
            context = named.type if named else "program"
            if len(context) > 100 or not context.isascii() or not context.isidentifier():
                context = "syntax"
            token = node.type if node.is_missing else node.descendant_for_byte_range(
                node.start_byte, min(node.start_byte + 1, node.end_byte)).type
            if not token or len(token) > 100 or any(ord(char) < 32 or ord(char) == 127 for char in token):
                token = "syntax"
            return dict(start_byte=node.start_byte, line=node.start_point.row + 1,
                        column=node.start_point.column + 1, context=context,
                        token=token, missing_token=token if node.is_missing else None)
        if node.has_error:
            pending.extend((child, node, node if node.is_named else named) for child in reversed(node.children))
    return None


def _extract_facts(path, root, config, symbols, imports, source):
    language, definitions, calls, import_kinds = config
    initializer = module_initializer(root, language)
    count = 0
    for node in descendants(root):
        if node.has_error:
            continue
        value = node.child_by_field_name("value") if node.type == "variable_declarator" else None
        if node.type in definitions.split() or (value is not None and value.type in {"arrow_function", "function_expression"}):
            identifier = node.child_by_field_name("name")
            if identifier is None and node.type == "function_definition":
                declarator = node.child_by_field_name("declarator")
                if declarator is not None:
                    identifier = next((n for n in descendants(declarator) if n.type in {"identifier", "field_identifier"}), None)
            if identifier is not None:
                if len(symbols) >= MAX_FACTS:
                    raise ValueError("Symbol count exceeds the result limit")
                symbols.append(CodeGraphSymbol(**location(path, node), name=identifier.text.decode(), kind=node.type))
        count += node.type in calls.split() and (initializer is None or node.parent != initializer)
        if node.type not in import_kinds.split():
            continue
        if language == "python":
            if node.type == "import_statement":
                # Each imported name has its own source range, including multi-import statements.
                sites = [(n, n.child_by_field_name("name") if n.type == "aliased_import" else n)
                         for n in node.children_by_field_name("name")]
            else:
                sites = [(node, node.child_by_field_name("module_name"))]
        elif language == "go":
            sites = [(n, n.child_by_field_name("path")) for n in descendants(node) if n.type == "import_spec"]
        else:
            specifier = node.child_by_field_name("source")
            if node.type == "export_statement" and specifier is None:
                continue
            sites = [(node, specifier)]
        for site, specifier in sites:
            literal = specifier or site
            text = source[literal.start_byte:literal.end_byte].decode()
            if language in {"javascript", "typescript", "tsx", "go"} and specifier is not None:
                # Keep the literal as unresolved evidence when its module name is empty.
                text = text[1:-1] or text
            if len(imports) >= MAX_FACTS:
                raise ValueError("Import count exceeds the result limit")
            imports.append(CodeGraphImport(**location(path, site), specifier=text, provenance="unresolved"))
    return count


def extract(request: CodeGraphRequest) -> CodeGraphResult:
    if request.extractor_version != EXTRACTOR_VERSION:
        raise ValueError("The request requires a different parser version")
    parsers, files, symbols, imports = {}, [], [], []
    for item in request.files:
        metadata = dict(path=item.path, blob_sha=item.blob_sha, size_bytes=item.size_bytes)
        if item.exclusion:
            files.append(CodeGraphFile(**metadata, status="excluded", reason=item.exclusion))
            continue
        config = LANGUAGES.get(PurePosixPath(item.path).suffix)
        if config is None:
            files.append(CodeGraphFile(**metadata, status="unsupported", reason="unsupported_language"))
            continue
        language = config[0]
        source = item.source()
        try:
            source.decode("utf-8")
        except UnicodeDecodeError:
            files.append(CodeGraphFile(**metadata, language=language, status="failed", reason="invalid_encoding"))
            continue
        if language not in parsers:
            package = "typescript" if language == "tsx" else language
            module = importlib.import_module("tree_sitter_" + package)
            factory = "language_" + language if language in {"typescript", "tsx", "php"} else "language"
            parsers[language] = Parser(Language(getattr(module, factory)()))
        root = syntax_tree(parsers[language], source, language)
        diagnostic = parse_diagnostic(root, language) if root.has_error else None
        symbol_start, import_start = len(symbols), len(imports)
        try:
            count = _extract_facts(item.path, root, config, symbols, imports, source)
        except ValidationError:
            del symbols[symbol_start:]
            del imports[import_start:]
            files.append(CodeGraphFile(**metadata, language=language, status="failed", reason="parse_error"))
            continue
        files.append(CodeGraphFile(**metadata, language=language,
                                   status="partial" if diagnostic else "parsed",
                                   reason="syntax_error" if diagnostic else None,
                                   diagnostic=diagnostic,
                                   line_count=source_lines(source), unresolved_calls=count))
    available = {item.path for item in files if item.status not in {"excluded", "failed"}}
    python_modules = python_module_targets(item.path for item in files)
    for item in imports:
        language = LANGUAGES[PurePosixPath(item.file_path).suffix][0]
        target = import_target(item.file_path, item.specifier, language, available, python_modules=python_modules)
        if target is not None:
            item.target_path = target
            item.provenance = "relative_path" if item.specifier.startswith(".") else "absolute_path"
    return CodeGraphResult(**request.model_dump(exclude={"files"}), files=files, symbols=symbols, imports=imports)


def main():
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_RESULT_BYTES, MAX_RESULT_BYTES))
    try:
        request_path, result_path = map(Path, sys.argv[1:])
        if request_path.stat().st_size > MAX_REQUEST_BYTES:
            raise ValueError("Oversize request")
        request = CodeGraphRequest.model_validate_json(request_path.read_bytes())
        if not {"schema_version", "extractor_version"} <= request.model_fields_set:
            raise ValueError("Explicit protocol and extractor versions are required")
    except (ValueError, OSError):
        return 2
    try:
        result_path.write_text(extract(request).model_dump_json(), encoding="utf-8")
    except OSError as exc:
        return 4 if exc.errno in {28, 122} else 3
    except (ValueError, MemoryError):
        return 3
    return 0

if __name__ == "__main__":
    sys.exit(main())
