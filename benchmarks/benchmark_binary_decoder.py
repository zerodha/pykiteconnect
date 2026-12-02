"""Compare decoder-only CPU and elapsed times on generated frames.

Run from the checkout root (no connections):
    PYTHONPATH=. python benchmarks/benchmark_binary_decoder.py --baseline-ref origin/master

Pin to a CPU if available (e.g. taskset -c 2) for less timing variance.
"""
import argparse
import json
import platform
import random
import statistics
import struct
import subprocess
import time
import types

from kiteconnect import KiteTicker


def load_baseline(ref):
    source = subprocess.check_output(
        ["git", "show", ref + ":kiteconnect/ticker.py"], universal_newlines=True
    )
    baseline = types.ModuleType("kiteconnect._benchmark_baseline")
    baseline.__package__ = "kiteconnect"
    exec(compile(source, ref + ":kiteconnect/ticker.py", "exec"), baseline.__dict__)
    return baseline.KiteTicker


def frame(packets):
    return struct.pack(">H", len(packets)) + b"".join(
        struct.pack(">H", len(packet)) + packet for packet in packets
    )


def frames_for(size, count, mixed=False):
    rng = random.Random(5785)
    segments = [1, 2, 3, 4, 5, 6, 7, 8, 12, 9]
    packets = []
    for i in range(size * count):
        segment = segments[i % len(segments)]
        token = ((i + 1000) << 8) | segment
        if segment == 9:
            prices = [rng.randrange(100000, 2500000) for _ in range(6)]
            packet = struct.pack(">8I", token, *prices, 1760000000 + i)
            if mixed and i % 2:
                packet = packet[:28]
        else:
            fields = [rng.randrange(100, 2500000) for _ in range(10)]
            tail = [1760000000 + i, 10000, 20000, 1000, 1760000001 + i]
            packet = struct.pack(">16I", token, *fields, *tail) + b"".join(
                struct.pack(">IIH2x", rng.randrange(100, 10000),
                            rng.randrange(100, 1000000), rng.randrange(1, 1000))
                for _ in range(10)
            )
            if mixed and i % 3:
                packet = packet[:8 if i % 3 == 1 else 44]
        packets.append(packet)
    return [frame(packets[i:i + size]) for i in range(0, len(packets), size)]


def compare(methods, frames, repeats):
    baseline, candidate = methods.values()
    for payload in frames:
        # repr also captures dictionary insertion order, not only equality.
        assert repr(baseline(payload)) == repr(candidate(payload))
    for _ in range(2):
        for method in methods.values():
            for payload in frames:
                method(payload)
    times = {name: [] for name in methods}
    for repeat in range(repeats):
        order = list(methods) if repeat % 2 == 0 else list(reversed(methods))
        for name in order:
            method = methods[name]
            wall_start = time.perf_counter_ns()
            cpu_start = time.thread_time_ns()
            for payload in frames:
                method(payload)
            times[name].append([
                (time.thread_time_ns() - cpu_start) / 1e9,
                (time.perf_counter_ns() - wall_start) / 1e9,
            ])
    result = {
        name: {
            "median_cpu_s": statistics.median(sample[0] for sample in samples),
            "median_wall_s": statistics.median(sample[1] for sample in samples),
            "samples_cpu_wall_s": samples,
        }
        for name, samples in times.items()
    }
    baseline_cpu = result["baseline"]["median_cpu_s"]
    candidate_cpu = result["candidate"]["median_cpu_s"]
    result["cpu_reduction_percent"] = 100 * (1 - candidate_cpu / baseline_cpu)
    result["cpu_speedup"] = baseline_cpu / candidate_cpu
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-ref", default="origin/master")
    parser.add_argument("--ticks", type=int, default=50000)
    parser.add_argument("--repeats", type=int, default=7)
    args = parser.parse_args()
    baseline = load_baseline(args.baseline_ref)("offline", "offline")
    candidate = KiteTicker("offline", "offline")
    methods = {"baseline": baseline._parse_binary, "candidate": candidate._parse_binary}
    print(json.dumps({
        "python": platform.python_version(),
        "platform": platform.platform(),
        "baseline_ref": args.baseline_ref,
        "repeats": args.repeats,
        "ticks_requested": args.ticks,
    }), flush=True)
    for size, mixed in ((1, False), (25, False), (100, False), (25, True)):
        frames = frames_for(size, args.ticks // size, mixed)
        print(json.dumps({
            "frame_size": size,
            "mixed_modes": mixed,
            "ticks": len(frames) * size,
            **compare(methods, frames, args.repeats),
        }), flush=True)


if __name__ == "__main__":
    main()
