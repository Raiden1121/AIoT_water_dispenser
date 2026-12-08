"""Print raw YF-S401 pulse counts for electrical and volume calibration."""
from __future__ import annotations

import argparse
import time

if __package__:
    from .flow_pulse import FlowPulseCounter
else:
    from flow_pulse import FlowPulseCounter


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="只記錄流量計原始脈波；不換算 mL、不控制水泵")
    parser.add_argument("--gpio", type=int, default=5, help="BCM GPIO，預設 5／實體 Pin 29")
    parser.add_argument("--interval", type=float, default=1.0, help="輸出間隔秒數，預設 1")
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error("--interval 必須大於 0")
    start = time.monotonic()
    with_counter = FlowPulseCounter(args.gpio)
    try:
        while True:
            print(f"{time.monotonic() - start:.1f}s pulses={with_counter.total_pulses()}", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    finally:
        with_counter.close()


if __name__ == "__main__":
    raise SystemExit(main())
