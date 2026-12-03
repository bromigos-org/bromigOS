"""YAML in and out for business manifests and the files rendered from them.

    load(text)              (value, lines): the document, and {path: line number} for messages
    dump(value, …)          block-style YAML text, the way the lab repository writes it by hand
    canonical(value)        the same, with every mapping's keys sorted: what diffs compare

Reading uses PyYAML's safe loader, made strict: one document, string keys only, and no key
twice in a mapping (PyYAML alone keeps the last one silently). YAML's merge key (`<<: *a`,
`<<: [*a, *b]`) is read as Helm reads it: the merged mappings' keys where the mapping doesn't
set them itself. Writing is our own, because
two readers must agree on every file: PyYAML, and the control repository's small parser,
which takes a subset of YAML (mappings, lists of plain values, strings, numbers, true and
false). `subset=True` writes only that subset, and says where a value falls outside it.
"""
import re

import yaml

__all__ = ["YamlError", "RenderError", "load", "dump", "canonical", "path_text"]


class YamlError(ValueError):
    """The text isn't YAML we accept. `line` is 1-based, or None."""

    def __init__(self, message, line=None, path=None):
        self.line, self.path, self.problem = line, path, message
        super().__init__((f"line {line}: " if line else "") + (f"{path_text(path)}: " if path else "") + message)


class RenderError(ValueError):
    """A value can't be written in the form a reader needs."""


def path_text(path):
    """("lab", "lane", "runners") → "lab.lane.runners"; list indexes as [0]."""
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (("." if out else "") + str(part))
    return out or "(top)"


MERGE = "tag:yaml.org,2002:merge"


def _walk(node, path, lines, inside=frozenset()):
    if id(node) in inside:
        raise YamlError("an alias (*) refers to a value it is part of", node.start_mark.line + 1, path or None)
    lines.setdefault(path, node.start_mark.line + 1)
    inside = inside | {id(node)}
    if isinstance(node, yaml.MappingNode):
        seen = set()
        merged = []
        for key, value in node.value:
            if isinstance(key, yaml.ScalarNode) and key.tag == MERGE:
                # YAML's merge key (`<<: *a`, `<<: [*a, *b]`), as Helm and PyYAML read it: the
                # mappings' keys come in where this mapping doesn't set them itself
                parts = value.value if isinstance(value, yaml.SequenceNode) else [value]
                if not parts or not all(isinstance(m, yaml.MappingNode) for m in parts):
                    raise YamlError("a merge key (<<) takes a mapping, or a list of mappings (such as *anchor)",
                                    key.start_mark.line + 1, path or None)
                merged += parts
                continue
            if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                raise YamlError(f"keys must be plain words (quote {key.value!r} if it is one)",
                                key.start_mark.line + 1, path or None)
            if key.value in seen:
                raise YamlError("appears twice", key.start_mark.line + 1, path + (key.value,))
            seen.add(key.value)
            _walk(value, path + (key.value,), lines, inside)
        for m in merged:              # after this mapping's own keys: their lines are the ones kept
            _walk(m, path, lines, inside)
    elif isinstance(node, yaml.SequenceNode):
        for i, item in enumerate(node.value):
            _walk(item, path + (i,), lines, inside)


def load(text):
    """(value, {path tuple: line}). YamlError with a line number for anything we refuse."""
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.MarkedYAMLError as e:
        mark = e.problem_mark or e.context_mark
        raise YamlError(e.problem or str(e), mark.line + 1 if mark else None) from None
    except yaml.YAMLError as e:
        raise YamlError(str(e)) from None
    if node is None:
        return None, {}
    lines = {}
    _walk(node, (), lines)
    loader = yaml.SafeLoader(text)
    try:
        value = loader.get_single_data()
    except yaml.YAMLError as e:      # pragma: no cover - compose accepted it
        raise YamlError(str(e)) from None
    finally:
        loader.dispose()
    return value, lines


# ------------------------------------------------------------------ writing
_MINI_KEY = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")       # what the control repository's parser reads
_PLAIN_KEY = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_./-]*$")
_PLAIN_START_FORBIDDEN = set("[]{}&*!|>%@`\"'#,?-:.~ ")
_SPECIAL = set("[]{},#")


