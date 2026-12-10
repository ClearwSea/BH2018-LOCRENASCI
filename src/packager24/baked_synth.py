"""Build-time synthesis of DataVersion.unity3d and baked24.unity3d from client inputs.

Neither binary is distributed in the open-source main package or supplements:
- DataVersion.unity3d is synthesized as an XOR-165 UnityFS 5.6.4p4 bundle containing
  an empty TextAsset ("PackageVersion" at "assets/packageversion.txt") cloned from
  the donor client's UnityFS template and TextAsset type tree.
- baked24.unity3d is synthesized from the donor client's `_baked/*` objects with
  MonoScript IDs remapped to the SEA 2.4 client's `globalgamemanagers.assets`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import struct
from zipfile import ZipFile

import UnityPy
from donor import resources
from pack24 import digest


def _scripts(apk: ZipFile) -> dict[int, tuple[str, str, str]]:
    raw = apk.read("assets/bin/Data/globalgamemanagers.assets")
    result: dict[int, tuple[str, str, str]] = {}
    for path_id, obj in resources.serialized(raw)["objects"].items():
        if obj["class"] == 115:
            reader = resources.Reader(raw, obj["offset"])
            reader.string()
            reader.pos += 20
            result[path_id] = tuple(reader.string() for _ in range(3))
    return result


def _find_unityfs_template(donor_zip: ZipFile) -> bytes:
    candidates = [
        n for n in donor_zip.namelist()
        if "asbresversion_" in n.lower() and n.endswith(".unity3d")
    ]
    if not candidates:
        candidates = sorted(
            (i.filename for i in donor_zip.infolist() if i.filename.endswith(".unity3d") and not i.is_dir()),
            key=lambda n: donor_zip.getinfo(n).file_size,
        )
    for name in candidates:
        raw = donor_zip.read(name)
        if raw.startswith(b"UnityFS"):
            env = UnityPy.load(raw)
            if any(o.class_id == 142 for o in env.objects):
                return raw
    raise ValueError("国服体验版 2.4 客户端中未找到可用的 UnityFS AssetBundle 模板")


def _find_text_asset_object(donor_zip: ZipFile):
    candidates = sorted(
        (
            i.filename
            for i in donor_zip.infolist()
            if i.filename.startswith("assets/bin/Data/")
            and not i.is_dir()
            and 0 < i.file_size < 2_000_000
        ),
        key=lambda n: donor_zip.getinfo(n).file_size,
    )
    for name in candidates:
        try:
            sf = next(iter(UnityPy.load(donor_zip.read(name)).files.values()))
        except Exception:
            continue
        if not hasattr(sf, "objects"):
            continue
        for obj in sf.objects.values():
            if obj.class_id == 49:
                return obj
    raise ValueError("国服体验版 2.4 客户端中未找到可用的 TextAsset 模板对象")


def _synthesize_data_version(template_raw: bytes, donor_zip: ZipFile, output: pathlib.Path) -> bytes:
    bundle = next(iter(UnityPy.load(template_raw).files.values()))
    target = next(iter(bundle.files.values()))
    index = next(o for o in target.objects.values() if o.class_id == 142)
    tree = index.read_typetree()

    ta_obj = _find_text_asset_object(donor_zip)
    target.types = [index.serialized_type, ta_obj.serialized_type]
    target.script_types = []
    target.externals = []

    index.type_id = 0
    index.path_id = 1
    ta_obj.type_id = 1
    ta_obj.path_id = 2

    ta_tree = ta_obj.read_typetree()
    ta_tree["m_Name"] = "PackageVersion"
    ta_tree["m_Script"] = ""
    if "m_PathName" in ta_tree:
        ta_tree["m_PathName"] = ""
    ta_obj.save_typetree(ta_tree)

    target.objects = {1: index, 2: ta_obj}
    ptr = {"m_FileID": 0, "m_PathID": 2}
    tree.update(
        m_Name="dataversion.unity3d",
        m_AssetBundleName="dataversion.unity3d",
        m_PreloadTable=[ptr],
        m_Container=[("assets/packageversion.txt", {"preloadIndex": 0, "preloadSize": 1, "asset": ptr})],
    )
    index.save_typetree(tree)
    cab = "CAB-" + hashlib.md5(b"dataversion.unity3d").hexdigest()
    bundle.files = {cab: target}
    plain = bundle.save(packer="lz4")
    xor_payload = bytes(b ^ 165 for b in plain)

    # Readback verify
    check_env = UnityPy.load(bytes(b ^ 165 for b in xor_payload))
    if "assets/packageversion.txt" not in check_env.container:
        raise ValueError("DataVersion.unity3d 回读校验失败：缺少 assets/packageversion.txt")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(xor_payload)
    return xor_payload


def _synthesize_baked24(
    template_raw: bytes,
    donor_apk: pathlib.Path,
    sea_apk: pathlib.Path,
    output: pathlib.Path,
) -> tuple[bytes, int]:
    bundle = next(iter(UnityPy.load(template_raw).files.values()))
    target = next(iter(bundle.files.values()))
    index = next(o for o in target.objects.values() if o.class_id == 142)
    tree = index.read_typetree()
    target.types = [index.serialized_type]
    target.script_types = []
    index.type_id = 0
    target.objects = {index.path_id: index}
    tree.update(m_Name=output.name, m_AssetBundleName=output.name, m_Container=[], m_PreloadTable=[])

    expected: dict[str, str] = {}
    with ZipFile(donor_apk) as src, ZipFile(sea_apk) as runtime:
        old_scripts, new_scripts = _scripts(src), _scripts(runtime)
        for record in resources.resource_map(donor_apk):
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
            (replacement,) = [key for key, value in new_scripts.items() if value == old_scripts[pid]]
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
            ptr = {"m_FileID": 0, "m_PathID": obj.path_id}
            tree["m_Container"].append((path, {"preloadIndex": len(expected), "preloadSize": 1, "asset": ptr}))
            tree["m_PreloadTable"].append(ptr)
            expected[path] = digest(raw)

    if not {"_baked/stringmap", "_baked/bakedmiscdatacombined"} <= expected.keys():
        raise ValueError("合成 baked24.unity3d 失败：缺少核心 _baked 对象")

    index.save_typetree(tree)
    cab_name = "CAB-" + digest("".join(expected.values()).encode("ascii"))[:32]
    bundle.files = {cab_name: target}
    payload = bundle.save(packer="lz4")

    actual = {path: digest(ptr.deref().get_raw_data()) for path, ptr in UnityPy.load(payload).container.items()}
    if actual != expected:
        raise ValueError("baked24.unity3d UnityFS 回读校验不一致")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    return payload, len(actual)


def synthesize_fixtures(sea_apk: pathlib.Path, donor_apk: pathlib.Path, stage_dir: pathlib.Path) -> dict:
    """Synthesize DataVersion.unity3d and data/baked24.unity3d inside stage_dir/tools/fixtures."""
    with ZipFile(donor_apk) as donor_zip:
        template_raw = _find_unityfs_template(donor_zip)
        dv_path = stage_dir / "tools" / "fixtures" / "DataVersion.unity3d"
        dv_bytes = _synthesize_data_version(template_raw, donor_zip, dv_path)

    baked_path = stage_dir / "tools" / "fixtures" / "data" / "baked24.unity3d"
    baked_bytes, baked_count = _synthesize_baked24(template_raw, donor_apk, sea_apk, baked_path)

    # Register both synthesized fixtures into stage_dir/manifest.json so Android r15_entry.py extracts them!
    manifest_path = stage_dir / "manifest.json"
    if manifest_path.is_file():
        report = json.loads(manifest_path.read_text(encoding="utf-8"))
        files = report.setdefault("files", [])
        by_path = {row["path"]: row for row in files}
        for rel, payload in (
            ("tools/fixtures/DataVersion.unity3d", dv_bytes),
            ("tools/fixtures/data/baked24.unity3d", baked_bytes),
        ):
            rec = {"path": rel, "sha256": digest(payload), "bytes": len(payload)}
            if rel in by_path:
                by_path[rel].update(rec)
            else:
                files.append(rec)
                by_path[rel] = rec
        manifest_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    return {
        "DataVersion.unity3d": {
            "size": len(dv_bytes),
            "sha256": digest(dv_bytes),
        },
        "baked24.unity3d": {
            "size": len(baked_bytes),
            "sha256": digest(baked_bytes),
            "baked_objects": baked_count,
        },
    }
