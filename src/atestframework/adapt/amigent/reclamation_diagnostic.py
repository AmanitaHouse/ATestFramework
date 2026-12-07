"""Read-only reclamation diagnostics for disposable AmigaOS 3.x targets.

Admitted only as the ``diagnose_reclamation`` execute operation under an
objective grant that names it (``AMIGAOS31_RECLAMATION_DIAGNOSIS``). Every
observation is a fresh AmiGent channel request; nothing here writes target
memory, and nothing here decides a reclamation verdict. The unchanged Stage 8
cleanup verification still applies to any run that uses these diagnostics.

Memory structures are read with AmiGent ``PEEK``, which amigentd restricts to
RAM exec manages and the Kickstart ROM. Each ``PEEK`` reply is built in a
4096-byte ``AllocVec`` buffer (4104 bytes allocated), carved from the front of
the first free chunk large enough for it, so a free-list walk sees that one
chunk shifted by 4104 bytes. The walk records and, where verifiable, corrects
that self-interference rather than hiding it. A MemHeader placed just below its
own ``mh_Lower`` is outside every PEEK range; the free map is then recorded as
unsupported and the sysinfo largest-block figures remain the fragmentation
indicators.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

DIAGNOSTIC_OP = "diagnose_reclamation"
DIAGNOSTIC_CAPABILITY = "diag.reclamation"
DIAGNOSTIC_SCHEMA = "atestframework.reclamation_diagnostic.v1"

# exec/execbase.h (V36+) and exec/memory.h, dos/dosextens.h offsets.
EXEC_MEMLIST = 0x142
EXEC_PORTLIST = 0x188
DOSLIB_ROOT = 34
ROOT_TASKARRAY = 0
ROOT_INFO = 24
ROOT_CLILIST = 32
ROOT_SHELLSEGMENT = 48
ROOT_READ_BYTES = 52
DOSINFO_RESLIST = 0
DOSINFO_DEVINFO = 4
DOSLIST_TYPE = 4
DOSLIST_NAME = 40
MAX_DOSLIST_NODES = 64
MEMHEADER_BYTES = 32
MEM_BLOCKSIZE = 8

# amigentd reply buffer: AllocVec(4096) -> 4100 bytes, rounded to 4104.
REPLY_BUFFER_SIZE_FIELD = 4100
REPLY_BUFFER_BYTES = 4104

MAX_MEMHEADERS = 16
MAX_CHUNKS_PER_HEADER = 4096
MAX_LIST_NODES = 256
MAX_RESIDENT_SEGMENTS = 256
MAX_CLI_TABLES = 16
MAX_CLI_SLOTS = 1024
FREE_MAP_ATTEMPTS = 3
MAX_NAME_BYTES = 64

MAX_CAPTURED_BLOCKS = 64
MAX_BYTES_PER_BLOCK = 256
MAX_CAPTURED_BYTES = 16384

MEMORY_KEYS = (
    "chip_free",
    "fast_free",
    "total_free",
    "chip_largest",
    "fast_largest",
    "chip_total",
    "fast_total",
    "uptime",
    "daemon_uptime",
)


class DiagnosticReadError(RuntimeError):
    """A structure read failed validation; the observation is recorded as such."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _u32(data: bytes, offset: int = 0) -> int:
    if len(data) < offset + 4:
        raise DiagnosticReadError(f"short read: need {offset + 4} bytes, got {len(data)}")
    return int.from_bytes(data[offset : offset + 4], "big")


def _s32(data: bytes, offset: int = 0) -> int:
    value = _u32(data, offset)
    return value - (1 << 32) if value & 0x80000000 else value


def _u16(data: bytes, offset: int = 0) -> int:
    if len(data) < offset + 2:
        raise DiagnosticReadError(f"short read: need {offset + 2} bytes, got {len(data)}")
    return int.from_bytes(data[offset : offset + 2], "big")


def _hex(value: int) -> str:
    return f"{value & 0xFFFFFFFF:08x}"


