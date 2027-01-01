import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from applications.installer.partitioning import FreeRegion, aligned_free_range, parse_parted_free_regions


class ParsePartedFreeRegionsTests(unittest.TestCase):
    def test_parses_multiple_gpt_free_regions_and_ignores_partitions(self):
        output = """BYT;
/dev/nvme0n1:1953525168s:unknown:512:512:gpt:Disk model:;
1:2048s:1050623s:1048576s:fat32:EFI system partition:boot, esp;
:1050624s:2097151s:1046528s:free;
2:2097152s:4194303s:2097152s:ntfs:Windows:msftdata;
:4194304s:1953525134s:1949330831s:free;
"""
        regions = parse_parted_free_regions(output)
        self.assertEqual([(r.start_sector, r.end_sector, r.table) for r in regions], [
            (1050624, 2097151, "gpt"),
            (4194304, 1953525134, "gpt"),
        ])

    def test_ignores_non_gpt_and_malformed_regions(self):
        output = """BYT;
/dev/sda:100000000s:scsi:512:512:msdos:Disk:;
:2048s:99999999s:99997952s:free;
"""
        regions = parse_parted_free_regions(output)
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0].table, "msdos")

    def test_aligns_range_and_rejects_small_free_space(self):
        region = FreeRegion(2049, 50_000_000, 512, "gpt")
        start, end = aligned_free_range(region)
        self.assertEqual(start % 2048, 0)
        self.assertEqual((end + 1) % 2048, 0)
        self.assertGreaterEqual((end - start + 1) * 512, 20 * 1024**3)
        self.assertIsNone(aligned_free_range(FreeRegion(0, 1000, 512, "gpt")))


if __name__ == "__main__":
    unittest.main()
