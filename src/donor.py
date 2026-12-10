"""Read donor configuration objects with the existing release parser."""
import csv
import hashlib
import io
import json
import struct
import sys
import zipfile
from collections import Counter

from metadata_decoder24 import PackageObjects, SourceTypedDecoder, resources



class DonorDecoder(SourceTypedDecoder):
    """Use public instance fields eligible for normal Unity serialization."""

    def fields(self, index):
        return tuple((name, pointer) for name, pointer in super().fields(index)
                     if struct.unpack_from("<I", self.binary, pointer + 4)[0] & 0x87 == 6)

def inspect(path):
    result = []
    catalog = resources.resource_map(path)
    with zipfile.ZipFile(path) as archive:
        objects = PackageObjects(archive)
        decoder = DonorDecoder(archive)
        for asset in catalog:
            prefix = asset["path"].split("/")[:-1]
            if prefix[:1] != ["_exceloutputasset"] and prefix[:2] != ["data", "_exceloutput"]:
                continue
            record = dict(asset)
            result.append(record)
            try:
                info, raw = objects.object(asset)
                if len(raw) != info["size"]:
                    raise ValueError("Object exceeds serialized file boundary")
                record.update(offset=info["offset"], size=len(raw), class_id=info["class"],
                              sha256=hashlib.sha256(raw).hexdigest())
                if prefix[0] == "_exceloutputasset":
                    if info["class"] != 114:
                        raise ValueError("Expected class 114")
                    name = objects.script_type(asset, raw)
                    fields = decoder.fields(decoder.names[name])
                    if [key for key, _ in fields] != ["itemList", "assetPath"]:
                        raise ValueError(f"Unexpected layout for {name}")
                    generic, = struct.unpack_from("<I", decoder.binary, fields[0][1])
                    definition, instantiation = struct.unpack_from("<II", decoder.binary, generic)
                    argc, argv = struct.unpack_from("<II", decoder.binary, instantiation)
                    if decoder.name(definition) != "System.Collections.Generic.List`1" or argc != 1:
                        raise ValueError("Expected List<T>")
                    pointer, = struct.unpack_from("<I", decoder.binary, argv)
                    row_index, = struct.unpack_from("<I", decoder.binary, pointer)
                    reader = resources.Reader(raw, 28)
                    reader.string()
                    offset = reader.pos
                    count = reader.read("i")
                    if not 0 <= count <= (len(raw) - reader.pos) // 4:
                        raise ValueError("Count outside object")
                    record.update(rows=count, script=name, row_type=decoder.name(row_index),
                                  count_offset=offset, count_hex=raw[offset:offset + 4].hex())
                    spans = []
                    rows = decoder.rows(raw, decoder.name(row_index), spans)
                    if asset["path"].endswith("/accountbuffeffect") or asset["path"].endswith("/actdata"):
                        start, end = spans[0]
                        record["sample"] = dict(offset=start, hex=raw[start:end].hex(), decoded=rows[0],
                                                tail_offset=spans[-1][1], tail_hex=raw[spans[-1][1]:].hex())
                else:
                    if info["class"] != 49:
                        raise ValueError("Expected class 49")
                    _, payload = resources.text_asset(raw)
                    text = payload.decode("utf-8-sig")
                    literal = [line for line in io.StringIO(text, newline=None) if line.strip()]
                    record["physical_rows"] = max(0, len(literal) - 1)
                    reader = csv.reader(io.StringIO(text, newline=""), delimiter="\t", strict=True)
                    header = next(reader, [])
                    widths = Counter(len(row) for row in reader if any(cell.strip() for cell in row))
                    record.update(rows=sum(widths.values()), columns=len(header), row_widths=widths)
                    if set(widths) - {len(header)}:
                        raise ValueError("TSV row width differs from header")
                record["status"] = "OK"
            except (ValueError, KeyError, IndexError, struct.error, csv.Error) as error:
                record.update(status="OPEN", reason=str(error))
                if "physical_rows" in record and "rows" not in record:
                    record.update(rows=record["physical_rows"], row_basis="physical lines only")
    return result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(inspect(sys.argv[1]), ensure_ascii=False, indent=2))

