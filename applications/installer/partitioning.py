#!/usr/bin/env python3
"""Safe GPT free-space discovery shared by the installer UI and backend."""
from __future__ import annotations

import argparse
import math
import subprocess
from dataclasses import dataclass

MIN_ROOT_BYTES = 20 * 1024**3
EFI_GUID = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"


@dataclass(frozen=True)
class FreeRegion:
    start_sector: int
    end_sector: int
    sector_size: int
    table: str

    @property
    def size_bytes(self) -> int:
        return (self.end_sector - self.start_sector + 1) * self.sector_size


def parse_parted_free_regions(output: str, sector_size: int = 512) -> list[FreeRegion]:
    """Parse `parted -m -s DISK unit s print free` without guessing units."""
    table = ""
    regions: list[FreeRegion] = []
    for line in output.splitlines():
        fields = line.rstrip(";").split(":")
        if line.startswith("/dev/") and len(fields) > 5:
            table = fields[5].lower()
            continue
        free_index = next((i for i, field in enumerate(fields) if field.lower() == "free"), -1)
        if free_index < 3:
            continue
        try:
            start = int(fields[free_index - 3].rstrip("s"))
            end = int(fields[free_index - 2].rstrip("s"))
        except (ValueError, IndexError):
            continue
        if start >= 0 and end >= start:
            regions.append(FreeRegion(start, end, sector_size, table))
    return regions


def aligned_free_range(region: FreeRegion) -> tuple[int, int] | None:
    """Return a 1 MiB-aligned root partition range, or None if too small."""
    alignment = max(1, math.ceil(1024 * 1024 / region.sector_size))
    start = math.ceil(region.start_sector / alignment) * alignment
    end = (region.end_sector + 1) // alignment * alignment - 1
    if end < start or (end - start + 1) * region.sector_size < MIN_ROOT_BYTES:
        return None
    return start, end


def verify_free_range(disk: str, start_sector: int, end_sector: int) -> bool:
    result = subprocess.run(
        ["parted", "-m", "-s", disk, "unit", "s", "print", "free"],
        capture_output=True, text=True, check=False, timeout=15,
    )
    if result.returncode != 0:
        return False
    return any(
        region.table == "gpt" and region.start_sector <= start_sector <= end_sector <= region.end_sector
        for region in parse_parted_free_regions(result.stdout)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-free-range", nargs=3, metavar=("DISK", "START", "END"))
    args = parser.parse_args()
    if not args.verify_free_range:
        parser.error("--verify-free-range is required")
    disk, start, end = args.verify_free_range
    try:
        valid = verify_free_range(disk, int(start), int(end))
    except (ValueError, OSError, subprocess.TimeoutExpired):
        valid = False
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
