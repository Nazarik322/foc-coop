"""Offline analysis of explicitly supplied FoC gameplay exports."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime
import json
import lzma
from pathlib import Path
import re
import zipfile
import zlib


LIMIT = 16 * 1024 * 1024
MEMBERS = {"game.log", "session.txt", "team.log"}
PREFIX = re.compile(r"^(?:\[?\s*\d{1,12}\s*ms(?:\s+t\d+)?\]?\s*)?")
BAD_RECORD = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufffd]")
BUILD = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}(?: Dev(?: (?:Trace|Campaign|Team)(?: Restart-Fuse Test \d{1,3})?)?)?")
DECLARED_EVENTS = re.compile(r"Game events: ([0-9]{1,9}) / elapsed ms: [0-9]{1,12}")
DECLARED_TEAM = re.compile(r"Team rows: ([0-9]{1,9})")
# Match the complete consented row produced by the relay. The manager strips
# its writer-local session field. Older exports may still carry that field.
RUN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z "
                 r"(?:session=[0-9]{8}-[0-9]{6}-[0-9]{1,10} )?"
                 r"run=(?P<run>[0-9a-f]{32}) player=[0-4] part=[0-9]{1,5} "
                 r"tx=(?P<tx>[0-9]{1,10}) rx=(?P<rx>[0-9]{1,10}) "
                 r"steamDrops=(?P<steam>[0-9]{1,10}) localDrops=(?P<local>[0-9]{1,10}) "
                 r"chapter=(?:[0-9]|1[0-3]) mission=(?P<mission>[0-9]{1,9}) loaded=[01]"
                 r"(?: epoch=(?P<epoch>[0-9]{1,10}) seq=(?P<seq>[0-9]{1,10}) release=[01] "
                 r"obj=(?P<obj>-?[0-9]{1,3}) markers=(?P<markers>-?[0-9]{1,2}) "
                 r"actions=(?P<actions>-?[0-9]{1,3}) flags=[0-7])?")
# The only text fields emitted in event samples come from these fixed enums.
# Never echo a plausible-looking label supplied by the input itself.
STORY_MAPS = (
    "L01_TheExodus_BASE_m", "L02a_DefendTheArk_BASE_m", "L02b_DestroyAllMortars_BASE_m",
    "L03a_EyeOfTheStorm_BASE_m", "L03b_CutAndRun_BASE_m", "L04a_BridgeAssault_BASE_m",
    "L04b_StopTheTransport_BASE_m", "L04c_FlyingFortress_BASE_m", "L05_Soundwave_BASE_m",
    "L06_Megatron_BASE_m", "L08a_Starscream_BASE_m", "L08b_GrimlockSmash_BASE_m", "L09_FinalFight_BASE_m",
)
MAP_BY_NAME = {name.lower(): name for name in STORY_MAPS}
MAP_EVENTS = {"load_wait", "load_confirmed", "checkpoint_restart", "same_map_game_replaced"}
INTEGER = re.compile(r"-?[0-9]{1,10}")
COUNTS = re.compile(r"[0-9]{1,10}(?:,[0-9]{1,10}){5}")
MASK = re.compile(r"[0-9a-fA-F]{1,8}")
FUSE_OPS = frozenset((
    "SeqAct_GiveInventory_3285", "SeqAct_DestroyInventoryWeapons_6928",
    "SeqEvent_PlayerSpawned_11300", "SeqAct_Gate_7412", "SeqEvent_RemoteEvent_11319",
    "SeqEvent_RemoteEvent_14074", "TnSeqEvent_WalkToLocation_12493", "SeqAct_Interp_60",
))
MAX_EXAMPLES = 200
EVENT_FIELDS = {"local", "carried", "pawn", "boxes", "hidden", "instances", "baseline", "count",
                "mirrored", "pending", "total", "ambiguous", "fields", "watch", "index", "at_limit",
                "members", "roster", "crates", "classReady", "actions", "scene"}
FIELDS = ("release", "obj", "markers", "actions", "chapter", "anim")
HUD_FIELDS = ("epoch", "seq", "target", "obj", "markers", "mirrored", "pending", "ambiguous", "revision")
HUD_APPLY = re.compile("sync: hud_apply " + " ".join(f"{key}=(-?[0-9]{{1,10}})" for key in HUD_FIELDS))
EVENTS = (
    ("checkpoint_restart", r"waitguest: full party respawn"),
    ("checkpoint_input", r"autorestart: Enter"),
    ("same_map_game_replaced", r"waitguest: game replaced "),
    ("controller_replaced", r"waitguest: controller replaced "),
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
    missions: dict = field(default_factory=lambda: defaultdict(set))
    snapshot_roles: set = field(default_factory=set)
    hud_samples: dict = field(default_factory=lambda: defaultdict(Counter))
    hud_counts: dict = field(default_factory=lambda: defaultdict(Counter))
    maps: dict = field(default_factory=lambda: defaultdict(set))
    unknown_maps: set = field(default_factory=set)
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

    def record(self, event):
        name, epoch = event["type"], event["epoch"]
        self.events[name].append(event)
        self.totals[name] += 1
        if epoch and epoch > 0:
            self.per_epoch[epoch][name] += 1


def parse_hud_apply(trace, line, lineno):
    match = HUD_APPLY.fullmatch(line)
    if not match:
        trace.warn("malformed_hud_apply")
        return
    fields = dict(zip(HUD_FIELDS, map(int, match.groups())))
    epoch, seq = fields["epoch"], fields["seq"]
    target, obj = fields["target"], fields["obj"]
    if (min(epoch, seq) < 1 or max(fields.values()) > 2147483647 or min(target, obj) < -2 or
            min(fields[key] for key in HUD_FIELDS[4:]) < -1):
        trace.warn("malformed_hud_apply")
        return
    trace.snapshot_roles.add("guest")
    trace.record({"type": "hud_apply", "line": lineno, **fields})
    trace.hud_samples[epoch][seq] += 1
    counts = trace.hud_counts[epoch]
    counts["observations"] += 1
    counts["objective_unknown" if -2 in (target, obj) else
           "objective_matches" if target == obj else "objective_differences"] += 1
    counts["with_pending_markers"] += int(fields["pending"] > 0)
    counts["with_ambiguous_markers"] += int(fields["ambiguous"] > 0)


def hud_summary(guest, epoch, accepted):
    # A guest may sample the same snapshot more than once. Count observations,
    # not draws or distinct network deliveries. Never join across load epochs.
    counts = guest.hud_counts[epoch].copy()
    for seq, samples in guest.hud_samples[epoch].items():
        key = ("without_logged_accept" if seq not in accepted else
               "ambiguous_accept" if (epoch, seq) in guest.ambiguous else "with_logged_accept")
        counts[key] += samples
    return {key: counts[key] for key in (
        "observations", "with_logged_accept", "without_logged_accept", "ambiguous_accept",
        "objective_matches", "objective_differences", "objective_unknown",
        "with_pending_markers", "with_ambiguous_markers")}


def team_session(line):
    row = RUN.fullmatch(line)
    if not row:
        return None
    try:
        datetime.fromisoformat(line[:19])
    except ValueError:
        return None
    if any(int(row[key]) > 0xffffffff for key in ("tx", "rx", "steam", "local")):
        return None
    # Mirror ValidProgress and the signed offsets used by relay MetricsWrite.
    if row["epoch"] and not (
        int(row["mission"]) > 0 and 1 <= int(row["epoch"]) <= 2147483647 and
        1 <= int(row["seq"]) <= 2147483647 and -2 <= int(row["obj"]) <= 199 and
        -1 <= int(row["markers"]) <= 64 and -1 <= int(row["actions"]) <= 255
    ):
        return None
    return row


def parse(files, role):
    trace = Trace()
    data = files.get("game.log", b"")
    if not data.strip():
        trace.warnings.append("game_log_missing_or_empty")
    text = data.decode("utf-8-sig", errors="replace")
    if "\ufffd" in text:
        trace.warnings.append("invalid_utf8")
    if data and not data.endswith(b"\n"):
        trace.warnings.append("unterminated_final_line")
        text = text.rsplit("\n", 1)[0] if "\n" in text else ""
    metadata_builds, metadata_variants, relay_builds = set(), set(), set()
    declared_events = declared_team = None
    observed_team = 0
    for member in ("session.txt", "team.log"):
        raw_metadata = files.get(member, b"")
        metadata = raw_metadata.decode("utf-8-sig", "replace")
        if "\ufffd" in metadata or (raw_metadata and not raw_metadata.endswith(b"\n")):
            trace.incomplete_metadata = True
            trace.warnings.append("incomplete_" + member.split(".")[0] + "_metadata")
            if not raw_metadata.endswith(b"\n"):
                metadata = metadata.rpartition("\n")[0]
        # Match the writer's LF / CRLF framing. splitlines() also treats a
        # stray CR or Unicode separator inside a field as a fresh record.
        for line in metadata.split("\n"):
            line = line.removesuffix("\r")
            if BAD_RECORD.search(line):
                trace.incomplete_metadata = True
                trace.warn("malformed_" + member.split(".")[0] + "_metadata")
                continue
            # A timestamp/PID in either file identifies a local writer only.
            if member == "team.log":
                if line:
                    observed_team += 1
                if "run=" not in line:
                    continue
                session = team_session(line)
                if not session:
                    trace.incomplete_metadata = True
                    trace.warn("malformed_run_metadata")
                    continue
                trace.sessions.add(session["run"])
                mission, epoch = int(session["mission"]), int(session["epoch"] or 0)
                if mission and epoch:
                    trace.missions[epoch].add(mission)
                continue
            if line == "Team samples: incomplete":
                trace.incomplete_metadata = True
                trace.warn("team_samples_incomplete")
            if line == "Network log: incomplete":
                trace.warn("network_log_incomplete")
            if line.startswith("Team rows:"):
                declared = DECLARED_TEAM.fullmatch(line)
                if not declared or declared_team is not None:
                    trace.incomplete_metadata = True
                    trace.warn("malformed_team_count")
                else:
                    declared_team = int(declared[1])
            if line.startswith("Game events:"):
                declared = DECLARED_EVENTS.fullmatch(line)
                if not declared or declared_events is not None:
                    trace.incomplete_metadata = True
                    trace.warn("malformed_event_count")
                else:
                    declared_events = int(declared[1])
            for prefix, values in (("Game build: ", metadata_builds), ("Game variant: ", metadata_variants),
                                   ("Relay marker: ", relay_builds)):
                if line.startswith(prefix) and BUILD.fullmatch(line[len(prefix):]):
                    values.add(line[len(prefix):])
    if declared_team is not None and declared_team != observed_team:
        trace.incomplete_metadata = True
        trace.warn("team_row_count_mismatch")
    observed_events = 0
    for lineno, raw in enumerate(text.split("\n"), 1):
        raw = raw.removesuffix("\r")
        if not raw:
            continue
        if BAD_RECORD.search(raw):
            trace.warn("malformed_game_record")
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
        if line.startswith("sync: hud_apply"):
            parse_hud_apply(trace, line, lineno)
            continue
        match = EVENT.match(line)
        if not match:
            continue
        name = match.lastgroup
        values = fields(line)
        epoch = number(values, "epoch" if "epoch" in values else "load")
        seq = number(values, "seq")
        event = {"type": name, "line": lineno, "epoch": epoch, "seq": seq if seq and seq > 0 else None}
        if name in MAP_EVENTS:
            label = line.split()[1] if name == "load_wait" else values.get("map")
            if label is not None:
                mission = MAP_BY_NAME.get(label.lower()) if label.isascii() else None
                if mission:
                    event["mission"] = mission
                    if epoch and epoch > 0:
                        trace.maps[epoch].add(mission.lower())
                else:
                    trace.warn("unrecognized_mission")
                    if epoch and epoch > 0:
                        trace.unknown_maps.add(epoch)
        for key in values:
            if key not in EVENT_FIELDS:
                continue
            value = number(values, key)
            if value is not None:
                event[key] = value
        if name == "fuse_op" and values.get("op") in FUSE_OPS:
            event["op"] = values["op"]
        trace.record(event)
    if declared_events is not None and declared_events != observed_events:
        trace.incomplete_metadata = True
        trace.warn("event_count_mismatch")
    if len(trace.snapshot_roles) > 1:
        trace.incomplete_metadata = True
        trace.warn("mixed_snapshot_roles")
    if not trace.builds:
        trace.builds = metadata_variants or metadata_builds
    if ((metadata_variants and metadata_variants != trace.builds) or
            any(version != base and not version.startswith(base + " ")
                for base in metadata_builds for version in trace.builds)):
        trace.incomplete_metadata = True
        trace.warnings.append("build_metadata_conflict")
    if len(relay_builds) > 1 or any(version != relay and not version.startswith(relay + " ")
                                    for relay in relay_builds for version in trace.builds):
        trace.incomplete_metadata = True
        trace.warn("game_relay_build_mismatch")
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
    if kind in ("host", "guest_wait", "guest_accepted"):
        trace.snapshot_roles.add("host" if kind == "host" else "guest")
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
    for epoch in sorted(host_by_epoch.keys() | guest_by_epoch.keys() | guest.hud_samples.keys()):
        left, right = host_by_epoch[epoch], guest_by_epoch[epoch]
        shared = left.keys() & right.keys()
        maps_host, maps_guest = host.maps[epoch], guest.maps[epoch]
        mission_ok = (len(maps_host) == 1 and maps_host == maps_guest
                      and epoch not in host.unknown_maps and epoch not in guest.unknown_maps)
        mission_conflict = bool(maps_host and maps_guest and maps_host != maps_guest) or max(len(maps_host), len(maps_guest)) > 1
        if len(host.missions[epoch] | guest.missions[epoch]) > 1:
            mission_conflict = True
            if "different_mission_numbers" not in pair:
                pair.append("different_mission_numbers")
        row = {
            "epoch": epoch, "host_missions": sorted(maps_host), "guest_missions": sorted(maps_guest),
            "host_logged": len(left), "guest_accepted_logged": len(right),
            "status": "mission_conflict" if mission_conflict else
            "no_shared_sequence" if not shared else
            "confirmed_key" if shared_session and mission_ok and same_build else "candidate_key",
        }
        report["epochs"].append(row)
        if epoch in guest.hud_samples:
            row["guest_hud_apply"] = hud_summary(guest, epoch, right)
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
