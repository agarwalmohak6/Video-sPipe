"""WhatIfShorts V4. Read-only by default. An approval is for one private episode."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "private"
SCOPE = "one-private-v4-short"
PROFILE = {
    "spoken": "Conversational Hindi with familiar English words",
    "captions": "Short Hindi phrases, one highlighted word when useful",
    "duration_seconds": [40, 95],
    "max_wpm": 145,
    "final_hold_seconds": 1.15,
    "delivery": "Private V4 review only",
}
FORMATS = {
    "mechanism": ("puzzle", "constraint", "inside", "result", "return"),
    "reconstruction": ("puzzle", "rewind", "clue", "result", "return"),
    "map": ("puzzle", "locate", "change", "result", "return"),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def words(text):
    return " ".join(text.casefold().split())


def validate(cards):
    require(isinstance(cards, list) and cards, "Missing proposals")
    for field in ("id", "subject", "question", "lead", "reveal"):
        keys = [words(p[field]) for p in cards]
        require(len(keys) == len(set(keys)), "Repeated " + field)
    for p in cards:
        require(re.fullmatch(r"[a-z][a-z0-9-]*", p["id"]), "Bad proposal ID")
        profile(p)
        require(p["format"] in FORMATS, "Missing story structure")
        for field in ("genre", "subject", "visual", "reveal", "close", "why", "avoid"):
            require(len(p[field].strip()) > 5, "Incomplete " + field)
        require(p["question"].endswith("?") and p["lead"].endswith("?"), "Need a question")
        refs = p["sources"]
        urls, orgs = set(), set()
        for category, org, url, locator in refs.values():
            parts = urlsplit(url)
            require(parts.scheme == "https" and parts.hostname and locator.strip(), "Check reference")
            require(category in {"primary", "study", "reporting", "report"}, "Unknown source type")
            urls.add((parts.hostname, parts.path, parts.query))
            orgs.add(words(org))
        require(len(urls) == len(refs), "Duplicate reference URL")
        require(len(orgs) >= 2, "Needs another source organization")
        require(len(set(p["core"])) >= 2 and set(p["core"]) <= p["claims"].keys(), "Check core claims")
        evidence = set()
        for key, (claim, *ids) in p["claims"].items():
            require(claim.strip() and ids and set(ids) <= refs.keys(), "Missing support for " + key)
            if key in p["core"]:
                evidence.update(ids)
        require(len({refs[i][1] for i in evidence}) >= 2, "Cross-check the central answer")
        require(any(refs[i][0] in {"primary", "study"} for i in evidence), "Primary source needed")
    return cards


def long_cut(p):
    return p.get("profile") == "guddu"


def profile(p):
    if long_cut(p):
        from guddu import PROFILE as documentary
        return documentary
    require(p.get("profile", "classic") == "classic", "Unknown V4 profile")
    return PROFILE


def proposals():
    # Keep the original digest for previously prepared classic episodes.
    cards = read(ROOT / "pitches.json")
    for p in cards:
        require(re.fullmatch(r"[a-z][a-z0-9-]*", p["id"]), "Bad proposal ID")
        receipt = WORK / p["id"] / "approval.json"
        if "profile" not in p and not (receipt.is_file() and read(receipt).get("digest") == digest(p)):
            p["profile"] = "guddu"
    for path in sorted(WORK.glob("*/proposal.json")):
        p = read(path)
        require(p["id"] == path.parent.name, "Private proposal folder mismatch")
        p.setdefault("profile", "guddu")
        cards.append(p)
    return validate(cards)


def choose(key):
    p = next((p for p in proposals() if key == p["id"]), None)
    require(p is not None, "Choose an ID from list")
    return p


def digest(p):
    payload = [p, profile(p), FORMATS[p["format"]], SCOPE]
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def history():
    entries = read(ROOT / "history.json")
    for path in WORK.glob("*/delivered.json"):
        row = read(path).get("history")
        if row:
            entries.append(row)
    return entries


def rank(cards, used):
    """History in release order. Exact repeats excluded. Penalize consecutive formats and genres."""
    seen = {words(row[f]) for row in used for f in ("id", "subject", "reveal")}
    available = [p for p in cards if not seen.intersection(words(p[f]) for f in ("id", "subject", "reveal"))]
    def penalty(p):
        return sum((3 - i) * (2 * (p["genre"] == h["genre"]) + (p["format"] == h["format"]))
                   for i, h in enumerate(reversed(used[-3:])))
    return sorted(available, key=penalty)


def gate(p, approval):
    require(approval.get("decision") == "approved" and approval.get("scope") == SCOPE,
            "Explicit approval for one private V4 Short is required")
    require(approval.get("id") == p["id"] and approval.get("digest") == digest(p),
            "Approval belongs to a different proposal or revision")
    require(approval.get("by") == "user" and bool(approval.get("reply", "").strip()),
            "Record the actual approval from the user")
    date.fromisoformat(approval["date_ist"])


def authorized(p):
    require(p in rank([p], history()), "Already delivered. Pick a fresh premise.")
    directory = WORK / p["id"]
    receipt = directory / "approval.json"
    require(receipt.is_file(), "HOLD. Ask the user to approve this specific proposal first.")
    gate(p, read(receipt))
    require(not (directory / "delivered.json").exists(), "Already delivered")
    return directory


def prepare(p):
    directory = authorized(p)
    path = directory / "brief.json"
    require(not path.exists(), "Brief already exists. Continue in the same project.")
    write(path, {"digest": digest(p), "proposal": p, "profile": profile(p),
                 "story_order": FORMATS[p["format"]]})
    return path


def record(p, directory, delivery):
    """Register verified private delivery. Keep the same ID retired across workspaces."""
    from finishing import inspect
    report = inspect(p, directory)
    cover_hash = (report["cover_sha256"] if "cover_sha256" in report
                  else read(directory / "edit.json")["hashes"]["cover.jpg"])
    require(delivery.get("remote_sha256") == report["sha256"] and
            delivery.get("remote_cover_sha256") == cover_hash,
            "Verify both Drive checksums first")
    require(delivery.get("shared") is False and delivery.get("watched") is True,
            "Check private access and watch the exported film first")
    date.fromisoformat(delivery["date_ist"])
    entry = {k: p[k] for k in ("id", "subject", "reveal", "genre", "format")}
    entry["date_ist"] = delivery["date_ist"]
    if long_cut(p):
        write(directory / "delivered.json", dict(delivery, history=entry))
        return "Recorded private documentary locally."
    entries = read(ROOT / "history.json")
    require(p in rank([p], entries), "Already recorded")
    staged = ROOT / "history.json.tmp"
    write(staged, entries + [entry])
    staged.replace(ROOT / "history.json")
    write(directory / "delivered.json", delivery)
    return "Recorded. Commit history.json on the V4 branch only."


def show(p):
    print(p["id"], "·", p["genre"], "·", digest(p))
    for k in ("question", "visual", "reveal", "close", "avoid"):
        print(p[k])
    for key, (fact, *refs) in p["claims"].items():
        print(" ", key, fact, "[" + ", ".join(refs) + "]")
    for key, (_, org, url, locator) in p["sources"].items():
        print(" ", key, org, url, locator)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "list", "pitch", "prepare", "assemble", "inspect", "record"))
    parser.add_argument("id", nargs="?")
    args = parser.parse_args()
    cards = proposals()
    if args.action == "check":
        print(len(cards), "proposals,", sum(len(p["claims"]) for p in cards),
              "linked claims. Source content requires editorial review.")
        return
    if args.action == "list":
        for p in rank(cards, history()):
            print(p["id"], "·", p["genre"], "·", p["question"])
        return
    p = next((p for p in cards if args.id == p["id"]), None)
    require(p is not None, "Choose an ID from list")
    if args.action == "pitch":
        show(p)
    elif args.action == "prepare":
        print(prepare(p))
    else:
        directory = authorized(p)
        require(read(directory / "brief.json")["digest"] == digest(p), "Stale brief")
        from finishing import assemble, inspect
        if args.action == "record":
            print(record(p, directory, read(directory / "delivery.json")))
        else:
            print(assemble(p, directory) if args.action == "assemble" else inspect(p, directory))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, IndexError, TypeError, OSError) as error:
        raise SystemExit(str(error)) from None
