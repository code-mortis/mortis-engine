"""Shared extractor regressions ported from the Code Mortis parser tests."""

import base64
import json
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter")

from mortis_engine.code_graph import transport  # noqa: E402
from mortis_engine.code_graph.contracts import (  # noqa: E402
    MAX_FILE_BYTES,
    MAX_FILES,
    CodeGraphRequest,
    CodeGraphResult,
    blob_sha,
)
from mortis_engine.code_graph.extract import extract  # noqa: E402
from mortis_engine.code_graph.syntax import LANGUAGES, MAX_MODULE_PARTS, python_module_targets  # noqa: E402
from mortis_engine.code_graph.validation import validate_result  # noqa: E402
from mortis_engine.review import file_policy  # noqa: E402


def request(files=None):
    files = files if files is not None else {"main.py": "def café():\r\n    return 1\r\n"}
    return CodeGraphRequest(repository_id=1, commit_sha="a" * 40, policy_digest="b" * 64,
                            files=[dict(path=path, blob_sha=blob_sha(raw), size_bytes=len(raw),
                                        content_base64=base64.b64encode(raw).decode() if Path(path).suffix in LANGUAGES and not file_policy.excluded(path) else None,
                                        exclusion="excluded" if file_policy.excluded(path) else None)
                                   for path, text in files.items()
                                   for raw in [text.encode() if isinstance(text, str) else text]])


def test_multilanguage_parser_fixtures():
    source = json.loads((Path(__file__).parent / "fixtures/code_graph_parser.json").read_text())
    payload = request(source)
    result = validate_result(payload, extract(payload))
    files = {item.path: item for item in result.files}
    assert files["safety/broken.py"].status == "partial"
    assert not any(item.name == "broken" for item in result.symbols)
    assert files["safety/unsupported.unknown"].status == "unsupported"
    assert files["python/use.py"].unresolved_calls == 5
    assert len({item.key for item in result.symbols}) == len(result.symbols)
    pairs = {(item.file_path, item.target_path) for item in result.imports}
    for language, suffix in (("python", "py"), ("typescript", "ts"), ("javascript", "js")):
        assert (f"{language}/use.{suffix}", f"{language}/barrel.{suffix}") in pairs
        assert (f"{language}/barrel.{suffix}", f"{language}/target.{suffix}") in pairs
    for language in ("go", "rust", "java", "c", "cpp", "ruby", "csharp", "php", "bash"):
        assert {"helper", "entry"} <= {i.name for i in result.symbols if i.file_path.startswith(language + "/")}
    for path in ("typescript/component.tsx", "javascript/component.jsx"):
        assert any(i.name == "Component" and i.file_path == path for i in result.symbols)
    assert not Path("/tmp/CODE_GRAPH_REPO_EXECUTED").exists()


@pytest.mark.parametrize("root", ["", "backend/", "packages/tool/src/"])
def test_python_absolute_imports_resolve_exact_local_modules(root):
    package = f"{root}code_mortis"
    payload = request({
        f"{package}/__init__.py": "",
        f"{package}/schemas/__init__.py": "",
        f"{package}/schemas/code_graph.py": "EXTRACTOR_VERSION = 'fixture'\n",
        f"{package}/worker.py": "from code_mortis.schemas.code_graph import EXTRACTOR_VERSION\n"
                                "from .schemas.code_graph import EXTRACTOR_VERSION\n"
                                "from unavailable_package.schema import Example\n",
    })
    result = validate_result(payload, extract(payload))
    assert [(item.specifier, item.target_path, item.provenance) for item in result.imports] == [
        ("code_mortis.schemas.code_graph", f"{package}/schemas/code_graph.py", "absolute_path"),
        (".schemas.code_graph", f"{package}/schemas/code_graph.py", "relative_path"),
        ("unavailable_package.schema", None, "unresolved"),
    ]
    tampered = result.model_dump()
    tampered["imports"][0]["target_path"] = f"{package}/__init__.py"
    with pytest.raises(ValueError, match="unvalidated import target"):
        validate_result(payload, CodeGraphResult.model_validate(tampered))