def memory_figures(info: dict[str, Any]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for key in MEMORY_KEYS:
        raw = info.get(key)
        try:
            out[key] = int(str(raw).strip()) if raw is not None else None
        except ValueError:
            out[key] = None
    return out


def _sysinfo_record(info: dict[str, Any]) -> dict[str, Any]:
    return {
        "memory": memory_figures(info),
        # A lazily retried hook setup would allocate during the run.
        "flags": {k: str(info.get(k)) for k in ("text", "debug", "note") if k in info},
        "public_ports": [p for p in str(info.get("ports") or "").split("|") if p],
        "task_names": sorted(t for t in str(info.get("tasks") or "").split("|") if t),
    }


def read_c_string(peek: Callable[[int, int], bytes], address: int) -> str | None:
    if not address:
        return None
    raw = peek(address, MAX_NAME_BYTES)
    end = raw.find(b"\x00")
    return raw[: end if end >= 0 else len(raw)].decode("iso-8859-1", errors="replace")


def _walk_exec_list(
    peek: Callable[[int, int], bytes], list_address: int, node_bytes: int, limit: int
) -> list[tuple[int, bytes]]:
    """(address, raw) for each node of an exec List; stops at the tail sentinel."""
    nodes: list[tuple[int, bytes]] = []
    node = _u32(peek(list_address, 4))
    seen: set[int] = set()
    while node and len(nodes) < limit:
        raw = peek(node, node_bytes)
        succ = _u32(raw, 0)
        if succ == 0:
            return nodes
        if node in seen:
            raise DiagnosticReadError(f"exec list cycle at {_hex(node)}")
        seen.add(node)
        nodes.append((node, raw))
        node = succ
    if len(nodes) >= limit:
        raise DiagnosticReadError(f"exec list exceeds {limit} nodes")
    return nodes


def _walk_chunks(
    peek: Callable[[int, int], bytes], first: int, lower: int, upper: int
) -> list[list[int]]:
    chunks: list[list[int]] = []
    addr = first
    while addr:
        if len(chunks) >= MAX_CHUNKS_PER_HEADER:
            raise DiagnosticReadError(f"more than {MAX_CHUNKS_PER_HEADER} free chunks")
        raw = peek(addr, 8)
        nxt, size = _u32(raw, 0), _u32(raw, 4)
        if (
            addr < lower
            or addr % MEM_BLOCKSIZE
            or size == 0
            or size % MEM_BLOCKSIZE
            or addr + size > upper
            or (nxt and nxt < addr + size)
        ):
            raise DiagnosticReadError(
                f"invalid MemChunk at {_hex(addr)}: next={_hex(nxt)} bytes={size}"
            )
        chunks.append([addr, size])
        addr = nxt
    return chunks


def _identify_reply_buffer_host(
    peek: Callable[[int, int], bytes], headers: list[dict[str, Any]]
) -> dict[str, Any]:
    """Locate the chunk the walk saw shifted by this connection's reply buffer.

    exec satisfies AllocVec(MEMF_ANY) from the first MemHeader (list order) that
    holds a chunk of at least REPLY_BUFFER_BYTES, carving its first such chunk
    from the front. A candidate is accepted only when exactly one chunk, once
    restored, is that first fit and the 4104 bytes before it carry the AllocVec
    size field.
    """
    for header in headers:
        prev_end = header["lower"]
        for addr, size in header["chunks"]:
            start = addr - REPLY_BUFFER_BYTES
            if start >= prev_end:
                try:
                    signature = _u32(peek(start, 4))
                except Exception as exc:  # noqa: BLE001 — recorded, never assumed
                    return {"status": "unverified", "detail": f"signature read failed: {exc}"}
                if signature == REPLY_BUFFER_SIZE_FIELD:
                    return {
                        "status": "identified",
                        "header": header["name"],
                        "header_address": header["address"],
                        "observed_chunk": _hex(addr),
                        "restored_chunk": _hex(start),
                        "restored_bytes": size + REPLY_BUFFER_BYTES,
                    }
            if size >= REPLY_BUFFER_BYTES:
                return {
                    "status": "not_identified",
                    "detail": (
                        f"first fit {_hex(addr)} in {header['name']!r} carries no "
                        "reply-buffer signature"
                    ),
                }
            prev_end = addr + size
    return {"status": "not_identified", "detail": "no chunk can hold a reply buffer"}


def read_free_map(peek: Callable[[int, int], bytes]) -> dict[str, Any]:
    """Walk every MemHeader's free list; retry until two header reads agree."""
    attempts: list[str] = []
    try:
        execbase = _u32(peek(4, 4))
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "consistent": False,
            "unsupported": True,
            "attempts": 1,
            "attempt_errors": [f"{type(exc).__name__}: {exc}"],
        }
    for _ in range(FREE_MAP_ATTEMPTS):
        try:
            headers: list[dict[str, Any]] = []
            for node, raw in _walk_exec_list(
                peek, execbase + EXEC_MEMLIST, MEMHEADER_BYTES, MAX_MEMHEADERS
            ):
                attributes = _u16(raw, 14)
                first, lower, upper = _u32(raw, 16), _u32(raw, 20), _u32(raw, 24)
                free_before = _u32(raw, 28)
                chunks = _walk_chunks(peek, first, lower, upper)
                free_after = _u32(peek(node + 28, 4))
                total = sum(c[1] for c in chunks)
                headers.append(
                    {
                        "address": _hex(node),
                        "name": read_c_string(peek, _u32(raw, 10)),
                        "priority": raw[9] - 256 if raw[9] > 127 else raw[9],
                        "attributes": attributes,
                        "lower": lower,
                        "upper": upper,
                        "mh_free_before": free_before,
                        "mh_free_after": free_after,
                        "chunk_total": total,
                        "consistent": total == free_before == free_after,
                        "chunks": chunks,
                    }
                )
            if all(h["consistent"] for h in headers):
                host = _identify_reply_buffer_host(peek, headers)
                corrected = _apply_host_correction(headers, host)
                return {
                    "available": True,
                    "consistent": True,
                    "attempts": len(attempts) + 1,
                    "attempt_errors": attempts,
                    "execbase": _hex(execbase),
                    "reply_buffer_host": host,
                    "headers": corrected,
                    "observed_free_total": sum(h["chunk_total"] for h in headers),
                    "corrected_free_total": sum(h["chunk_total"] for h in corrected),
                    "chunk_count": sum(len(h["chunks"]) for h in corrected),
                    "largest_chunk": max(
                        (c[1] for h in corrected for c in h["chunks"]), default=0
                    ),
                }
            attempts.append("header free totals disagreed with the walked chunks")
        except DiagnosticReadError as exc:
            attempts.append(str(exc))
        except Exception as exc:  # noqa: BLE001 — e.g. PEEK refused outside mh_Lower..mh_Upper
            attempts.append(f"{type(exc).__name__}: {exc}")
            return {
                "available": False,
                "consistent": False,
                "unsupported": True,
                "attempts": len(attempts),
                "attempt_errors": attempts,
                "execbase": _hex(execbase),
            }
    return {
        "available": False,
        "consistent": False,
        "attempts": len(attempts),
        "attempt_errors": attempts,
        "execbase": _hex(execbase),
    }


