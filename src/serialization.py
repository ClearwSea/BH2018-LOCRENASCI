"""Inspect original serialized rows and two shipped UnityFS samples."""
import hashlib
import json
import struct
import sys
import zipfile
from collections import Counter

import UnityPy
from donor import DonorDecoder, PackageObjects, resources

PATH = "_exceloutputasset/actdata"


def actdata(apk):
    entry, = [item for item in resources.resource_map(apk) if item["path"] == PATH]
    with zipfile.ZipFile(apk) as package:
        obj, raw = PackageObjects(package).object(entry)
        decoder = DonorDecoder(package)
        spans = []
        rows = decoder.rows(raw, "MoleMole.ActMetaData", spans)
        start, end = spans[0]
        modified = bytearray(raw)
        struct.pack_into("<i", modified, start, 0)
        changed = decoder.rows(modified, "MoleMole.ActMetaData")
        if len(rows) != 40 or len(changed) != len(rows) or (rows[0]["actId"], changed[0]["actId"]) != (101, 0):
            raise ValueError("Unexpected fixture results")
        if rows[1:] != changed[1:]:
            raise ValueError("Mutation changed subsequent rows")
        file_raw = package.read("assets/bin/Data/" + entry["file"])
        return dict(member=entry["file"], path_id=entry["path_id"], object_offset=obj["offset"],
                    header=file_raw[:32].hex(), serialized_version=resources.serialized(file_raw)["version"],
                    type_tree_flag=file_raw[20 + file_raw[20:].index(0) + 5],
                    count=len(rows), count_hex=raw[start - 4:start].hex(), field_offset=start,
                    original=raw[start:start + 4].hex(), control=modified[start:start + 4].hex(),
                    first_row_hex=raw[start:end].hex(), first_act_id=rows[0]["actId"],
                    control_act_id=changed[0]["actId"], tail=raw[spans[-1][1]:].hex())


def bundles(path):
    with zipfile.ZipFile(path) as outer:
        inner, = [name for name in outer.namelist() if name.endswith(".obb")]
        with outer.open(inner) as source, zipfile.ZipFile(source) as obb:
            names = obb.namelist()
            report = dict(obb_member=inner, members=len(names),
                          named_table_matches=[n for n in names if any(key in n.lower() for key in
                                               ("exceloutput", "textmap", "dataversion"))],
                          samples=[])
            for name in names:
                if not name.endswith(".unity3d") or not any(key in name for key in ("asbresversion_", "kiana_gal_c2_")):
                    continue
                raw = obb.read(name)
                environment = UnityPy.load(raw)
                objects = environment.objects
                files = {id(obj.assets_file): obj.assets_file for obj in objects}.values()
                report["samples"].append(dict(member=name, header=raw[:32].hex(),
                    sha256=hashlib.sha256(raw).hexdigest(), objects=Counter(obj.type.name for obj in objects),
                    serialized=[dict(file=f.name, version=f.header.version, unity=f.unity_version,
                                     type_tree=f._enable_type_tree) for f in files]))
            return report


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(dict(donor=actdata(sys.argv[1]), shipped_obb=bundles(sys.argv[2]),
                          unitypy=UnityPy.__version__), indent=2, ensure_ascii=False))
