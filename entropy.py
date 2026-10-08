"""Cross-platform Python counterpart to entropy.sh: Shannon entropy of a file."""
import argparse
import math
from collections import Counter


def shannon_entropy(data: bytes) -> float:
    """Shannon entropy of a byte string, in bits per byte (0.0 for empty input)."""
    if not data:
        return 0.0
    counts = Counter(data)
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def file_entropy(path: str) -> float:
    with open(path, 'rb') as f:
        return shannon_entropy(f.read())


def main(argv=None):
    parser = argparse.ArgumentParser(description="Estimate the entropy (bits per byte) of a file.")
    parser.add_argument('file', type=str, help="File to analyze.")
    parser.add_argument('--compare', '-c', type=str, default=None,
                        help="Optional second file to compare against.")
    args = parser.parse_args(argv)

    print(f"{args.file}: {file_entropy(args.file):.6f} bits per byte")
    if args.compare:
        print(f"{args.compare}: {file_entropy(args.compare):.6f} bits per byte")


if __name__ == "__main__":
    main()
