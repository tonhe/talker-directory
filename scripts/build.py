#!/usr/bin/env python3
"""Build the talker directory from moopet's talker archive and active-talker feed.

Python standard library only. Output is deterministic: the same inputs give the
same bytes, and files whose bytes would not change are left alone.
"""
import argparse
import copy
import datetime
import hashlib
import html
import json
import os
import re
import sys
import urllib.request

TALKERS_URL = "https://raw.githubusercontent.com/moopet/talker-archive-svelte/main/src/lib/data/talkers.json"
ACTIVE_URL = "https://talkers.moopet.net/api/active-talkers"
USER_AGENT = "talker-directory-build/1"
TIMEOUT = 60
SCHEMA_VERSION = 1

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMAIL = re.compile(r"(?:mailto:)?[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
MAILTO_A = re.compile(r"<a\b[^>]*href\s*=\s*[\"']?\s*mailto:[^>]*>(.*?)</a\s*>", re.I | re.S)
BR = re.compile(r"<br\s*/?\s*>", re.I)
TAG = re.compile(r"<[^>]*>")
SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,;:!?)])")


# ---------------------------------------------------------------- JSON and files

def dump(obj, sort_keys=False):
    """@brief Serialise obj as the site's canonical JSON text.
    @param obj the value to write
    @param sort_keys sort object keys when true, else keep insertion order
    @return 2-space indented UTF-8 text with a trailing newline"""
    return json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=sort_keys) + "\n"


def digest(obj):
    """@brief SHA-256 of obj's compact, key-sorted JSON, so key order never matters.
    @param obj the parsed source document
    @return the hex digest"""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path, default=None):
    """@brief Load a JSON file, or return default when it does not exist.
    @param path file to read
    @param default value returned for a missing file
    @return the parsed value"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_if_changed(path, text):
    """@brief Write text to path only when the bytes differ, creating parent directories.
    @param path destination file
    @param text full new contents
    @return True when the file was written"""
    data = text.encode("utf-8")
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return True


def fetch(url):
    """@brief GET url and parse its body as JSON.
    @param url the source address
    @return the parsed document"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------- cleaning

def _tidy_line(line):
    line = " ".join(line.split())
    return SPACE_BEFORE_PUNCT.sub(r"\1", line).strip()


def scrub(text):
    """@brief Remove email addresses from one line of text and tidy the spacing left behind.
    @param text the source string
    @return the cleaned string, possibly empty"""
    return _tidy_line(EMAIL.sub("", text))


def scrub_list(items):
    """@brief Scrub every string in a list, dropping non-strings and entries left empty.
    @param items the source value, expected to be a list
    @return a new list of non-empty strings in source order"""
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, str):
            item = scrub(item)
            if item:
                out.append(item)
    return out


def website(resources):
    """@brief Pick the first working website resource that is not a mail link.
    @param resources the talker's resources list
    @return the URL, or None"""
    if not isinstance(resources, list):
        return None
    for r in resources:
        if not isinstance(r, dict) or r.get("type") != "website" or r.get("broken"):
            continue
        url = r.get("url")
        if isinstance(url, str) and url.strip() and not url.strip().lower().startswith("mailto:") \
                and not EMAIL.search(url):
            return url.strip()
    return None


def clean_html(text):
    """@brief Turn an HTML fragment into plain text with no email addresses.
    @param text the source fragment
    @return plain text with single blank lines at most, or None when nothing is left"""
    if not isinstance(text, str):
        return None
    text = MAILTO_A.sub(r"\1", text)
    text = BR.sub("\n", text)
    text = html.unescape(TAG.sub("", text))
    lines = [scrub(line) for line in text.replace("\r", "\n").split("\n")]
    out = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) or None


# ---------------------------------------------------------------- mapping

def slugify(text):
    """@brief Lowercase text and join its alphanumeric runs with hyphens.
    @param text any string
    @return the slug, possibly empty"""
    return "-".join(re.findall(r"[a-z0-9]+", text.lower())) if isinstance(text, str) else ""


