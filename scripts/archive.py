"""Persist job batches and merge editable tracker fields."""
import argparse
import csv
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


HUMAN = ("interest", "notes", "application", "application_date")
FIELDS = (
    "key", "source", "id", "url", "title", "company", "location", "category",
    "posted", "captured_at", "salary", "headcount", "application_volume",
    "decision", "priority", "tags", "reason", "possible_reposts", "jd_file",
    "delivered_at", *HUMAN,
)
DANGEROUS = ("=", "+", "-", "@", "\t", "\r", "\n")


def stable_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def fingerprint(value):
    return hashlib.sha256(stable_json(value).encode()).hexdigest()


def normalize(value):
    return " ".join(str(value).casefold().split())


def normalize_url(url):
    parts = urlsplit(url)
    retained = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"ref", "tracking"}
    ]
    return urlunsplit((
        parts.scheme.lower(), parts.netloc.lower(),
        parts.path.rstrip("/") or "/", urlencode(sorted(retained)), "",
    ))


def identity(job):
    source = normalize(job["source"])
    aliases = []
    if job.get("id"):
        aliases.append((source, "id", str(job["id"]).strip()))
    if job.get("url"):
        aliases.append((source, "url", normalize_url(job["url"])))
    if not aliases:
        values = job.get("import_fields") or {
            field: job.get(field, "") for field in ("title", "company", "location", "posted", "salary", "jd")
        }
        aliases.append((source, "import", {normalize(k): normalize(v) for k, v in values.items()}))
    return [fingerprint(alias) for alias in aliases]


def write_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def snapshot(path):
    return path.read_bytes() if path.exists() else None


def escape_cell(value):
    value = "" if value is None else str(value)
    return "'" + value if value.startswith(DANGEROUS) else value


def read_manual(jobs, tracker):
    if tracker is None:
        return
    reader = csv.DictReader(io.StringIO(tracker.decode("utf-8-sig"), newline=""))
    if not {"key", *HUMAN}.issubset(reader.fieldnames or []):
        raise ValueError("jobs.csv must retain the key and manual columns")
    seen = set()
    for row in reader:
        key = row["key"]
        if key in seen:
            raise ValueError(f"Duplicate key in jobs.csv: {key}")
        seen.add(key)
        if key in jobs:
            for field in HUMAN:
                previous = jobs[key].get(field, "")
                value = row[field] or ""
                jobs[key][field] = previous if value == escape_cell(previous) else value


def apply_batch(state, batch):
    run = batch["run"]
    if not run.get("id") or not run.get("scope") or run.get("status") not in {"partial", "complete"}:
        raise ValueError("Run needs id, scope and partial/complete status")
    if run["status"] == "complete" and (run.get("pending") or run.get("cursor")):
        raise ValueError("Unfinished work requires partial status")
    previous = state["runs"].get(run["id"], {})
    if previous and previous["scope"] != run["scope"]:
        raise ValueError("A resumed run must use the same scope")
    if previous.get("status") == "complete" and run["status"] == "partial":
        raise ValueError("This run is already complete; start a new run for additional checks")
    aliases = state["aliases"]
    jobs = state["jobs"]
    keys = list(previous.get("keys", []))
    for incoming in batch["jobs"]:
        if not incoming.get("source") or not incoming.get("title"):
            raise ValueError("Each job needs source and title")
        matches = identity(incoming)
        known = {aliases[item] for item in matches if item in aliases}
        if incoming.get("key"):
            if incoming["key"] not in jobs:
                raise ValueError("Unknown local key")
            known.add(incoming["key"])
        if len(known) > 1:
            raise ValueError(f"Conflicting job IDs or URLs for {incoming['title']}")
        key = next(iter(known), matches[0])
        old = jobs.get(key, {})
        if old.get("source") and normalize(old["source"]) != normalize(incoming["source"]):
            raise ValueError("A local key cannot change source")
        if old.get("id") and incoming.get("id") and str(old["id"]) != str(incoming["id"]):
            raise ValueError("One URL points to multiple source IDs; review manually")
        row = dict(old)
        row.update({k: v for k, v in incoming.items() if k not in (*HUMAN, "key", "delivered_at", "delivered_jd")})
        if incoming.get("jd_complete") is False and old.get("jd_complete"):
            row["archived_jd"] = old.get("jd") or old.get("archived_jd")
        if incoming.get("jd") and incoming["jd"] != old.get("jd"):
            row["jd_complete"] = incoming.get("jd_complete") is True
            row["requirements_verified"] = incoming.get("requirements_verified") is True
        if row.get("decision") == "recommended" and not (
            str(row.get("jd") or "").strip() and row.get("jd_complete") is True
            and row.get("requirements_verified") is True
        ):
            row["decision"] = "pending"
            row["reason"] = "缺完整 JD 或必須條件核實"
        jobs[key] = row
        for alias in matches:
            aliases[alias] = key
        if key not in keys:
            keys.append(key)
    state["runs"][run["id"]] = {**run, "keys": keys}
    state["current_run"] = run["id"]


