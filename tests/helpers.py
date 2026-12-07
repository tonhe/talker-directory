"""Shared helpers: fixture loading, temp builds and a small schema checker."""
import copy
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build  # noqa: E402

FAMILIES = os.path.join(ROOT, "data", "families.json")


def fixture(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f:
        return json.load(f)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def all_up(talkers=None):
    """The fixture feed plus every host of every visible talker, so all are online.
    talkers defaults to the fixture archive."""
    active = fixture("active.json")
    for t in (talkers or fixture("talkers.json"))["talkers"]:
        if t.get("hide"):
            continue
        for h in t.get("hosts", []):
            active["talkers"].append({"name": t["name"], "hostname": h["hostname"],
                                      "port": h.get("port")})
    return active


class TempBuild:
    """A throwaway output directory with its own merges file."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="talkerdir-test-")
        self.merges = os.path.join(self.dir, "merges.json")
        self.set_merges({})

    def set_merges(self, merges):
        with open(self.merges, "w", encoding="utf-8") as f:
            json.dump(merges, f)

    def run(self, talkers=None, active=None, force=False):
        talkers = copy.deepcopy(talkers if talkers is not None else fixture("talkers.json"))
        active = copy.deepcopy(active if active is not None else fixture("active.json"))
        return build.build(talkers, active, os.path.join(self.dir, "out"),
                           families_path=FAMILIES, merges_path=self.merges, force=force)

    def path(self, *parts):
        return os.path.join(self.dir, "out", *parts)

    def talker(self, tid):
        return load_json(self.path("talkers", tid + ".json"))

    def snapshot(self):
        out = {}
        base = self.path()
        for dirpath, _, files in os.walk(base):
            for name in files:
                p = os.path.join(dirpath, name)
                with open(p, "rb") as f:
                    out[os.path.relpath(p, base)] = f.read()
        return out

    def cleanup(self):
        shutil.rmtree(self.dir)


def check_schema(value, schema, where="$"):
    """Check the subset of JSON Schema the contracts use. Returns a list of errors."""
    errors = []
    types = schema.get("type")
    if types is not None:
        types = types if isinstance(types, list) else [types]
        ok = {
            "string": isinstance(value, str),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "null": value is None,
            "object": isinstance(value, dict),
            "array": isinstance(value, list),
        }
        if not any(ok[t] for t in types):
            return [f"{where}: {value!r} is not {types}"]
    if "const" in schema and value != schema["const"]:
        errors.append(f"{where}: {value!r} != {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} not in {schema['enum']}")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        errors.append(f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing {key}")
        for key, sub in value.items():
            if key in props:
                errors += check_schema(sub, props[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}: unexpected {key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += check_schema(item, schema["items"], f"{where}[{i}]")
    return errors


def schema(name):
    return load_json(os.path.join(ROOT, "schema", name))
