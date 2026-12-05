"""Group FP corner results by operation and stimulus class, preserving bit differences."""
from collections import defaultdict
import csv
from pathlib import Path
import sys


def main(log_path):
    groups = defaultdict(list)
    for line in Path(log_path).read_text().splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[0] == "FP":
            _, category, operation, a, b, ieee, expected, rtl = fields
            groups[category, operation].append((a, b, ieee, expected, rtl))
    assert len(groups) == 48
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("class", "op", "count", "ieee_bit_diffs", "oracle_bit_diffs",
                     "a", "b", "numpy_ieee", "audit_oracle", "rtl"))
    for (category, operation), rows in groups.items():
        differs = [row for row in rows if row[2] != row[4]]
        unexpected = [row for row in rows if row[3] != row[4]]
        sample = (unexpected or differs or rows)[0]
        writer.writerow((category, operation, len(rows), len(differs), len(unexpected), *sample))


if __name__ == "__main__":
    main(sys.argv[1])