def _apply_host_correction(
    headers: list[dict[str, Any]], host: dict[str, Any]
) -> list[dict[str, Any]]:
    out = []
    for header in headers:
        chunks = [list(c) for c in header["chunks"]]
        if host.get("status") == "identified" and host.get("header_address") == header["address"]:
            observed = int(host["observed_chunk"], 16)
            for chunk in chunks:
                if chunk[0] == observed:
                    chunk[0] -= REPLY_BUFFER_BYTES
                    chunk[1] += REPLY_BUFFER_BYTES
        out.append(
            {
                **{k: v for k, v in header.items() if k != "chunks"},
                "chunk_total": sum(c[1] for c in chunks),
                "chunks": chunks,
            }
        )
    return out


def read_ports(peek: Callable[[int, int], bytes]) -> list[dict[str, Any]]:
    execbase = _u32(peek(4, 4))
    ports = []
    for node, raw in _walk_exec_list(peek, execbase + EXEC_PORTLIST, 20, MAX_LIST_NODES):
        ports.append(
            {
                "address": _hex(node),
                "name": read_c_string(peek, _u32(raw, 10)),
                "sig_task": _hex(_u32(raw, 16)),
            }
        )
    return ports


def dos_base_from_loaded(lines: Iterable[str]) -> int | None:
    for line in lines:
        parts = str(line).split("\t")
        if len(parts) >= 6 and parts[0] == "L" and parts[1] == "dos.library":
            try:
                return int(parts[5], 16)
            except ValueError:
                return None
    return None