def test_python_absolute_imports_skip_ambiguous_and_unavailable_modules():
    payload = request({
        "backend/code_mortis/__init__.py": "",
        "backend/code_mortis/feature.py": "",
        "other/code_mortis/__init__.py": "",
        "other/code_mortis/feature.py": b"\xff",
        "backend/code_mortis/only_here.py": "",
        "backend/code_mortis/credential_settings.py": "",
        "backend/code_mortis/worker.py": "import code_mortis.feature, code_mortis.only_here\n"
                                         "import backend.code_mortis.only_here, backend.code_mortis.credential_settings\n",
    })
    result = validate_result(payload, extract(payload))
    assert [(item.specifier, item.target_path) for item in result.imports] == [
        ("code_mortis.feature", None),
        ("code_mortis.only_here", None),
        ("backend.code_mortis.only_here", "backend/code_mortis/only_here.py"),
        ("backend.code_mortis.credential_settings", None),
    ]


def test_python_absolute_imports_skip_shadowed_nested_modules():
    payload = request({
        "module.py": "",
        "module/nested.py": "",
        "src/shadowed/__init__.py": "",
        "shadowed/nested.py": "",
        "unshadowed/nested.py": "",
        "main.py": "import module, module.nested, shadowed.nested, unshadowed.nested\n",
    })
    result = validate_result(payload, extract(payload))
    assert [(item.specifier, item.target_path) for item in result.imports] == [
        ("module", "module.py"),
        ("module.nested", None),
        ("shadowed.nested", None),
        ("unshadowed.nested", "unshadowed/nested.py"),
    ]


@pytest.mark.parametrize("text", ["def café():\n    pass", "\ufeffdef café():\r\n    pass\r\n", "\n\ndef café():\n    pass\n"])
def test_exact_utf8_and_line_ranges(text):
    payload = request({"main.py": text})
    result = validate_result(payload, extract(payload))
    symbol = result.symbols[0]
    assert symbol.name == "café"
    assert text.encode()[symbol.start_byte:symbol.end_byte].decode().startswith("def café")
    assert symbol.end_line == payload.files[0].source().count(b"\n") + (not text.endswith("\n"))


@pytest.mark.parametrize("extension", ["jsx", "tsx"])
@pytest.mark.parametrize("markup", ["<h2>Limits & rules</h2>", "<>café & té</>",
                                   "<div>A & <b>B & C</b></div>", "<h2>&amp; &#38; &unknown; &</h2>"])