def tracker_rows(jobs):
    signatures = {}
    for key, job in jobs.items():
        fields = tuple(normalize(job.get(name, "")) for name in ("company", "title", "location"))
        if all(fields):
            signatures.setdefault(fields, []).append(key)
    repeats = {
        key: ", ".join(other for other in keys if other != key)
        for keys in signatures.values() if len(keys) > 1 for key in keys
    }
    for key, job in jobs.items():
        jd = job.get("jd") or job.get("archived_jd")
        yield {
            **job, "key": key, "jd_file": f"jd/{key}.txt" if jd else "",
            "possible_reposts": repeats.get(key, ""),
        }


def save(root, state, original_tracker):
    tracker = root / "jobs.csv"
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()
    for job in tracker_rows(state["jobs"]):
        writer.writerow({field: escape_cell(job.get(field)) for field in FIELDS})
        if job["jd_file"]:
            with_source = f"{job.get('url', '')}\n{job.get('captured_at', '')}\n\n"
            path = root / job["jd_file"]
            contents = (with_source + (job.get("jd") or job["archived_jd"])).encode()
            if snapshot(path) != contents:
                write_atomic(path, contents)
    if snapshot(tracker) != original_tracker:
        raise ValueError("jobs.csv changed while processing; retry after saving your edits")
    write_atomic(root / "state.json", (stable_json(state) + "\n").encode())
    write_atomic(tracker, output.getvalue().encode("utf-8-sig"))


def report(state):
    run = state["runs"].get(state.get("current_run"))
    rows = {job["key"]: job for job in tracker_rows(state["jobs"])}
    relevant = run["keys"] if run else []
    recommended = [
        {field: rows[key].get(field) for field in FIELDS}
        for key in relevant
        if rows[key].get("decision") == "recommended" and not rows[key].get("delivered_at")
    ]
    recommended.sort(key=lambda row: (int(row["priority"] or 999), row["title"]))
    updated = [
        {field: rows[key].get(field) for field in FIELDS}
        for key in relevant
        if rows[key].get("delivered_at") and rows[key].get("jd_complete") is True
        and fingerprint(rows[key].get("jd")) != rows[key].get("delivered_jd")
    ]
    return {"run": run, "new_recommendations": recommended, "updates": updated}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for command in ("apply", "status", "report", "delivered", "sync"):
        sub = subcommands.add_parser(command)
        sub.add_argument("workspace", type=Path)
        if command == "apply":
            sub.add_argument("batch", type=Path)
        elif command == "delivered":
            sub.add_argument("keys", nargs="+")
    args = parser.parse_args()
    root = args.workspace
    state_path = root / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"jobs": {}, "runs": {}, "aliases": {}}
    tracker = snapshot(root / "jobs.csv")
    read_manual(state["jobs"], tracker)
    if args.command == "apply":
        apply_batch(state, json.loads(args.batch.read_text(encoding="utf-8-sig")))
    elif args.command == "status":
        print(json.dumps({**report(state), "stored_jobs": len(state["jobs"])}, ensure_ascii=False, indent=2))
        return
    elif args.command == "report":
        print(json.dumps(report(state), ensure_ascii=False, indent=2))
        return
    elif args.command == "delivered":
        from datetime import datetime, timezone
        for key in args.keys:
            job = state["jobs"][key]
            if job.get("decision") != "recommended" and not job.get("delivered_at"):
                raise ValueError("Only a recommendation or previously delivered update can be marked delivered")
            job["delivered_at"] = job.get("delivered_at") or datetime.now(timezone.utc).isoformat()
            job["delivered_jd"] = fingerprint(job.get("jd"))
    save(root, state, tracker)


if __name__ == "__main__":
    main()