def as_int(value):
    """@brief Accept an int or a string of digits.
    @param value the source value
    @return the int, or None"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def host_key(host, port):
    return f"{host}:{'' if port is None else port}"


def source_hosts(t):
    """@brief The talker's hosts, lowercased, deduplicated and sorted, with protocols.
    @param t the source talker record
    @return a list of dicts with host, port, protocols (list) and blocked"""
    raw = [h for h in (t.get("hosts") or []) if isinstance(h, dict)
           and isinstance(h.get("hostname"), str) and h["hostname"].strip()]
    seen = {}
    for h in raw:
        key = (h["hostname"].strip().lower(), as_int(h.get("port")))
        entry = seen.setdefault(key, {"host": key[0], "port": key[1], "protocols": set(), "blocked": False})
        if h.get("secure"):
            entry["protocols"].add("tls")
        if h.get("web"):
            entry["protocols"].add("web")
        if h.get("blocked"):
            entry["blocked"] = True
    hosts = sorted(seen.values(), key=lambda e: (e["host"], e["port"] is not None, e["port"] or 0))
    if len(hosts) == 1:
        if t.get("ssh"):
            hosts[0]["protocols"].add("ssh")
        if t.get("ssl"):
            hosts[0]["protocols"].add("tls")
    for h in hosts:
        h["protocols"] = sorted(h["protocols"])
    return hosts


def codebase(t, families):
    name = t.get("codebase", t.get("codebast"))
    name = name.strip().lower() if isinstance(name, str) and name.strip() else None
    return {"name": name, "family": families.get(name) if name else None}


def notes_text(t):
    """@brief Build a talker's notes file: notes, then admin and coder names.
    @param t the source talker record
    @return the file text ending in a newline, or None when there is nothing to say"""
    body = []
    for key in ("notes", "note"):
        value = t.get(key)
        for item in (value if isinstance(value, list) else [value]):
            cleaned = clean_html(item)
            if cleaned:
                body.append(cleaned)
    names = []
    admins = scrub_list(t.get("admins")) + scrub_list(
        t.get("admin") if isinstance(t.get("admin"), list) else [t.get("admin")])
    if admins:
        names.append("Admins: " + ", ".join(admins))
    coders = scrub_list(t.get("coders"))
    if coders:
        names.append("Coders: " + ", ".join(coders))
    parts = ["\n".join(body)] if body else []
    if names:
        parts.append("\n".join(names))
    return "\n\n".join(parts) + "\n" if parts else None


# ---------------------------------------------------------------- ids and merges

def _name_key(name):
    return name.strip().lower() if isinstance(name, str) else ""


def _match_unique(wanted, ids):
    """@brief Pair each unmatched talker with a registry id where the pairing is unambiguous.
    @param wanted a dict of talker index to the set of candidate ids
    @param ids the list of ids so far, updated in place
    Only a talker with exactly one candidate, which no other talker also wants, is matched."""
    claims = {}
    for i, cands in wanted.items():
        for tid in cands:
            claims.setdefault(tid, []).append(i)
    for i in sorted(wanted):
        cands = wanted[i]
        if len(cands) == 1:
            tid = next(iter(cands))
            if len(claims[tid]) == 1:
                ids[i] = tid


def assign_ids(talkers, registry):
    """@brief Give each source talker a stable id, recording new and matched ones in the registry.
    @param talkers visible source talkers
    @param registry the id registry, updated in place. Entries of talkers not matched stay as they are.
    @return a list of ids parallel to talkers

    A talker keeps the registry id whose name and a host both match, then one whose name alone
    matches, then one sharing a host, the last two only when unambiguous. Otherwise it gets a new
    id that no registry entry has ever used, so a retired id is never handed to another talker."""
    names = [_name_key(t.get("name")) for t in talkers]
    hosts = [{host_key(h["host"], h["port"]) for h in source_hosts(t)} for t in talkers]
    ids = [None] * len(talkers)

    def free():
        used = set(ids)
        return {tid: entry for tid, entry in registry.items() if tid not in used}

    # Name and host together: several entries can match only with duplicate records, take the lowest id.
    for i in range(len(talkers)):
        for tid, entry in sorted(free().items()):
            if names[i] and _name_key(entry.get("name")) == names[i] and hosts[i] & set(entry.get("hosts", [])):
                ids[i] = tid
                break
    # Name alone (the talker moved), then host alone (the talker was renamed).
    for same in (lambda i, e: names[i] and _name_key(e.get("name")) == names[i],
                 lambda i, e: hosts[i] & set(e.get("hosts", []))):
        pool = free()
        _match_unique({i: {tid for tid, e in pool.items() if same(i, e)}
                       for i in range(len(talkers)) if ids[i] is None}, ids)

    for i, t in enumerate(talkers):
        if ids[i] is not None:
            continue
        taken = set(registry) | set(ids)
        base = slugify(t.get("slug")) or slugify(t.get("ewtooAbbr")) or slugify(t.get("name")) or "talker"
        tid = base
        if tid in taken:
            tid = None
            for h in source_hosts(t):
                label = next((lab for lab in slugify(h["host"].replace(".", " ")).split("-")
                              if lab and lab != base), None)
                if label:
                    tid = f"{base}-{label}"
                    break
            n = 2
            while tid is None or tid in taken:
                tid = f"{base}-{n}"
                n += 1
        ids[i] = tid
    for t, tid, keys in zip(talkers, ids, hosts):
        registry[tid] = {"name": t.get("name") if isinstance(t.get("name"), str) else "",
                         "hosts": sorted(keys)}
    return ids


def resolve_merges(merges, known):
    """@brief Resolve merge chains to their final target.
    @param merges mapping of from-id to to-id
    @param known every id that exists
    @return mapping of from-id to its final id
    @throws ValueError on an unknown id or a cycle"""
    if not isinstance(merges, dict):
        raise ValueError("merges.json must be an object")
    for a, b in merges.items():
        for x in (a, b):
            if x not in known:
                raise ValueError(f"merges.json names unknown id {x!r}")
    out = {}
    for start in merges:
        seen = [start]
        cur = merges[start]
        while cur in merges:
            if cur in seen:
                raise ValueError("merges.json has a cycle: " + " -> ".join(seen + [cur]))
            seen.append(cur)
            cur = merges[cur]
        out[start] = cur
    return out


# ---------------------------------------------------------------- build

def build(talkers_doc, active_doc, out_dir, families_path=None, merges_path=None, force=False):
    """@brief Rebuild every output under out_dir when either source changed.
    @param talkers_doc the parsed archive document
    @param active_doc the parsed active-talker feed
    @param out_dir the repository root (or a test directory)
    @param families_path codebase-to-family map, default out_dir/data/families.json
    @param merges_path hand-kept merges, default out_dir/data/merges.json
    @param force rebuild even when both sources are unchanged
    @return True when a build ran, False when the sources matched and nothing was written"""
    data_dir = os.path.join(out_dir, "data")
    families = read_json(families_path or os.path.join(data_dir, "families.json"), {})
    merges = read_json(merges_path or os.path.join(data_dir, "merges.json"), {})

    sums = {"talkers": digest(talkers_doc), "active": digest(active_doc)}
    sums_path = os.path.join(data_dir, "source", "sha256.json")
    if not force and read_json(sums_path) == sums:
        return False

    checked = active_doc.get("dateChecked") if isinstance(active_doc, dict) else None
    checked = checked if isinstance(checked, str) and checked else None
    today = checked[:10] if checked else datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    feed = set()
    for a in (active_doc.get("talkers") or []) if isinstance(active_doc, dict) else []:
        if isinstance(a, dict) and isinstance(a.get("hostname"), str):
            feed.add((a["hostname"].strip().lower(), as_int(a.get("port"))))

    src = talkers_doc.get("talkers") if isinstance(talkers_doc, dict) else talkers_doc
    visible = [t for t in (src or []) if isinstance(t, dict) and not t.get("hide")]

    registry = copy.deepcopy(read_json(os.path.join(data_dir, "ids.json"), {}))
    ids = assign_ids(visible, registry)
    resolved = resolve_merges(merges, set(registry))
    old_state = read_json(os.path.join(data_dir, "state.json"), {})
    state = {}

    def host_record(host, port, protocols, blocked):
        key = host_key(host, port)
        prev = old_state.get(key) or {}
        is_up = (host, port) in feed and not blocked
        rec = {"host": host, "port": port}
        if protocols:
            rec["protocols"] = list(protocols)
        last_up = checked if is_up and checked else prev.get("lastUp")
        rec.update({"status": "up" if is_up else "unknown",
                    "lastChecked": checked if is_up else None,
                    "lastUp": last_up,
                    "firstSeen": prev.get("firstSeen") or today})
        state[key] = {"firstSeen": rec["firstSeen"], "lastUp": last_up}
        return rec

    records, notes = {}, {}
    for t, tid in zip(visible, ids):
        records[tid] = {
            "id": tid,
            "name": t.get("name") if isinstance(t.get("name"), str) else "",
            "formerNames": scrub_list(t.get("aka")),
            "mergedInto": resolved.get(tid),
            "codebase": codebase(t, families),
            "description": clean_html(t.get("description")),
            "website": website(t.get("resources")),
            "opened": as_int(t.get("yearOpened")),
            "closed": as_int(t.get("yearClosed")),
            "hosts": [host_record(h["host"], h["port"], h["protocols"], h["blocked"])
                      for h in source_hosts(t)],
        }
        text = notes_text(t)
        if text:
            notes[tid] = text

    # Talkers that left the source keep their files; only status and merges move on.
    for tid in sorted(set(registry) - set(records)):
        old = read_json(os.path.join(out_dir, "talkers", tid + ".json"))
        if not isinstance(old, dict):
            continue
        old["mergedInto"] = resolved.get(tid)
        old["hosts"] = [host_record(h["host"], h["port"], h.get("protocols"), False)
                        for h in old.get("hosts", [])]
        records[tid] = old

    # Only talkers the feed saw up are published. An offline talker keeps its id in the
    # registry and its host history in state, so its file returns unchanged when it does.
    online = {tid for tid, r in records.items() if any(h["status"] == "up" for h in r["hosts"])}

    index = {"schemaVersion": SCHEMA_VERSION, "updated": checked, "talkers": [
        {"id": tid, "name": r["name"], "family": r["codebase"]["family"],
         "file": "talkers/%s.json" % tid,
         "notes": "notes/%s.md" % tid if tid in notes else None,
         "hosts": [{"host": h["host"], "port": h["port"], "lastUp": h["lastUp"]}
                   for h in r["hosts"] if h["status"] == "up"]}
        for tid, r in sorted(records.items()) if tid in online and r["mergedInto"] is None]}

    outputs = {os.path.join("talkers", tid + ".json"): dump(records[tid]) for tid in online}
    outputs.update({os.path.join("notes", tid + ".md"): text
                    for tid, text in notes.items() if tid in online})
    outputs["index.json"] = dump(index)
    outputs[os.path.join("data", "ids.json")] = dump(registry, sort_keys=True)
    outputs[os.path.join("data", "state.json")] = dump(state, sort_keys=True)
    outputs[os.path.join("data", "source", "sha256.json")] = dump(sums, sort_keys=True)
    for rel in sorted(outputs):
        write_if_changed(os.path.join(out_dir, rel), outputs[rel])
    remove_stale(out_dir, outputs)
    return True


def remove_stale(out_dir, outputs):
    """@brief Delete talker and note files this build did not write, such as an offline talker's.
    @param out_dir the repository root (or a test directory)
    @param outputs the relative paths this build wrote, mapped to their text
    @return nothing. Only talkers/*.json and notes/*.md are touched, never other files there."""
    for sub, suffix in (("talkers", ".json"), ("notes", ".md")):
        folder = os.path.join(out_dir, sub)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            rel = os.path.join(sub, name)
            path = os.path.join(folder, name)
            if name.endswith(suffix) and rel not in outputs and os.path.isfile(path):
                os.remove(path)


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the talker directory.")
    p.add_argument("--talkers", help="read the archive from this file instead of fetching it")
    p.add_argument("--active", help="read the active-talker feed from this file instead of fetching it")
    p.add_argument("--out", default=ROOT, help="output directory (default: the repository)")
    p.add_argument("--force", action="store_true", help="rebuild even when the sources are unchanged")
    args = p.parse_args(argv)
    talkers = read_json(args.talkers) if args.talkers else fetch(TALKERS_URL)
    active = read_json(args.active) if args.active else fetch(ACTIVE_URL)
    families = os.path.join(ROOT, "data", "families.json")
    changed = build(talkers, active, args.out, families_path=families,
                    merges_path=os.path.join(args.out, "data", "merges.json"), force=args.force)
    print("built" if changed else "no change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
