"""Disassemble 2.4 SEA entry windows with ELF file offsets and direct call targets."""
import argparse
import bisect
import re
import sys
import zipfile

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs, __version__

from metadata import ARM, Elf, inspect, records, sha


def account_method(owner, method):
    return owner.endswith("TheOverseasAccountManager") and not method.startswith(".")


def analyze(path):
    with zipfile.ZipFile(path) as outer, outer.open("com.miHoYo.bh3oversea.apk") as source:
        with zipfile.ZipFile(source) as apk:
            report = inspect(apk, extra_entrypoint=account_method)
            for name in ("libil2cpp.so", "libgpg.so"):
                elf = Elf(apk.read(ARM + name))
                if name == "libil2cpp.so":
                    entries = {label: rows for label, rows in report["entrypoints"].items()
                               if re.search(r"Dispatch|OverseasAccount|TheBaseAccountManager::OnLogin", label)}
                    registration = report["arm"]["registration"]
                    table = int(registration["table_offset"], 16)
                    limit = registration["method_count"] * 4
                    starts = sorted({pointer & ~1 for (pointer,) in records(elf.data, table, limit, "<I")})
                else:
                    entries = {label: [record] for label, record in elf.exports(
                        r"^JNI_OnLoad$|NativeBridgeActivity").items()}
                    entries["JNI_OnLoad direct call 0x112e74"] = [elf.evidence(0x112e75)]
                    starts = sorted(int(row["va"], 16) & ~1 for rows in entries.values() for row in rows)
                labels = {}
                for label, rows in entries.items():
                    for row in rows:
                        if "va" in row:
                            labels.setdefault(int(row["va"], 16) & ~1, []).append(label)
                yield f"### {name}\n\nSHA-256 `{sha(elf.data)}`\n"
                for label, rows in entries.items():
                    for row in rows:
                        if "va" not in row:
                            continue
                        pointer = int(row["va"], 16)
                        address = pointer & ~1
                        next_index = bisect.bisect_right(starts, address)
                        size = 40 if label == "JNI_OnLoad" else 192
                        if next_index < len(starts):
                            size = min(size, starts[next_index] - address)
                        offset = elf.offset(address, size, executable=True)
                        mode = CS_MODE_THUMB if pointer & 1 else CS_MODE_ARM
                        window = elf.data[offset:offset + size]
                        if offset != int(row["file_offset"], 16) or elf.data[offset:offset + 16].hex() != row["bytes"]:
                            raise ValueError(f"Entry preimage mismatch for {label}")
                        yield f"#### `{label}` · {'Thumb' if pointer & 1 else 'ARM'}\n\n```text"
                        for instruction in Cs(CS_ARCH_ARM, mode).disasm(window, address):
                            operand = instruction.op_str
                            target = labels.get(int(operand[1:], 16), []) if (
                                instruction.mnemonic.startswith("b") and re.fullmatch(r"#0x[0-9a-f]+", operand)
                            ) else []
                            file_offset = offset + instruction.address - address
                            yield (f"{file_offset:08x}  {instruction.address:08x}  "
                                   f"{instruction.bytes.hex():8}  {instruction.mnemonic:8} {operand}"
                                   + ("  ; " + ", ".join(target) if target else ""))
                            if instruction.mnemonic == "bx" and operand == "lr":
                                break
                            if instruction.mnemonic.startswith("pop") and "pc" in operand:
                                break
                        yield "```\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xapk")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"# SEA 2.4 ARMv7 entry windows\n\nCapstone {__version__}. Columns are ELF file offset, VA, bytes and instruction.\n")
    for line in analyze(args.xapk):
        print(line)