def test_jsx_literal_ampersands_preserve_original_definition_ranges(extension, markup):
    source = f"export function Section() {{\r\n  return {markup};\r\n}}\r\n"
    payload = request({f"section.{extension}": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed" and result.files[0].reason is None
    symbol = next(item for item in result.symbols if item.name == "Section")
    assert source.encode()[symbol.start_byte:symbol.end_byte].decode() == source.removeprefix("export ").rstrip("\r\n")
    assert result.files[0].blob_sha == blob_sha(source.encode())


@pytest.mark.parametrize("source", [
    "function Broken() { return <h2>{a & }</h2>; }",
    "function Broken() { return <h2>Limits & rules{</h2>; }",
    "function Section() { return <h2>Limits & rules</h2>; }\nconst broken = ;",
    "function Broken() { return value & ; }",
])
def test_jsx_ampersand_recovery_keeps_real_syntax_errors_partial(source):
    payload = request({"section.tsx": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial" and result.files[0].reason == "syntax_error"
    assert not any(item.name == "Broken" for item in result.symbols)


@pytest.mark.parametrize("extension", ["jsx", "tsx"])
@pytest.mark.parametrize("markup", ['<Link to="/?a=1&b=2">café</Link>',
                                   '<Link to="/?review=running&review=queued&review=blocked" />',
                                   "<a title='A&B' data-x=\"1&2\">Limits & rules</a>",
                                   '<a href="/?a=1&amp;b=2" title="&#38; &more">x</a>',
                                   '<a title="A &" data-x="&">x</a>', "<a title='A&B {x}'>x</a>"])
def test_jsx_attribute_ampersands_preserve_original_definition_ranges(extension, markup):
    source = f"export function Section() {{\r\n  return {markup};\r\n}}\r\n"
    payload = request({f"section.{extension}": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed" and result.files[0].reason is None
    symbol = next(item for item in result.symbols if item.name == "Section")
    assert source.encode()[symbol.start_byte:symbol.end_byte].decode() == source.removeprefix("export ").rstrip("\r\n")


@pytest.mark.parametrize("source", [
    'function Broken() { return <a href="/?a=1&b=2" title={a & }>x</a>; }',
    'function Broken() { return <a href="/?a=1&b=2>x</a>; }',
    'function Section() { return <a href="/?a=1&b=2">x</a>; }\nconst broken = ;',
])
def test_jsx_attribute_ampersand_recovery_keeps_real_syntax_errors_partial(source):
    payload = request({"section.tsx": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial" and result.files[0].reason == "syntax_error"
    assert not any(item.name == "Broken" for item in result.symbols)


def test_jsx_attribute_recovery_never_rewrites_code_past_the_attribute():
    source = 'function F(){ return <p>a = "b & c</p>; } const ok = x && y; const s = "z";'
    payload = request({"a.jsx": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed" and any(item.name == "F" for item in result.symbols)


def test_template_escape_recovery_keeps_line_breaks():
    source = "type Id = `\\\n${string}`;\nexport function after() {}\n"
    payload = request({"a.ts": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed"
    assert next(item for item in result.symbols if item.name == "after").start_line == 3


def test_jsx_attribute_recovery_keeps_import_specifiers_after_mixed_quotes():
    source = "import a from \"./x=\"; import b from './&'; const el = <a title='A&B'/>; import c from \"./c\";"
    payload = request({"a.tsx": source})
    result = validate_result(payload, extract(payload))
    assert {item.specifier for item in result.imports} == {"./x=", "./&", "./c"}


def test_ambiguous_jsx_recovery_keeps_parser_warning():
    payload = request({"section.tsx": "function Section() { return <>café & té\r\n& more</>; }"})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial" and result.files[0].reason == "syntax_error"


# Valid syntax that the pinned grammars reject: each case must parse and keep its own facts.
@pytest.mark.parametrize(("path", "gap", "symbols", "imports"), [
    ("a.ts", 'export type * from "./types";', set(), {"./types"}),
    ("a.ts", 'export type * as ns from "./types";', set(), {"./types"}),
    ("a.ts", "export default function (a: string): void;\nexport default function (a: any) {}", set(), set()),
    ("a.ts", 'export interface Base extends Other, import("./x").B { m(): void }', {"Base"}, set()),
    ("a.ts", 'declare module "m" {\n  export interface T {}\n  global {\n    function g(): void;\n  }\n}', {"T"}, set()),
    ("a.ts", 'declare module "m" {\n  global {\n    var x: number;\n  }\n}', set(), set()),
    ("a.ts", "export type Id<X extends string> = `\\0${X}\\\\${string}`;", {"Id"}, set()),
    ("a.tsx", "export interface Z<\n  /** c */\n  out O = unknown,\n  in out I extends O = O,\n> { m(): O }", {"Z"}, set()),
    ("a.ts", "export interface N { abstract?: boolean; declare: string }", {"N"}, set()),
    ("a.js", "export class Ctl {\n  #abort\n\n  [k] = null\n  run() {}\n}", {"Ctl", "run"}, set()),
    ("a.ts", "export interface A<out> { x: out }\nexport interface B<out T> { y: T }", {"A", "B"}, set()),
    ("a.js", 'const _null = 1;\nexport { _null as null };\nexport { a as default } from "./b";', set(), {"./b"}),
    ("a.py", "lazy import json\nlazy from .b import c", set(), {"json", ".b"}),
    ("a.py", "def gen[T = int, *Ts = *tuple[int], **P = [int]](x: T) -> T:\n    return x\nclass Box[T = int]:\n    pass",
     {"gen", "Box"}, set()),
    ("a.c", "int f(void) { auto y = 1; return y; }", {"f"}, set()),
    ("a.cpp", "struct S { void f(this S& self) {} };\nint g() { if consteval { return 1; } if !consteval { return 2; } return 0; }",
     {"S", "f", "g"}, set()),
    ("a.rs", 'unsafe extern "C" {\n    pub safe fn abs(x: i32) -> i32;\n    safe static X: i32;\n}', set(), set()),
    ("Main.java", "import module java.base;\nimport java.util.List;\npublic class Main {}", {"Main"},
     {"import module java.base;", "import java.util.List;"}),
])
def test_grammar_gap_recovery_parses_valid_syntax_and_keeps_facts(path, gap, symbols, imports):
    comment = "#" if path.endswith(".py") else "//"
    source = f"{comment} café\r\n{gap}\r\n"
    payload = request({path: source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed" and result.files[0].diagnostic is None
    assert symbols <= {item.name for item in result.symbols}
    assert {item.specifier for item in result.imports} == imports


@pytest.mark.parametrize(("path", "source"), [
    ("a.py", "lazy import json\ndef broken(:\n    pass"),
    ("a.py", "def broken[T = ](x):\n    pass"),
    ("a.ts", "interface Broken<out O O2> {}"),
    ("a.ts", 'export type * from "./types";\nconst broken = ;'),
    ("a.tsx", 'function Broken() { return <a title="A&B" x={ & }>x</a>; }'),
    ("a.cpp", "int broken() { if consteval return 1; }"),
    ("a.c", "int broken(void) { auto = 1; }"),
    ("Main.java", "import module java.base\npublic class Broken {}"),
    ("a.ts", 'f(a, import("x").);\nfunction Broken() {}'),
    ("a.ts", "function Broken<in T>(x: T) {}"),
    ("a.ts", "function Broken() { global { var x = 1 } }"),
    ("a.ts", "interface Broken { abstract?: }"),
    ("a.ts", "type Broken = `\\0${`;"),
    ("a.ts", "export default function (: void;\nfunction Broken() {}"),
    ("a.js", "export { a as null null };\nfunction Broken() {}"),
    ("a.js", "class Broken {\n  #abort\n  [k] = \n}"),
    ("a.py", "lazy from os import *\ndef broken(): pass"),
    ("a.rs", 'extern "C" { safe fn abs(x: i32) -> i32; }\nfn broken() {}'),
    ("a.rs", 'unsafe extern "C" { safe pub fn abs(x: i32) -> i32; }\nfn broken() {}'),
    ("a.rs", 'unsafe extern "C" { pub fn abs(x: i32) safe -> i32; }\nfn broken() {}'),
    ("a.cpp", "void broken(this) {}"),
    ("a.cpp", "int broken() { if !\nconsteval { return 1; } return 0; }"),
    ("a.ts", "export default function (a: string): void ]]] ;\nfunction Broken() {}"),
    ("a.ts", "export default function ( import x from './hidden' ) ;\nfunction Broken() {}"),
    ("a.ts", "interface Broken<in in T> {}"),
    ("Main.java", "public class Broken { void f() {\n    import module a.b;\n} }"),
])
def test_grammar_gap_recovery_keeps_real_syntax_errors_partial(path, source):
    payload = request({path: source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial" and result.files[0].reason == "syntax_error"


def test_grammar_gap_recovery_handles_an_error_root():
    payload = request({"a.tsx": 'a="&' * 10})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial"


@pytest.mark.parametrize("extension", ["ts", "tsx"])
def test_inline_import_types_preserve_definitions_ranges_and_runtime_calls(extension):
    source = '''import { helper } from "./helper";
interface Box { warnings?: import("./schema").Warning[]; }
type Alias = import("./schema").Warning[];
export function create(value: import("./schema").Warning[]) {
  const ref = useRef<import("./schema").Box | null>(null,);
  return helper(value);
}
export const callback = (value: import("./schema").Warning[]) => helper(value);
const lazy = import("./runtime").then(load);
'''.replace("\n", "\r\n")
    payload = request({f"café.{extension}": source, "helper.ts": "export function helper(value: unknown) {}"})
    result = validate_result(payload, extract(payload))
    file = result.files[0]
    assert file.status == "parsed" and file.diagnostic is None
    assert file.unresolved_calls == 5
    assert file.blob_sha == blob_sha(source.encode())
    assert [(item.specifier, item.target_path) for item in result.imports] == [("./helper", "helper.ts")]
    symbols = {item.name: item for item in result.symbols if item.file_path == file.path}
    assert set(symbols) == {"Box", "Alias", "create", "callback"}
    raw = source.encode()
    for name, prefix in [("Box", b"interface Box"), ("Alias", b"type Alias"),
                         ("create", b"function create"), ("callback", b"callback =")]:
        symbol = symbols[name]
        assert symbol.start_byte == raw.index(prefix)
        assert name.encode() in raw[symbol.start_byte:symbol.end_byte]
    assert b'import("./schema")' in raw[symbols["create"].start_byte:symbols["create"].end_byte]


@pytest.mark.parametrize("extension", ["ts", "tsx"])
@pytest.mark.parametrize("source", [
    'type X = import("m",).A[];',
    'interface Box { value?: import("m" extra).A[]; }',
    'interface Box { value?: import("m").; }',
    'function broken() { return useRef<import("m").T | null>(,); }',
    'function broken() { const value = import("m").T[]; }',
    'const text = \'import("m").T[]\'; function broken() { return value + ; }',
    '/* import("m").T[] */ function broken() { return value + ; }',
])
def test_import_type_recovery_does_not_accept_malformed_calls_or_runtime_syntax(extension, source):
    result = validate_result(payload := request({f"bad.{extension}": source}), extract(payload))
    assert result.files[0].status == "partial" and result.files[0].diagnostic is not None
    assert not any(item.name == "broken" for item in result.symbols)


def test_c_optional_expression_and_node_api_macro_preserve_all_source_facts():
    source = '''/* café */
#include "node_api.h"
static int valid_path(int value) {
  if (value
#ifdef _WIN32
      || windows_check()
#endif
  ) return accept();
  return reject();
}
NAPI_MODULE_INIT() {
#ifdef _WIN32
  windows_init();
#endif
  return exports;
}
'''.replace("\n", "\r\n")
    payload = request({"main.c": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "parsed" and result.files[0].diagnostic is None
    assert result.files[0].unresolved_calls == 4
    assert [item.name for item in result.symbols] == ["valid_path"]
    symbol = result.symbols[0]
    assert source.encode()[symbol.start_byte:symbol.end_byte].decode() == source[source.index("static int"):source.index("\r\nNAPI_MODULE_INIT")]
    assert [item.specifier for item in result.imports] == ['#include "node_api.h"\r\n']


@pytest.mark.parametrize("source", [
    'int f() { return a\n#ifdef X\n ||\n#endif\n b; }',
    'int f() { return a\n#ifdef X\n || broken +\n#endif\n ; }',
    '#include "node_api.h"\nNAPI_MODULE_INIT() { return exports }',
    '#include "node_api.h"\nNAPI_MODULE_INIT() { const x = ; return exports; }',
    'NAPI_MODULE_INIT() { return exports; }',
    'const char *s = "#include \\"node_api.h\\"";\nNAPI_MODULE_INIT() { return exports; }',
    '/* #include "node_api.h" */\nNAPI_MODULE_INIT() { return exports; }',
    '#include "node_api.h"\nOTHER_MODULE_INIT() { return exports; }',
    'NAPI_MODULE_INIT() {}\n#include <node_api.h>',
    '#include <node_api.h>\n#undef NAPI_MODULE_INIT\nNAPI_MODULE_INIT() {}',
    '#include <node_api.h>\n# undef NAPI_MODULE_INIT // comment\nNAPI_MODULE_INIT() {}',
    '#include <node_api.h>\n#define NAPI_MODULE_INIT() x\nNAPI_MODULE_INIT() {}',
    '#include <node_api.h>\nNAPI_MODULE_INIT() {}\nNAPI_MODULE_INIT() {}',
    'int f() { return a\n#ifdef X\n || b\n#else\n || bad +\n#endif\n ; }',
])
def test_c_recovery_preserves_errors_in_optional_branches_and_macro_bodies(source):
    payload = request({"bad.c": source})
    result = validate_result(payload, extract(payload))
    assert result.files[0].status == "partial" and result.files[0].diagnostic is not None


@pytest.mark.parametrize("source", ["const café = ;\n", "function broken() {\n"])
def test_partial_files_record_first_error_location_without_source_text(source):
    payload = request({"problem.ts": source})
    result = validate_result(payload, extract(payload))
    diagnostic = result.files[0].diagnostic
    assert diagnostic is not None
    prefix = source.encode()[:diagnostic.start_byte]
    assert diagnostic.line == prefix.count(b"\n") + 1
    assert diagnostic.column == len(prefix.rsplit(b"\n", 1)[-1]) + 1
    assert "café" not in diagnostic.model_dump_json()
    assert result.files[0].status == "partial"


@pytest.mark.parametrize("patch", [{"line": 100}, {"column": 100}, {"start_byte": 999}])
def test_parser_diagnostic_location_is_validated_against_exact_source(patch):
    payload = request({"problem.ts": "const café = ;\n"})
    result = extract(payload).model_dump()
    result["files"][0]["diagnostic"].update(patch)
    with pytest.raises(ValueError, match="diagnostic does not match source"):
        validate_result(payload, CodeGraphResult.model_validate(result))


def test_exclusions_invalid_encoding_multi_imports_aliases_and_ambiguous_targets():
    payload = request({
        "a.py": "import one as first, two\nfrom .target import x as y\n",
        "target.py": "x = 1\n", "bad.py": b"\xff", "binary.bin": b"\xff", "empty.py": "",
        "use.ts": "import x from './bad.py';\nimport y from './same';\nimport z from '@app/target';\nexport const x = 1;\n",
        "same.ts": "", "same.js": "",
    }).model_dump()
    payload["files"].append(dict(path="hidden.py", blob_sha="c" * 40, size_bytes=99999999, exclusion="excluded"))
    payload = CodeGraphRequest.model_validate(payload)
    result = validate_result(payload, extract(payload))
    assert [i.specifier for i in result.imports if i.file_path == "a.py"] == ["one", "two", ".target"]
    assert [i.target_path for i in result.imports if i.file_path == "use.ts"] == [None, None, None]
    files = {i.path: i for i in result.files}
    assert files["bad.py"].reason == "invalid_encoding"
    assert files["binary.bin"].status == "unsupported"
    assert files["hidden.py"].status == "excluded"
    assert files["empty.py"].line_count == 0


def test_grouped_go_and_empty_js_imports_preserve_other_facts():
    modules = [f"example.com/company/project/packages/module{i}" for i in range(50)]
    source = 'package example\nimport "fmt"\nimport (\n' + "".join(
        f' p{i} "{module}"\n' for i, module in enumerate(modules)
    ) + ')\nimport `os`\nfunc main() {}\n'
    assert len(source) > 2000
    payload = request({"main.go": source, "empty.js": 'import "";\nexport * from \'\';\n',
                       "good.py": "def good():\n    pass\n"})
    result = validate_result(payload, extract(payload))
    assert all(file.status == "parsed" for file in result.files)
    assert {symbol.name for symbol in result.symbols} == {"main", "good"}
    assert [item.specifier for item in result.imports if item.file_path == "main.go"] == ["fmt", *modules, "os"]
    assert [item.specifier for item in result.imports if item.file_path == "empty.js"] == ['""', "''"]
    assert all(item.provenance == "unresolved" and item.target_path is None for item in result.imports)


@pytest.mark.parametrize("change", [
    {"blob_sha": "0" * 40}, {"size_bytes": 4}, {"content_base64": "$$"},
    {"content_base64": None}, {"exclusion": "excluded"}, {"exclusion": "file_too_large", "content_base64": None},
    {"path": "../escape.py"}, {"path": ".git/config"},
])
def test_source_manifest_rejected(change):
    data = request().model_dump()
    data["files"][0].update(change)
    with pytest.raises(ValueError):
        CodeGraphRequest.model_validate(data)


def test_limits_before_transfer(monkeypatch):
    data = request().model_dump()
    for change in [{"files": data["files"] * (MAX_FILES + 1)}, {"schema_version": "next"}, {"extractor_version": "next"}]:
        with pytest.raises(ValueError):
            CodeGraphRequest.model_validate(data | change)
    with pytest.raises(ValueError):
        request({"big.py": b"a" * (MAX_FILE_BYTES + 1)})
    with pytest.raises(ValueError, match="source byte limit"):
        request({f"{i}.py": b"a" * MAX_FILE_BYTES for i in range(9)})
    monkeypatch.setattr(transport, "MAX_REQUEST_BYTES", 1)
    with pytest.raises(ValueError, match="transport limit"):
        transport.extract(request())


@pytest.mark.parametrize("field,value", [("repository_id", 2), ("commit_sha", "c" * 40),
                                         ("extractor_version", "wrong"), ("policy_digest", "d" * 64)])
def test_untrusted_identity(field, value):
    payload = request()
    result = extract(payload).model_dump()
    result[field] = value
    with pytest.raises(ValueError, match="identity"):
        validate_result(payload, CodeGraphResult.model_validate(result))


@pytest.mark.parametrize("mutation", ["path", "blob", "size", "lines", "range", "name", "language", "status", "missing", "kind"])
def test_untrusted_file_and_fact_claims(mutation):
    payload = request()
    result = extract(payload).model_dump()
    if mutation == "path":
        result["files"][0]["path"] = "other.py"
        result["symbols"][0]["file_path"] = "other.py"
    elif mutation in {"blob", "size", "lines", "language", "status"}:
        key, value = {"blob": ("blob_sha", "c" * 40), "size": ("size_bytes", 99),
                      "lines": ("line_count", 99), "language": ("language", "rust"),
                      "status": ("status", "unsupported")}[mutation]
        result["files"][0][key] = value
    elif mutation == "range":
        result["symbols"][0]["start_line"] = 2
    elif mutation == "kind":
        result["symbols"][0]["kind"] = "invented_kind"
    elif mutation == "name":
        result["symbols"][0]["name"] = "invented"
    else:
        result["files"] = []
        result["symbols"] = []
    with pytest.raises(ValueError):
        validate_result(payload, CodeGraphResult.model_validate(result))


def test_untrusted_import_resolution():
    payload = request({"a.py": "from .b import value\n", "b.py": "", "c.py": ""})
    result = extract(payload).model_dump()
    result["imports"][0]["target_path"] = "c.py"
    with pytest.raises(ValueError, match="target"):
        validate_result(payload, CodeGraphResult.model_validate(result))


def test_python_module_index_is_bounded_for_deep_untrusted_trees():
    deep = "/".join(["a"] * MAX_MODULE_PARTS)
    chain = [f"{deep[:index * 2]}__init__.py" for index in range(MAX_MODULE_PARTS + 1)]
    assert python_module_targets(["pkg/__init__.py", "pkg/mod.py", *chain, f"{deep}/x.py"]) == {}
    # Depth below the bound still resolves; excluded non-Python paths do not count.
    assert python_module_targets(["pkg/mod.py", f"node_modules/{deep}/x.js"]) == {"pkg.mod": "pkg/mod.py"}


def test_python_module_index_skips_non_ascii_module_names():
    assert python_module_targets(["\uff4dod.py", "caf\u00e9.py", "mod.py"]) == {"mod": "mod.py"}


def test_python_module_shadowing_is_independent_of_input_order():
    paths = ["x/__init__.py", "src/x/__init__.py", "src/x/y/__init__.py", "src/x/y/z.py", "x/y.py", "pkg/a/b.py"]
    expected = python_module_targets(paths)
    for shift in range(len(paths)):
        assert python_module_targets(paths[shift:] + paths[:shift]) == expected