def read_bstr(peek: Callable[[int, int], bytes], address: int) -> str | None:
    if not address:
        return None
    length = peek(address, 1)[0]
    if not length:
        return ""
    return peek(address + 1, min(length, MAX_NAME_BYTES)).decode("iso-8859-1", errors="replace")


def read_dos_list(peek: Callable[[int, int], bytes], head: int) -> list[dict[str, Any]]:
    """Bounded walk of the DosInfo device list (type and name only)."""
    entries: list[dict[str, Any]] = []
    seen: set[int] = set()
    node = head
    while node:
        if len(entries) >= MAX_DOSLIST_NODES or node in seen:
            raise DiagnosticReadError("DOS device list exceeds bounds or cycles")
        seen.add(node)
        raw = peek(node, DOSLIST_NAME + 4)
        entries.append(
            {
                "address": _hex(node),
                "type": _s32(raw, DOSLIST_TYPE),
                "name": read_bstr(peek, _u32(raw, DOSLIST_NAME) << 2),
            }
        )
        node = _u32(raw, 0) << 2
    return entries


def read_dos_state(peek: Callable[[int, int], bytes], dos_base: int) -> dict[str, Any]:
    """DOS resident segment list and CLI slot tables (rn_TaskArray, rn_CliList).

    Also records the raw ``DosInfo`` pointers and its device list, so that an
    empty resident list can be told apart from a mis-resolved ``rn_Info``.
    """
    root = _u32(peek(dos_base + DOSLIB_ROOT, 4))
    root_raw = peek(root, ROOT_READ_BYTES)
    task_array = _u32(root_raw, ROOT_TASKARRAY) << 2
    info = _u32(root_raw, ROOT_INFO) << 2
    info_raw = peek(info, 8)
    res_list = _u32(info_raw, DOSINFO_RESLIST) << 2
    dev_info = _u32(info_raw, DOSINFO_DEVINFO) << 2
    dos_info = {
        "address": _hex(info),
        "res_list": _hex(res_list),
        "dev_info": _hex(dev_info),
        "shell_segment": _hex(_u32(root_raw, ROOT_SHELLSEGMENT) << 2),
    }
    try:
        dos_list: Any = read_dos_list(peek, dev_info)
    except Exception as exc:  # noqa: BLE001
        dos_list = {"error": f"{type(exc).__name__}: {exc}"}

    residents = []
    seg = res_list
    seen: set[int] = set()
    while seg:
        if len(residents) >= MAX_RESIDENT_SEGMENTS or seg in seen:
            raise DiagnosticReadError("resident segment list exceeds bounds or cycles")
        seen.add(seg)
        raw = peek(seg, 12 + MAX_NAME_BYTES)
        length = raw[12]
        residents.append(
            {
                "address": _hex(seg),
                "name": raw[13 : 13 + length].decode("iso-8859-1", errors="replace"),
                "use_count": _s32(raw, 4),
                "seglist": _hex(_u32(raw, 8) << 2),
            }
        )
        seg = _u32(raw, 0) << 2

    def _slot_table(array: int) -> dict[str, Any]:
        size = _u32(peek(array, 4))
        if size > MAX_CLI_SLOTS:
            raise DiagnosticReadError(f"CLI slot table at {_hex(array)} too large: {size}")
        slots = peek(array + 4, size * 4) if size else b""
        used = sum(1 for i in range(size) if _u32(slots, i * 4))
        return {"address": _hex(array), "slots": size, "used": used}

    cli_tables = []
    node = _u32(peek(root + ROOT_CLILIST, 4))
    while node and len(cli_tables) < MAX_CLI_TABLES:
        raw = peek(node, 16)
        if _u32(raw, 0) == 0:
            break
        cli_tables.append(
            {"node": _hex(node), "first": _s32(raw, 8), **_slot_table(_u32(raw, 12))}
        )
        node = _u32(raw, 0)
    return {
        "dos_base": _hex(dos_base),
        "root_node": _hex(root),
        "task_array": _slot_table(task_array),
        "cli_tables": cli_tables,
        "residents": residents,
        "dos_info": dos_info,
        "dos_list": dos_list,
    }


