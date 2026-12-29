"""Offline analysis of explicitly supplied FoC gameplay exports."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import zipfile
import zlib


LIMIT = 16 * 1024 * 1024
MEMBERS = {"game.log", "session.txt", "team.log"}
PREFIX = re.compile(r"^(?:\[?\s*\d{1,12}\s*ms(?:\s+t\d+)?\]?\s*)?")
BUILD = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}(?: Dev(?: (?:Trace|Campaign|Team)(?: Restart-Fuse Test \d{1,3})?)?)?")
SESSION = re.compile(r"\d{8}-\d{6}-\d{1,10}")
RUN = re.compile(r"[0-9a-f]{32}")
MAP = r"L\d[A-Za-z0-9_]{0,90}"
FIELDS = ("release", "obj", "markers", "actions", "chapter", "anim")
EVENTS = (
    ("checkpoint_restart", r"waitguest: full party respawn"),
    ("checkpoint_input", r"autorestart: Enter"),
    ("same_map_game_replaced", r"waitguest: game replaced "),
    ("level_restart", r"(?:restart|waitguest): (?:restart level|full level restart)\b"),
    ("load_wait", r"waitguest: L\d"),
    ("load_release", r"waitguest: host released"),
    ("load_abort", r"waitguest: abort"),
    ("load_confirmed", r"sync: guest load confirmed"),
    ("fuse_op", r"activity: fuse_op "),
    ("fuse_scan", r"activity: fuse_scan "),
    ("fuse", r"activity: fuse "),
    ("hud", r"(?:hudscan|title|chapter):"),
    ("transition", r"(?:stream|rally|rescue|reconcile|leash|kmirror|tpfollow):"),
    ("marker", r"(?:markers?:|sync: markers |kismet: SeqAct_TnObjectiveMarker)"),
    ("tutorial_crash_guard", r"guard: LookInversionTutorial\b"),
    ("exception", r"(?:EXCEPTION|exception) "),
)
EVENTS = [(name, re.compile(pattern, re.IGNORECASE)) for name, pattern in EVENTS]


def field_value(line, name, pattern):
    match = re.search(r"(?:^|\s)" + name + r"=(" + pattern + r")(?=\s|$)", line)
    return match[1] if match else None


def number(line, name):
    value = field_value(line, name, r"-?\d{1,10}")
    return int(value) if value is not None else None


def read_export(path):
    if path.suffix.casefold() != ".zip":
        with path.open("rb") as stream:
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("input_too_large")
        return {"game.log": data}
    with zipfile.ZipFile(path) as archive:
        entries = [item for item in archive.infolist() if item.filename in MEMBERS]
        if len({item.filename for item in entries}) != len(entries):
            raise ValueError("duplicate_zip_member")
        if sum(item.file_size for item in entries) > LIMIT:
            raise ValueError("input_too_large")
        return {item.filename: archive.read(item) for item in entries}


@dataclass
class Trace:
    builds: set = field(default_factory=set)
    sessions: set = field(default_factory=set)
    maps: dict = field(default_factory=lambda: defaultdict(set))
    snapshots: dict = field(default_factory=dict)
    ambiguous: set = field(default_factory=set)
    waiting: set = field(default_factory=set)
    events: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def parse(files, role):
    trace = Trace()
    data = files.get("game.log", b"")
    if not data.strip():
        trace.warnings.append("game_log_missing_or_empty")
    text = data.decode("utf-8-sig", errors="replace")
    if "\ufffd" in text:
        trace.warnings.append("invalid_utf8")
    if data and not data.endswith((b"\n", b"\r")):
        trace.warnings.append("unterminated_final_line")
        text = text.rsplit("\n", 1)[0] if "\n" in text else ""
    metadata_builds, metadata_variants = set(), set()
    for member in ("session.txt", "team.log"):
        for line in files.get(member, b"").decode("utf-8-sig", "replace").splitlines():
            # A relay's session= in team.log is a local timestamp and PID.
            # Only an explicit session header or the consented run tag is shared.
            session = (field_value(line, "run", RUN.pattern) if member == "team.log"
                       else field_value(line, "session", SESSION.pattern))
            if session:
                trace.sessions.add(session)
            if member == "session.txt":
                for prefix, values in (("Game build: ", metadata_builds), ("Game variant: ", metadata_variants)):
                    if line.startswith(prefix) and BUILD.fullmatch(line[len(prefix):]):
                        values.add(line[len(prefix):])
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = PREFIX.sub("", raw, count=1)
        if line == "limit reached":
            trace.warnings.append("collector_limit_reached")
            continue
        if line.startswith("partyui: build ") and BUILD.fullmatch(line[15:]):
            trace.builds.add(line[15:])
        if line.startswith("sync: audit="):
            parse_snapshot(trace, line, role)
            continue
        for name, pattern in EVENTS:
            if not pattern.match(line):
                continue
            epoch = number(line, "epoch")
            if epoch is None:
                epoch = number(line, "load")
            mission = field_value(line, "map", MAP)
            if name == "load_wait":
                candidate = line.split()[1]
                mission = candidate if re.fullmatch(MAP, candidate) else None
            if mission and epoch and epoch > 0:
                trace.maps[epoch].add(mission.casefold())
            seq = number(line, "seq")
            event = {"type": name, "line": lineno, "epoch": epoch, "seq": seq if seq and seq > 0 else None}
            if mission:
                event["mission"] = mission
            for key in ("local", "carried", "pawn", "boxes", "hidden", "instances", "baseline", "count",
                        "mirrored", "pending", "total", "ambiguous", "fields", "watch", "index", "at_limit"):
                value = number(line, key)
                if value is not None:
                    event[key] = value
            op = field_value(line, "op", r"(?:Tn)?Seq(?:Act|Event)_[A-Za-z0-9_]{1,70}")
            if name == "fuse_op" and op:
                event["op"] = op
            trace.events.append(event)
            break
    if not trace.builds:
        trace.builds = metadata_variants or metadata_builds
    if not trace.builds:
        trace.warnings.append("build_unavailable")
    if not trace.snapshots:
        trace.warnings.append("expected_snapshot_role_missing")
    return trace


def parse_snapshot(trace, line, role):
    kind = field_value(line, "audit", r"[a-z_]{1,24}")
    epoch, seq = number(line, "epoch"), number(line, "seq")
    if epoch is None or seq is None or epoch <= 0 or seq <= 0:
        return
    if kind == "guest_wait" and role == "guest":
        trace.waiting.add((epoch, seq))
        return
    if kind != ("host" if role == "host" else "guest_accepted"):
        return
    key = epoch, seq
    row = {name: number(line, name) for name in FIELDS}
    # StoryPacket sends a revision followed by five event counters. A
    # shortened record cannot establish equality with a complete snapshot.
    row["counts"] = field_value(line, "counts", r"\d{1,10}(?:,\d{1,10}){5}")
    sent = field_value(line, "acceptedMask", r"[\da-fA-F]{1,8}")
    if role == "host":
        row["any_send_accepted"] = bool(int(sent, 16)) if sent is not None else None
    mission = field_value(line, "map", MAP)
    if mission:
        trace.maps[epoch].add(mission.casefold())
    if key in trace.snapshots and trace.snapshots[key] != row:
        trace.ambiguous.add(key)
    trace.snapshots[key] = row


def compare(host, guest, limit):
    warnings = {"host": host.warnings, "guest": guest.warnings, "pair": []}
    pair = warnings["pair"]
    conflict = False
    if len(host.builds) != 1 or len(guest.builds) != 1:
        pair.append("single_build_not_established")
        conflict = len(host.builds) > 1 or len(guest.builds) > 1
    elif host.builds != guest.builds:
        pair.append("different_builds")
    if len(host.sessions) > 1 or len(guest.sessions) > 1:
        pair.append("multiple_sessions")
        conflict = True
    elif host.sessions and guest.sessions and host.sessions != guest.sessions:
        pair.append("different_sessions")
        conflict = True
    shared_session = len(host.sessions) == 1 and host.sessions == guest.sessions
    same_build = len(host.builds) == 1 and host.builds == guest.builds
    if not shared_session and not conflict:
        pair.append("session_unverified_candidate_matches_only")
    if not (host.snapshots.keys() & guest.snapshots.keys()):
        pair.append("no_shared_snapshot_keys")
    report = {
        "builds": {"host": sorted(host.builds), "guest": sorted(guest.builds)},
        "warnings": warnings,
        "correlation": "blocked" if conflict else "shared_session" if shared_session else "candidate",
        "time_alignment": "none",
        "epochs": [],
        "events": {},
    }
    by_epoch = {"host": defaultdict(Counter), "guest": defaultdict(Counter)}
    for role, trace in (("host", host), ("guest", guest)):
        grouped = defaultdict(list)
        for item in trace.events:
            grouped[item["type"]].append(item)
            by_epoch[role][item["epoch"]][item["type"]] += 1
        report["events"][role] = {
            "counts": {name: len(items) for name, items in grouped.items()},
            "recent_by_type": {name: items[-limit:] for name, items in grouped.items()} if limit else {},
        }
    if conflict:
        return report
    host_by_epoch, guest_by_epoch = defaultdict(dict), defaultdict(dict)
    for (epoch, seq), row in host.snapshots.items():
        host_by_epoch[epoch][seq] = row
    for (epoch, seq), row in guest.snapshots.items():
        guest_by_epoch[epoch][seq] = row
    for epoch in sorted(host_by_epoch.keys() | guest_by_epoch.keys()):
        left, right = host_by_epoch[epoch], guest_by_epoch[epoch]
        shared = left.keys() & right.keys()
        maps_host, maps_guest = host.maps[epoch], guest.maps[epoch]
        mission_ok = len(maps_host) == 1 and maps_host == maps_guest
        mission_conflict = bool(maps_host and maps_guest and not mission_ok) or max(len(maps_host), len(maps_guest)) > 1
        row = {
            "epoch": epoch, "host_missions": sorted(maps_host), "guest_missions": sorted(maps_guest),
            "host_logged": len(left), "guest_accepted_logged": len(right),
            "status": "mission_conflict" if mission_conflict else
            "no_shared_sequence" if not shared else
            "confirmed_key" if shared_session and mission_ok and same_build else "candidate_key",
        }
        report["epochs"].append(row)
        if mission_conflict:
            continue
        # Context counts describe what each PC logged. The two sides can
        # observe different event types and local/remote refer to different PCs.
        row["event_observations"] = {
            role: dict(events[epoch]) for role, events in by_epoch.items()
        }
        same = different = unknown = 0
        differences = []
        for seq in sorted(shared):
            if (epoch, seq) in host.ambiguous or (epoch, seq) in guest.ambiguous:
                unknown += 1
                continue
            changes = {key: [left[seq][key], right[seq][key]] for key in (*FIELDS, "counts")
                       if None not in (left[seq][key], right[seq][key]) and left[seq][key] != right[seq][key]}
            if changes:
                different += 1
                if len(differences) < limit:
                    differences.append({"seq": seq, "fields": changes})
            elif any(None in (left[seq][key], right[seq][key]) for key in (*FIELDS, "counts")):
                unknown += 1
            else:
                same += 1
        host_only = left.keys() - right.keys()
        guest_window = (min(right), max(right)) if right else None
        interior = sum(guest_window[0] <= seq <= guest_window[1] for seq in host_only) if guest_window else 0
        row.update(equal=same, different=different, incomplete_or_ambiguous=unknown,
                   differences=differences, only_host=len(host_only),
                   only_guest=len(right.keys() - left.keys()),
                   host_only_inside_guest_seq_window=interior,
                   host_only_any_send_accepted=sum(left[seq]["any_send_accepted"] is True for seq in host_only),
                   host_only_seen_waiting=sum((epoch, seq) in guest.waiting for seq in host_only),
                   only_host_examples=sorted(host_only)[:limit],
                   only_guest_examples=sorted(right.keys() - left.keys())[:limit])
    return report


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("guest", type=Path)
    parser.add_argument("--limit", type=int, default=20, help="maximum examples per section")
    args = parser.parse_args(argv)
    if not 0 <= args.limit <= 200:
        parser.error("--limit must be 0..200")
    traces = {}
    for role in ("host", "guest"):
        try:
            traces[role] = parse(read_export(getattr(args, role)), role)
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error):
            print(json.dumps({"error": "unreadable_or_unsupported_export", "role": role}))
            return 2
    print(json.dumps(compare(traces["host"], traces["guest"], args.limit), indent=2))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
