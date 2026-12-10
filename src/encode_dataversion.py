"""Encode a plaintext UnityFS version bundle for SEA 2.4 download."""
import argparse
from pathlib import Path


def encode(bundle):
    if not bundle.startswith(b"UnityFS\0"):
        raise ValueError("Expected a plaintext UnityFS bundle")
    return bytes(value ^ 0xA5 for value in bundle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(encode(args.source.read_bytes()))