def _intervals(free_map: dict[str, Any]) -> list[tuple[int, int]]:
    out = []
    for header in free_map.get("headers") or ():
        for addr, size in header["chunks"]:
            out.append((addr, addr + size))
    return sorted(out)


def _subtract(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Address ranges in a and not in b (both sorted, non-overlapping)."""
    out: list[tuple[int, int]] = []
    j = 0
    for start, end in a:
        cur = start
        while j < len(b) and b[j][1] <= cur:
            j += 1
        k = j
        while k < len(b) and b[k][0] < end:
            if b[k][0] > cur:
                out.append((cur, b[k][0]))
            cur = max(cur, b[k][1])
            k += 1
        if cur < end:
            out.append((cur, end))
    return out


def diff_free_maps(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Ranges allocated since ``before`` (retained) and released since it."""
    if not (before.get("available") and after.get("available")):
        return {"available": False}
    a, b = _intervals(before), _intervals(after)
    retained = _subtract(a, b)
    released = _subtract(b, a)
    retained_bytes = sum(e - s for s, e in retained)
    released_bytes = sum(e - s for s, e in released)
    return {
        "available": True,
        "retained": [[_hex(s), e - s] for s, e in retained],
        "released": [[_hex(s), e - s] for s, e in released],
        "retained_bytes": retained_bytes,
        "released_bytes": released_bytes,
        "net_allocated_bytes": retained_bytes - released_bytes,
        "before_free": before.get("corrected_free_total"),
        "after_free": after.get("corrected_free_total"),
    }


def _redact(data: bytes, secrets: Sequence[bytes]) -> tuple[bytes, bool]:
    redacted = False
    for secret in secrets:
        if len(secret) >= 4 and secret in data:
            data = data.replace(secret, b"*" * len(secret))
            redacted = True
    return data, redacted


def capture_retained_contents(
    peek: Callable[[int, int], bytes],
    retained: Sequence[Sequence[Any]],
    *,
    secrets: Sequence[bytes] = (),
) -> list[dict[str, Any]]:
    """Leading bytes of each retained range, with any target secret redacted."""
    out: list[dict[str, Any]] = []
    budget = MAX_CAPTURED_BYTES
    for start_hex, size in list(retained)[:MAX_CAPTURED_BLOCKS]:
        n = min(int(size), MAX_BYTES_PER_BLOCK, budget)
        if n <= 0:
            break
        try:
            data = peek(int(str(start_hex), 16), n)
        except Exception as exc:  # noqa: BLE001
            out.append({"address": start_hex, "bytes": size, "error": str(exc)})
            continue
        data, redacted = _redact(bytes(data), secrets)
        budget -= n
        out.append(
            {
                "address": start_hex,
                "bytes": size,
                "captured": n,
                "redacted": redacted,
                "hex": data.hex(),
                "text": "".join(chr(c) if 32 <= c < 127 else "." for c in data),
            }
        )
    return out


def _keyed(rows: Iterable[str], width: int) -> dict[str, str]:
    out = {}
    for row in rows:
        parts = str(row).split("\t")
        out["\t".join(parts[:width])] = str(row)
    return out


def _set_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    return {
        "added": [after[k] for k in sorted(set(after) - set(before))],
        "removed": [before[k] for k in sorted(set(before) - set(after))],
        "changed": [
            {"before": before[k], "after": after[k]}
            for k in sorted(set(before) & set(after))
            if before[k] != after[k]
        ],
    }


def _inventory_index(entries: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return {str(e.get("name")): e for e in entries}


def _loaded_index(lines: Iterable[str]) -> dict[str, str]:
    out = {}
    for line in lines:
        parts = str(line).split("\t")
        kind = parts[0] if parts else ""
        if kind in {"L", "D", "R"} and len(parts) >= 6:
            out["\t".join((kind, parts[1], parts[5]))] = str(line)
        elif kind == "H" and len(parts) >= 6:
            out["\t".join(parts[:6])] = str(line)
        elif kind == "M" and len(parts) >= 4:
            out["\t".join((kind, parts[1], parts[3]))] = str(line)
        else:
            out[str(line)] = str(line)
    return out


def diff_observations(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Structural differences between two full observations."""
    def section(name: str) -> Any:
        b, a = before.get(name), after.get(name)
        return (b, a) if b is not None and a is not None else None

    out: dict[str, Any] = {"from": before.get("label"), "to": after.get("label")}
    mem_b = (before.get("memory_before") or {}).get("memory") or {}
    mem_a = (after.get("memory_before") or {}).get("memory") or {}
    out["memory_delta"] = {
        k: (mem_a.get(k) - mem_b.get(k))
        if isinstance(mem_a.get(k), int) and isinstance(mem_b.get(k), int)
        else None
        for k in ("chip_free", "fast_free", "total_free", "chip_largest", "fast_largest")
    }
    if pair := section("inventory"):
        out["inventory"] = _set_diff(_inventory_index(pair[0]), _inventory_index(pair[1]))
    if pair := section("tasks"):
        out["tasks"] = _set_diff(_keyed(pair[0], 4), _keyed(pair[1], 4))
    if pair := section("loaded"):
        out["loaded"] = _set_diff(_loaded_index(pair[0]), _loaded_index(pair[1]))
    if pair := section("ports"):
        out["ports"] = _set_diff(
            {p["address"] + "\t" + str(p["name"]): p for p in pair[0]},
            {p["address"] + "\t" + str(p["name"]): p for p in pair[1]},
        )
    if pair := section("dos"):
        b, a = pair
        if "residents" in b and "residents" in a:
            out["residents"] = _set_diff(
                {r["address"] + "\t" + r["name"]: r for r in b["residents"]},
                {r["address"] + "\t" + r["name"]: r for r in a["residents"]},
            )
            out["cli_tables"] = {"before": b.get("cli_tables"), "after": a.get("cli_tables")}
            out["task_array"] = {"before": b.get("task_array"), "after": a.get("task_array")}
    if pair := section("volumes"):
        out["volumes"] = _set_diff(
            {str(v.get("name")): v for v in pair[0]}, {str(v.get("name")): v for v in pair[1]}
        )
    if pair := section("free_map"):
        out["free_map"] = diff_free_maps(pair[0], pair[1])
    return out


@dataclass
class ReclamationDiagnosticRecorder:
    """Fresh, labelled observations for one diagnostic run.

    ``open_channel`` returns a connected AmiGent channel; every sample opens
    its own connection so no observation reuses another's state. Failed
    observations are recorded with their error and never dropped.
    """

    open_channel: Callable[[], Any]
    secrets: tuple[bytes, ...] = ()
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    samples: list[dict[str, Any]] = field(default_factory=list)
    observations: dict[str, dict[str, Any]] = field(default_factory=dict)
    _seq: int = 0

    def _next(self) -> int:
        self._seq += 1
        return self._seq

    def _with_channel(self, fn: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        ch = self.open_channel()
        try:
            return fn(ch)
        finally:
            try:
                ch.close()
            except Exception:  # noqa: BLE001
                pass

    def light(self, label: str) -> dict[str, Any]:
        """One fresh sysinfo read on its own connection."""
        record: dict[str, Any] = {
            "seq": self._next(),
            "label": label,
            "kind": "light",
            "fresh": True,
            "observed_at": utc_now(),
            "monotonic": self.clock(),
        }
        try:
            record.update(self._with_channel(lambda ch: _sysinfo_record(ch.sysinfo())))
        except Exception as exc:  # noqa: BLE001
            record["error"] = f"{type(exc).__name__}: {exc}"
        self.samples.append(record)
        return record

    def series(self, label: str, count: int, interval: float) -> list[dict[str, Any]]:
        out = []
        for i in range(count):
            if i and interval > 0:
                self.sleep(interval)
            out.append(self.light(f"{label}#{i + 1}"))
        return out

    def full(self, label: str) -> dict[str, Any]:
        """Every supported observation on one connection, bracketed by sysinfo."""
        seq = self._next()

        def observe(ch: Any) -> dict[str, Any]:
            rec: dict[str, Any] = {"memory_before": _sysinfo_record(ch.sysinfo())}
            errors: dict[str, str] = {}

            def attempt(name: str, fn: Callable[[], Any]) -> None:
                try:
                    rec[name] = fn()
                except Exception as exc:  # noqa: BLE001
                    errors[name] = f"{type(exc).__name__}: {exc}"

            attempt("inventory", lambda: [dict(e) for e in ch.tree("RAM:")])
            attempt("volumes", lambda: [dict(v) for v in ch.volumes()])
            attempt("tasks", lambda: [str(r) for r in ch.tasks()])
            attempt("loaded", lambda: [str(r) for r in ch.loaded()])
            attempt("ports", lambda: read_ports(ch.peek))
            dos_base = dos_base_from_loaded(rec.get("loaded") or ())
            if dos_base:
                attempt("dos", lambda: read_dos_state(ch.peek, dos_base))
            else:
                errors["dos"] = "dos.library base not found in LOADED"
            attempt("free_map", lambda: read_free_map(ch.peek))
            rec["memory_after"] = _sysinfo_record(ch.sysinfo())
            rec["errors"] = errors
            return rec

        record: dict[str, Any] = {
            "seq": seq,
            "label": label,
            "kind": "full",
            "fresh": True,
            "observed_at": utc_now(),
            "monotonic": self.clock(),
        }
        try:
            record.update(self._with_channel(observe))
        except Exception as exc:  # noqa: BLE001
            record["error"] = f"{type(exc).__name__}: {exc}"
        self.observations[label] = record
        self.samples.append(
            {
                "seq": seq,
                "label": label,
                "kind": "full",
                "fresh": True,
                "observed_at": record["observed_at"],
                **(
                    {"memory": record["memory_before"]["memory"]}
                    if "memory_before" in record
                    else {"error": record.get("error", "no memory reading")}
                ),
                **(
                    {"memory_after_observation": record["memory_after"]["memory"]}
                    if "memory_after" in record
                    else {}
                ),
            }
        )
        return record

    def retained_contents(self, diff: dict[str, Any]) -> list[dict[str, Any]]:
        if not diff.get("available"):
            return []
        return self._with_channel(
            lambda ch: {
                "blocks": capture_retained_contents(
                    ch.peek, diff.get("retained") or (), secrets=self.secrets
                )
            }
        )["blocks"]


def memory_timeline(samples: Iterable[dict[str, Any]], baseline_free: int | None) -> list[dict[str, Any]]:
    """Compact per-sample memory figures with deltas from the Stage 3 baseline."""
    rows = []
    previous: int | None = None
    for s in samples:
        mem = s.get("memory") or {}
        total = mem.get("total_free")
        rows.append(
            {
                "seq": s.get("seq"),
                "label": s.get("label"),
                "kind": s.get("kind"),
                "chip_free": mem.get("chip_free"),
                "fast_free": mem.get("fast_free"),
                "total_free": total,
                "chip_largest": mem.get("chip_largest"),
                "fast_largest": mem.get("fast_largest"),
                "delta_from_baseline": (
                    total - baseline_free
                    if isinstance(total, int) and isinstance(baseline_free, int)
                    else None
                ),
                "delta_from_previous": (
                    total - previous
                    if isinstance(total, int) and isinstance(previous, int)
                    else None
                ),
                "error": s.get("error"),
            }
        )
        if isinstance(total, int):
            previous = total
    return rows
