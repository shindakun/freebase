"""Reference solution. Validates check.py. Not part of the seed."""
import os
import re
from pathlib import Path

ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
REF = re.compile(r"\$\$|\$\{([^}]*)\}")


class ParseError(Exception):
    def __init__(self, message, path, lineno):
        super().__init__(f"{path}:{lineno}: {message}")
        self.path = path
        self.lineno = lineno


class CycleError(Exception):
    pass


def unquote(v, path, n):
    out, i, body = [], 0, v[1:-1]
    while i < len(body):
        c = body[i]
        if c == "\\":
            if i + 1 >= len(body) or body[i + 1] not in ESC:
                raise ParseError("bad escape", path, n)
            out.append(ESC[body[i + 1]])
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse(path, data, stack):
    path = Path(path).resolve()
    if path in stack:
        raise CycleError(str(path))
    section = ""
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            data.setdefault(section, {})
            continue
        key, eq, value = line.partition("=")
        if not eq or not key.strip():
            raise ParseError("bad line", str(path), n)
        key, value = key.strip().lower(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = unquote(value, str(path), n)
        if section == "" and key == "include":
            parse(path.parent / value, data, stack + [path])
            continue
        data.setdefault(section, {})[key] = value


def load(path):
    data = {}
    parse(path, data, [])
    done = {}

    def resolve(sec, key, seen):
        if (sec, key) in done:
            return done[(sec, key)]
        if (sec, key) in seen:
            raise CycleError(f"{sec}.{key}")
        raw = data[sec][key]

        def sub(m):
            if m.group(0) == "$$":
                return "$"
            ref = m.group(1)
            if ref.startswith("env:"):
                return os.environ.get(ref[4:], "")
            if "." in ref:
                s, _, k = ref.rpartition(".")
                if k.lower() in data.get(s, {}):
                    return resolve(s, k.lower(), seen | {(sec, key)})
                raise KeyError(ref)
            k = ref.lower()
            for s in (sec, ""):
                if k in data.get(s, {}):
                    return resolve(s, k, seen | {(sec, key)})
            raise KeyError(ref)

        done[(sec, key)] = REF.sub(sub, raw)
        return done[(sec, key)]

    out = {s: {k: resolve(s, k, frozenset()) for k in keys} for s, keys in data.items()}
    return {s: v for s, v in out.items() if s or v}
