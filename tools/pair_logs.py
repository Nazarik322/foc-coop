"""Offline analysis of explicitly supplied FoC gameplay exports."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
import json
import lzma
from pathlib import Path
import re
import zipfile
import zlib


LIMIT = 16 * 1024 * 1024
MEMBERS = {"game.log", "session.txt", "team.log"}
PREFIX = re.compile(r"^(?:\[?\s*\d{1,12}\s*ms(?:\s+t\d+)?\]?\s*)?")
BUILD = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}(?: Dev(?: (?:Trace|Campaign|Team)(?: Restart-Fuse Test \d{1,3})?)?)?")
SESSION = re.compile(r"session=([0-9]{8}-[0-9]{6}-[0-9]{1,10})")
DECLARED_EVENTS = re.compile(r"Game events: ([0-9]{1,9}) / elapsed ms: [0-9]{1,12}")
RUN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z "
                 r"(?:session=[0-9]{8}-[0-9]{6}-[0-9]{1,10} )?"
                 r"run=([0-9a-f]{32}) player=[0-4] part=[0-9]{1,5}(?: |$)")
MAP = re.compile(r"L[0-9][A-Za-z0-9_]{0,90}")
INTEGER = re.compile(r"-?[0-9]{1,10}")
COUNTS = re.compile(r"[0-9]{1,10}(?:,[0-9]{1,10}){5}")
MASK = re.compile(r"[0-9a-fA-F]{1,8}")
OP = re.compile(r"(?:Tn)?Seq(?:Act|Event)_[A-Za-z0-9_]{1,70}")
MAX_EXAMPLES = 200
EVENT_FIELDS = {"local", "carried", "pawn", "boxes", "hidden", "instances", "baseline", "count",
                "mirrored", "pending", "total", "ambiguous", "fields", "watch", "index", "at_limit",
                "members", "roster", "crates", "classReady", "actions", "scene"}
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
    ("load_roster", r"waitguest: Steam roster confirmed "),
    ("load_wait_player_id", r"ready: waiting for PlayerID, Steam load ack "),
    ("wrong_map", r"sync: drop=wrong_map "),
    ("inventory", r"activity: inventory event="),
    ("equipment", r"activity: equipment role="),
    ("fuse_op", r"activity: fuse_op "),
    ("fuse_scan", r"activity: fuse_scan "),
    ("fuse", r"activity: fuse "),
    ("hud", r"(?:hudscan|title|chapter):"),
    ("transition", r"(?:stream|rally|rescue|reconcile|leash|kmirror|tpfollow):"),
    ("marker", r"(?:markers?:|sync: markers |kismet: SeqAct_TnObjectiveMarker)"),
    ("tutorial_crash_guard", r"guard: LookInversionTutorial\b"),
    ("exception", r"(?:EXCEPTION|exception) "),
)
EVENT = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in EVENTS), re.IGNORECASE)


def fields(line):
    """Scan once and keep duplicate fields indeterminate."""
    result = {}
    for token in line.split():
        key, sep, value = token.partition("=")
        if sep:
            result[key] = value if key not in result else ""
    return result


def number(values, name):
    value = values.get(name, "")
    return int(value) if INTEGER.fullmatch(value) else None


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
    events: dict = field(default_factory=lambda: defaultdict(lambda: deque(maxlen=MAX_EXAMPLES)))
    totals: Counter = field(default_factory=Counter)
    per_epoch: dict = field(default_factory=lambda: defaultdict(Counter))
    incomplete_metadata: bool = False
    warnings: list = field(default_factory=list)

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)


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
    declared_events = None
    for member in ("session.txt", "team.log"):
        raw_metadata = files.get(member, b"")
        metadata = raw_metadata.decode("utf-8-sig", "replace")
        if "\ufffd" in metadata or (raw_metadata and not raw_metadata.endswith((b"\n", b"\r"))):
            trace.incomplete_metadata = True
            trace.warnings.append("incomplete_" + member.split(".")[0] + "_metadata")
            if not raw_metadata.endswith((b"\n", b"\r")):
                metadata = metadata.rpartition("\n")[0]
        for line in metadata.splitlines():
            # A relay's session= in team.log is a local timestamp and PID.
            # Only an explicit session header or the consented run tag is shared.
            session = RUN.match(line) if member == "team.log" else SESSION.fullmatch(line)
            if member == "team.log" and " run=" in line and (not session or line.count(" run=") != 1):
                trace.incomplete_metadata = True
                trace.warn("malformed_run_metadata")
                continue
            if session:
                trace.sessions.add(session[1])
            if member == "session.txt":
                if line == "Team samples: incomplete":
                    trace.incomplete_metadata = True
                    trace.warn("team_samples_incomplete")
                if line == "Network log: incomplete":
                    trace.warn("network_log_incomplete")
                if line.startswith("Game events:"):
                    declared = DECLARED_EVENTS.fullmatch(line)
                    if not declared or declared_events is not None:
                        trace.incomplete_metadata = True
                        trace.warn("malformed_event_count")
                    else:
                        declared_events = int(declared[1])
                for prefix, values in (("Game build: ", metadata_builds), ("Game variant: ", metadata_variants)):
                    if line.startswith(prefix) and BUILD.fullmatch(line[len(prefix):]):
                        values.add(line[len(prefix):])
    observed_events = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        if not raw:
            continue
        line = PREFIX.sub("", raw, count=1)
        if line == "limit reached":
            trace.warn("collector_limit_reached")
            continue
        if line == "incomplete final line":
            trace.warn("unterminated_final_line")
            continue
        observed_events += 1
        if line.startswith("partyui: build ") and BUILD.fullmatch(line[15:]):
            trace.builds.add(line[15:])
        if line.startswith("sync: audit="):
            parse_snapshot(trace, line, role)
            continue
        match = EVENT.match(line)
        if not match:
            continue
        name = match.lastgroup
        values = fields(line)
        epoch = number(values, "epoch" if "epoch" in values else "load")
        mission = line.split()[1] if name == "load_wait" else values.get("map", "")
        seq = number(values, "seq")
        event = {"type": name, "line": lineno, "epoch": epoch, "seq": seq if seq and seq > 0 else None}
        if MAP.fullmatch(mission):
            event["mission"] = mission
            if epoch and epoch > 0:
                trace.maps[epoch].add(mission.casefold())
        for key in values:
            if key not in EVENT_FIELDS:
                continue
            value = number(values, key)
            if value is not None:
                event[key] = value
        if name == "fuse_op" and OP.fullmatch(values.get("op", "")):
            event["op"] = values["op"]
        trace.events[name].append(event)
        trace.totals[name] += 1
        if epoch and epoch > 0:
            trace.per_epoch[epoch][name] += 1
    if declared_events is not None and declared_events != observed_events:
        trace.incomplete_metadata = True
        trace.warn("event_count_mismatch")
    if not trace.builds:
        trace.builds = metadata_variants or metadata_builds
    if ((metadata_variants and metadata_variants != trace.builds) or
            any(version != base and not version.startswith(base + " ")
                for base in metadata_builds for version in trace.builds)):
        trace.incomplete_metadata = True
        trace.warnings.append("build_metadata_conflict")
    if not trace.builds:
        trace.warnings.append("build_unavailable")
    if not trace.snapshots:
        trace.warnings.append("expected_snapshot_role_missing")
    return trace


def parse_snapshot(trace, line, role):
    values = fields(line)
    kind = values.get("audit")
    epoch, seq = number(values, "epoch"), number(values, "seq")
    if epoch is None or seq is None or epoch <= 0 or seq <= 0:
        return
    if kind == "guest_wait" and role == "guest":
        trace.waiting.add((epoch, seq))
        return
    if kind != ("host" if role == "host" else "guest_accepted"):
        return
    key = epoch, seq
    row = {name: number(values, name) for name in FIELDS}
    # StoryPacket sends a revision followed by five event counters. A
    # shortened record cannot establish equality with a complete snapshot.
    counts = values.get("counts", "")
    row["counts"] = counts if COUNTS.fullmatch(counts) else None
    sent = values.get("acceptedMask", "")
    if role == "host":
        row["any_send_accepted"] = bool(int(sent, 16)) if MASK.fullmatch(sent) else None
    mission = values.get("map", "")
    if MAP.fullmatch(mission):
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
    shared_session = (len(host.sessions) == 1 and host.sessions == guest.sessions
                      and not host.incomplete_metadata and not guest.incomplete_metadata)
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
    by_epoch = {"host": host.per_epoch, "guest": guest.per_epoch}
    for role, trace in (("host", host), ("guest", guest)):
        report["events"][role] = {
            "counts": dict(trace.totals),
            "recent_by_type": {name: list(items)[-limit:] for name, items in trace.events.items()} if limit else {},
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
            role: dict(events.get(epoch, {})) for role, events in by_epoch.items()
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
    if not 0 <= args.limit <= MAX_EXAMPLES:
        parser.error(f"--limit must be 0..{MAX_EXAMPLES}")
    traces = {}
    for role in ("host", "guest"):
        try:
            traces[role] = parse(read_export(getattr(args, role)), role)
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError,
                EOFError, zlib.error, lzma.LZMAError):
            print(json.dumps({"error": "unreadable_or_unsupported_export", "role": role}))
            return 2
    print(json.dumps(compare(traces["host"], traces["guest"], args.limit), indent=2))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
