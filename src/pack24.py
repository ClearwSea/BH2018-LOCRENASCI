"""Pack and byte-verify original 2.4 donor SerializedFiles in a small fixture ZIP."""
import argparse
import hashlib
import io
import json
import struct
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from donor import DonorDecoder, PackageObjects, resources

TABLES = {
    "_exceloutputasset/actdata": "MoleMole.ActMetaData",
    "_exceloutputasset/textmap": "MoleMole.TextMapMetaData",
    "data/_bothlocalandassetbundle/localdataversion": None,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def aligned(raw):
    return raw + bytes(-len(raw) % 4)


def encode_string(value):
    raw = value.encode("utf-8")
    return aligned(struct.pack("<i", len(raw)) + raw)


def verify_segment(source, start, data):
    end = start + len(data)
    if source[start:end] != data:
        mismatch = next((i for i, pair in enumerate(zip(source[start:end], data))
                         if pair[0] != pair[1]), len(source[start:end]))
        raise ValueError(f"Serialization differs at object offset {start + mismatch:#x}")
    return dict(offset=start, size=len(data), sha256=digest(data))


def rebuild(raw, row_type, decoder):
    if row_type is None:
        name, payload = resources.text_asset(raw)
        encoded_name = encode_string(name)
        payload_bytes = aligned(struct.pack("<i", len(payload)) + payload)
        tail_offset = len(encoded_name) + len(payload_bytes)
        tail = raw[tail_offset:]
        if len(tail) != 4:
            raise ValueError("Unexpected TextAsset object boundary")
        return encoded_name + payload_bytes + tail, dict(
            name=verify_segment(raw, 0, encoded_name),
            payload=verify_segment(raw, len(encoded_name), payload_bytes),
            opaque_tail=verify_segment(raw, tail_offset, tail),
            payload_text=payload.decode("utf-8"))

    spans = []
    rows = decoder.rows(raw, row_type, spans)
    fields = decoder.fields(decoder.names[row_type])
    encoders = {0x08: lambda value: struct.pack("<i", value), 0x0E: encode_string}
    encode = [(name, encoders[struct.unpack_from("<I", decoder.binary, pointer + 4)[0] >> 16 & 255])
              for name, pointer in fields]
    start, end = spans[0][0], spans[-1][1]
    joined = bytearray()
    for row, (left, right) in zip(rows, spans, strict=True):
        encoded = b"".join(write(row[name]) for name, write in encode)
        if encoded != raw[left:right]:
            raise ValueError(f"Row differs at object offset {left:#x}")
        joined.extend(encoded)
    reader = resources.Reader(raw, end)
    tail = encode_string(reader.string())
    count = struct.pack("<i", len(rows))
    decoded_name = resources.Reader(raw, 28).string()
    name_bytes = encode_string(decoded_name)
    rebuilt = raw[:28] + name_bytes + count + joined + tail
    if len(rebuilt) != len(raw):
        raise ValueError("Unexpected table object boundary")
    return rebuilt, dict(header=verify_segment(raw, 0, raw[:28]),
                         name=verify_segment(raw, 28, name_bytes),
                         count=verify_segment(raw, start - 4, count),
                         rows=verify_segment(raw, start, joined),
                         tail=verify_segment(raw, end, tail), row_count=len(rows),
                         first_row=rows[0])


def build(apk):
    catalog = {entry["path"]: entry for entry in resources.resource_map(apk)}
    report, members = {}, {}
    with ZipFile(apk) as source:
        objects = PackageObjects(source)
        decoder = DonorDecoder(source)
        for path, row_type in TABLES.items():
            entry = catalog[path]
            obj, raw = objects.object(entry)
            filename = entry["file"]
            original, info = objects.file(filename)
            expected_class = 114 if row_type else 49
            if obj["class"] != expected_class or len(raw) != obj["size"]:
                raise ValueError(f"Unexpected object layout for {path}")
            rebuilt, segments = rebuild(raw, row_type, decoder)
            start = obj["offset"]
            member = f"assets/bin/Data/{filename}"
            candidate = original[:start] + rebuilt + original[start + len(raw):]
            if candidate != original:
                raise ValueError(f"SerializedFile differs for {path}")
            members[member] = candidate
            report[path] = dict(member=member, path_id=entry["path_id"], object_offset=start,
                                object_size=len(raw), member_sha256=digest(original),
                                externals=info["externals"], segments=segments)
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    package = output.getvalue()
    with ZipFile(io.BytesIO(package)) as check:
        for record in report.values():
            if digest(check.read(record["member"])) != record["member_sha256"]:
                raise ValueError("Packed member failed readback")
    return package, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk")
    parser.add_argument("--output", type=Path, help="Optional fixture ZIP path")
    args = parser.parse_args()
    package, evidence = build(args.apk)
    if args.output:
        with args.output.open("xb") as target:
            target.write(package)
    print(json.dumps(dict(zip_bytes=len(package), tables=evidence), indent=2))