def _plain_ok(text):
    if not text or text != text.strip() or text[0] in _PLAIN_START_FORBIDDEN:
        return False
    if any(c in _SPECIAL for c in text) or ": " in text or text.endswith(":") or "://" in text:
        return False
    if any(ord(c) < 32 or c == "\x7f" for c in text):
        return False
    try:
        return yaml.safe_load(text) == text      # never a string another reader takes for a number or a bool
    except yaml.YAMLError:
        return False


def _quote(text, where, subset):
    if any(ord(c) < 32 or c == "\x7f" for c in text):
        if subset:
            raise RenderError(f"{path_text(where)}: control characters (such as new lines) can't be written here")
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _scalar(value, where, subset):
    if value is None:
        if subset:
            raise RenderError(f"{path_text(where)}: an empty value (null) can't be written here")
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if subset:
            raise RenderError(f"{path_text(where)}: only whole numbers can be written here")
        return repr(value)
    if isinstance(value, str):
        return value if _plain_ok(value) else _quote(value, where, subset)
    raise RenderError(f"{path_text(where)}: {type(value).__name__} values can't be written")


def _key(key, where, subset):
    if not isinstance(key, str):
        raise RenderError(f"{path_text(where)}: keys must be strings")
    if subset:
        if not _MINI_KEY.match(key) or yaml.safe_load(key) != key:
            raise RenderError(f"{path_text(where + (key,))}: a key here is a plain word (letters, digits, _ . -) "
                              "that no reader takes for a number or true/false")
        return key
    if _PLAIN_KEY.match(key) and _plain_ok(key.lstrip(".") or "x"):
        return key
    return _quote(key, where, False)


def _is_scalar(v):
    return v is None or isinstance(v, (bool, int, float, str))


def _emit(value, indent, where, out, subset, flow, notes):
    pad = " " * indent
    if isinstance(value, dict):
        for k, v in value.items():
            here = where + (k,)
            for line in (notes or {}).get(here, ()):
                out.append(f"{pad}# {line}" if line else f"{pad}#")
            key = _key(k, where, subset)
            if isinstance(v, dict):
                if not v:
                    if subset:
                        raise RenderError(f"{path_text(here)}: an empty mapping can't be written here")
                    out.append(f"{pad}{key}: {{}}")
                else:
                    out.append(f"{pad}{key}:")
                    _emit(v, indent + 2, here, out, subset, flow, notes)
            elif isinstance(v, list):
                if not v:
                    out.append(f"{pad}{key}: []")
                elif flow and all(_is_scalar(i) for i in v) and flow(here):
                    out.append(f"{pad}{key}: [" + ", ".join(_scalar(i, here + (n,), subset) for n, i in enumerate(v)) + "]")
                else:
                    out.append(f"{pad}{key}:")
                    _emit(v, indent + 2, here, out, subset, flow, notes)
            else:
                out.append(f"{pad}{key}: {_scalar(v, here, subset)}")
    elif isinstance(value, list):
        for n, item in enumerate(value):
            here = where + (n,)
            if isinstance(item, (dict, list)):
                if subset:
                    raise RenderError(f"{path_text(here)}: a list here may hold plain values only")
                if not item:
                    out.append(f"{pad}- " + ("{}" if isinstance(item, dict) else "[]"))
                    continue
                sub = []
                _emit(item, indent + 2, here, sub, subset, flow, notes)
                first = sub[0]
                sub[0] = pad + "- " + first[indent + 2:]
                out.extend(sub)
            else:
                out.append(f"{pad}- {_scalar(item, here, subset)}")
    else:
        out.append(pad + _scalar(value, where, subset))


def dump(value, header=None, notes=None, subset=False, flow=None):
    """Block-style YAML. header: comment lines on top. notes: {path tuple: [comment lines]}
    above that key. flow(path) → True writes that list of plain values inline ([a, b])."""
    out = [f"# {line}" if line else "#" for line in (header or [])]
    if isinstance(value, dict) and not value:
        if subset:
            raise RenderError("an empty mapping can't be written here")
        out.append("{}")
    else:
        _emit(value, 0, (), out, subset, flow, notes)
    return "\n".join(out) + "\n"


def _sorted(value):
    if isinstance(value, dict):
        return {k: _sorted(value[k]) for k in sorted(value, key=str)}
    if isinstance(value, list):
        return [_sorted(v) for v in value]
    return value


def canonical(value):
    """The text two equal values share, whatever order or comments their files had."""
    if value is None:
        return ""
    return dump(_sorted(value))
