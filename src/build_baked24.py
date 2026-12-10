"""Build and verify the SEA baked bundle from original v17 donor objects."""
import argparse
import struct
from pathlib import Path
from zipfile import ZipFile

import UnityPy
from donor import resources
from pack24 import digest


def scripts(apk):
    raw = apk.read("assets/bin/Data/globalgamemanagers.assets")
    result = {}
    for path_id, obj in resources.serialized(raw)["objects"].items():
        if obj["class"] == 115:
            reader = resources.Reader(raw, obj["offset"])
            reader.string()
            reader.pos += 20
            result[path_id] = tuple(reader.string() for _ in range(3))
    return result


def build(donor, sea, template, output):
    bundle = next(iter(UnityPy.load(bytes(x ^ 165 for x in template.read_bytes())).files.values()))
    target = next(iter(bundle.files.values()))
    index = next(obj for obj in target.objects.values() if obj.class_id == 142)
    tree = index.read_typetree()
    target.objects = {index.path_id: index}
    tree.update(m_Name=output.name, m_AssetBundleName=output.name, m_Container=[], m_PreloadTable=[])
    expected = {}
    with ZipFile(donor) as src, ZipFile(sea) as runtime:
        old, new = scripts(src), scripts(runtime)
        for record in resources.resource_map(donor):
            path = record["path"]
            if not path.startswith("_baked/"):
                continue
            raw_file = src.read("assets/bin/Data/" + record["file"])
            source = next(iter(UnityPy.load(raw_file).files.values()))
            obj = source.objects[record["path_id"]]
            raw = bytearray(obj.get_raw_data())
            fid, pid = struct.unpack_from("<iq", raw, 16)
            if fid != 1 or [ext.path for ext in source.externals] != ["globalgamemanagers.assets"]:
                raise ValueError(f"Unexpected externals for {path}")
            replacement, = [key for key, value in new.items() if value == old[pid]]
            struct.pack_into("<q", raw, 20, replacement)
            target.externals = source.externals
            typ = obj.serialized_type
            ident = source.script_types[typ.script_type_index]
            if (ident.local_serialized_file_index, ident.local_identifier_in_file) != (fid, pid):
                raise ValueError(f"Script table mismatch for {path}")
            ident.local_identifier_in_file = replacement
            typ.script_type_index = len(target.script_types)
            target.script_types.append(ident)
            obj.type_id = len(target.types)
            target.types.append(typ)
            obj.path_id = max(target.objects) + 1
            obj.set_raw_data(bytes(raw))
            target.objects[obj.path_id] = obj
            ptr = dict(m_FileID=0, m_PathID=obj.path_id)
            tree["m_Container"].append((path, dict(preloadIndex=len(expected), preloadSize=1, asset=ptr)))
            tree["m_PreloadTable"].append(ptr)
            expected[path] = digest(raw)
    if not {"_baked/stringmap", "_baked/bakedmiscdatacombined"} <= expected.keys():
        raise ValueError("Required baked assets missing")
    index.save_typetree(tree)
    cab_name = "CAB-" + digest("".join(expected.values()).encode("ascii"))[:32]
    bundle.files = {cab_name: target}
    payload = bundle.save(packer="lz4")
    actual = {path: digest(ptr.deref().get_raw_data()) for path, ptr in UnityPy.load(payload).container.items()}
    if actual != expected:
        raise ValueError("UnityFS readback mismatch")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    print(len(actual), len(payload), digest(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("donor", "sea", "template", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    build(args.donor, args.sea, args.template, args.output)
