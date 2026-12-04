"""Read the parts of Clausewitz text needed to index and patch local data."""

from dataclasses import dataclass
from pathlib import Path
import re


TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\#[^\r\n]*|[{}]|[=<>!?]+|[^\s{}=<>!?#"]+|[^\s]')
DATE = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?\Z")


def read(path):
    raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def unquote(value):
    if isinstance(value, str) and value.startswith('"') and value.endswith('"'):
        return re.sub(r'\\(["\\])', r'\1', value[1:-1])
    return value


def quote(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


@dataclass
class Entry:
    key: str
    value: object
    start: int
    end: int
    value_start: int


@dataclass
class Block:
    entries: list
    atoms: list
    end: int

    def all(self, key):
        return [entry for entry in self.entries if entry.key == key]

    def one(self, key):
        return next((entry for entry in reversed(self.entries) if entry.key == key), None)

    def get(self, key, default=None):
        entry = self.one(key)
        return entry.value if entry else default

    def walk(self):
        for entry in self.entries:
            yield entry
            if isinstance(entry.value, Block):
                yield from entry.value.walk()


def parse(source, vdf=False):
    tokens = [m for m in TOKEN.finditer(source) if not m[0].startswith("#")]
    operators = {"=", "==", "<", ">", "<=", ">=", "!=", "?="}

    def block(index, nested=False):
        entries, atoms = [], []
        while index < len(tokens):
            token = tokens[index]
            if token[0] == "}":
                if not nested:
                    raise ValueError(f"unexpected closing brace at {token.start()}")
                return Block(entries, atoms, token.start()), index + 1
            if token[0] == "{":
                value, index = block(index + 1, True)
                atoms.append(value)
            elif vdf and index + 1 < len(tokens):
                start = tokens[index + 1]
                if start[0] == "{":
                    value, index = block(index + 2, True)
                elif start[0] == "}":
                    raise ValueError(f"missing VDF value at {token.start()}")
                else:
                    value, index = unquote(start[0]), index + 2
                entries.append(Entry(unquote(token[0]), value, token.start(), tokens[index - 1].end(), start.start()))
            elif index + 1 < len(tokens) and tokens[index + 1][0] in operators:
                if index + 2 >= len(tokens) or tokens[index + 2][0] == "}":
                    raise ValueError(f"missing value for {token[0]} at {token.start()}")
                start = tokens[index + 2]
                if start[0] == "{":
                    value, index = block(index + 3, True)
                else:
                    value, index = unquote(start[0]), index + 3
                entries.append(Entry(unquote(token[0]), value, token.start(), tokens[index - 1].end(), start.start()))
            else:
                atoms.append(unquote(token[0]))
                index += 1
        if nested:
            raise ValueError("unclosed brace")
        return Block(entries, atoms, len(source)), index

    return block(0)[0]


def load(path):
    try:
        return parse(read(path), vdf=Path(path).suffix.lower() in {".vdf", ".acf"})
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def replace(source, edits):
    for start, end, value in sorted(edits, reverse=True):
        source = source[:start] + value + source[end:]
    return source
