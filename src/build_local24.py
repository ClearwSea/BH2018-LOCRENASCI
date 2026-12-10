"""Build a SEA local-resources APK from the signed Dispatch base and v17 donor."""
import argparse
import copy
import shutil
import struct
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import UnityPy
from build_baked24 import scripts
from build_sea24 import LIB, is_signature, sha, sign_apk, signing_inputs
from metadata import Elf
from donor import DonorDecoder, resources
from modules24.economy_gacha import SHOP_NAMES, SHOP_TEXT_KEYS
from pack24 import encode_string, digest
from packager24 import battle_lab_resources

DATA = "assets/bin/Data/"
MANAGER = DATA + "globalgamemanagers"
AGREEMENT_PATHS = ("data/agreement1", "data/agreement2")
ENDLESS_TEXT = {
    'Menu_Label_EndlessDynamicHardLevel': '核心温度：#1,000℃',
    'Menu_Desc_EndlessDynamicHardLevelIncrease': '深渊核心的温度上升到#1,000℃，敌人更加狂躁了！',
    'Menu_Desc_EndlessDynamicHardLevelDecrease': '深渊核心的温度下降到#1,000℃，敌人似乎冷静下来了。',
}


def rewrite_endless_text(raw, start, count):
    reader = resources.Reader(raw, start)
    pieces, found = [], set()
    for _ in range(count):
        entry = reader.pos
        key = reader.string()
        value_start = reader.pos
        reader.string()
        if key not in ENDLESS_TEXT:
            pieces.append(raw[entry:reader.pos])
            continue
        if key in found:
            raise ValueError('duplicate endless temperature text')
        length, = struct.unpack_from('<i', raw, value_start)
        original = raw[value_start+4:value_start+4+length]
        if original != ENDLESS_TEXT[key].encode('utf-8'):
            raise ValueError('unexpected endless temperature text preimage')
        pieces.append(raw[entry:value_start] + encode_string(ENDLESS_TEXT[key].replace('#1,000', '#1')))
        found.add(key)
    if found != set(ENDLESS_TEXT):
        raise ValueError('missing endless temperature text')
    return b''.join(pieces), reader.pos


def serialized(raw):
    file, = UnityPy.load(raw).files.values()
    return file


def relocate(raw, path_id, old, new):
    info = resources.serialized(raw)
    obj, = info["objects"].values()
    if (list(info["objects"]) != [path_id] or obj["class"] != 114 or
            info["externals"] != ["globalgamemanagers.assets"] or obj["script_index"] != 0):
        raise ValueError("Unexpected donor object layout")
    slot = obj["offset"] + 16
    ref = struct.unpack_from("<iq", raw, slot)
    if ref[0] != 1 or info["scripts"] != [ref]:
        raise ValueError("Unexpected MonoScript reference")
    pid, = [key for key, name in new.items() if name == old[ref[1]]]
    entry = (info["scripts_at"] + 8 + 3) & ~3
    if struct.unpack_from("<q", raw, entry)[0] != ref[1]:
        raise ValueError("Script table offset mismatch")
    payload = bytearray(raw)
    for at in (slot + 4, entry):
        struct.pack_into("<q", payload, at, pid)
    return payload


def localized_textmap(src, sea, record, old, new, language, *, practice=False):
    source = src.read(DATA + record["file"])
    if digest(source[4096:]) != "f9102453381d5ab0f4d711c0deb850637485edc19660ecd788a74afb7e79e337":
        raise ValueError("Unexpected client24 TextMap payload")
    file = serialized(bytes(relocate(source, record["path_id"], old, new)))
    obj = file.objects[record["path_id"]]
    script_file = serialized(sea.read(DATA + "globalgamemanagers.assets"))
    name = "TextMap_" + language
    path = "_ExcelOutputAsset/" + name
    target_pid, = [pid for pid, script in new.items()
                   if script == (name + "Asset", "MoleMole", "Assembly-CSharp.dll")]
    properties = script_file.objects[target_pid].read_typetree()["m_PropertiesHash"]
    typ = obj.serialized_type
    if typ.old_type_hash != bytes(properties[f"bytes[{i}]"] for i in range(16)):
        raise ValueError("SEA Chinese TextMap serialization hash mismatch")
    raw = obj.get_raw_data()
    reader = resources.Reader(raw, 28)
    if reader.string() != "TextMap":
        raise ValueError("Invalid donor table name")
    count = reader.read("i")
    if count != 63024:
        raise ValueError("Incomplete Chinese TextMap")
    entries_start = reader.pos
    donor_keys = set()
    for _ in range(count):
        donor_keys.add(reader.string())
        reader.string()
    end = reader.pos
    entries, checked_end = rewrite_endless_text(raw, entries_start, count)
    if checked_end != end:
        raise ValueError('TextMap entry boundary mismatch')
    if reader.string() != "_ExcelOutputAsset/TextMap" or reader.pos != len(raw):
        raise ValueError("Invalid TextMap assetPath")
    header = bytearray(raw[:28])
    struct.pack_into("<q", header, 20, target_pid)
    labels = {key: SHOP_NAMES[identity] for identity, key in SHOP_TEXT_KEYS.items()}
    labels.update({
        "Menu_MihoyoFBLoginBtn": "一键离线登录",
        "Menu_GoogleAccountLogin": "一键离线登录",
        "Menu_GameCenterAccountLogin": "一键离线登录",
        "Menu_MihoyoAccountLogin": "离线登录",
        "Menu_MihoyoAccountLogin_2": "离线登录",
        "Menu_MihoyoAccountRegister": "离线登录",
        "Menu_MihoyoChangeUser": "切换账号",
        "Menu_MihoyoTryUser": "游客登录",
        "Menu_Title_Unbind": "解绑",
        "LoginOrRegister_LoginBtnText": "离线登录",
        "LoginOrRegister_RegisterBtnText": "离线登录",
    })
    if practice:
        native_labels = battle_lab_resources.localized_labels(language)
        if labels.keys() & native_labels.keys():
            raise ValueError('duplicate local TextMap key')
        labels.update(native_labels)
    if donor_keys.intersection(labels):
        raise ValueError("Local TextMap key collision")
    encoded_labels = b"".join(encode_string(key) + encode_string(value) for key, value in labels.items())
    body = (bytes(header) + encode_string(name) + struct.pack("<i", count + len(labels))
            + entries + encoded_labels + encode_string(path))
    obj.set_raw_data(body)
    file.script_types[typ.script_type_index].local_identifier_in_file = target_pid
    # Local type identifier for this newly authored file. Runtime binding uses the SEA PPtr.
    typ.script_id = uuid.uuid5(uuid.NAMESPACE_URL, f"local24/MoleMole.{name}Asset").bytes
    payload = file.save()
    check = resources.serialized(payload)
    if check["scripts"] != [(1, target_pid)] or serialized(payload).objects[obj.path_id].get_raw_data() != body:
        raise ValueError("Chinese TextMap readback mismatch")
    return path.lower(), payload


def apply_dispatch_flag(raw):
    elf = Elf(raw)
    native = bytearray(raw)
    # An absent override normally retains the enabled SEA default. Apply zero
    # for this case. Supplied data/resource overrides still read +0x26/+0x27.
    for va, before, after in (
        # Local build: take the original PlayNewVersionPV=false branch to NormalLogin.
        (0x1e045c0, "0b00001a", "0b0000ea"),
        (0x1371198, "1400000a", "0060a003"),  # beq skip -> moveq r6, #0
        (0x13711a0, "2660d1e5", "2660d115"),  # ldrb -> ldrbne
        (0x13711f8, "1100000a", "0060a003"),  # moveq r6, #0
        (0x1371200, "2760d1e5", "2760d115"),  # ldrbne r6, [r1, #0x27]
    ):
        offset = elf.offset(va, 4, executable=True)
        if native[offset:offset + 4] != bytes.fromhex(before):
            raise ValueError(f"SEA dispatch preimage mismatch at {va:#x}")
        native[offset:offset + 4] = bytes.fromhex(after)
    return native


def build(base, donor, output, *, practice=False):
    # Whole-APK hash is reference-only; ELF & ResourceManager preimages are verified
    original = resources.resource_map(base)
    existing = {r["path"]: r for r in original}
    candidates = [r for r in resources.resource_map(donor)
                if r["path"].startswith(("_baked/", "_exceloutputasset/", "data/", "lua/"))]
    paths = {r["path"] for r in candidates}
    if (len(paths) != len(candidates) or
            sum(p.startswith(("_baked/", "_exceloutputasset/")) for p in paths) != 441 or
            sum(p.startswith("data/") for p in paths) != 554 or
            sum(p.startswith("data/_exceloutput/") for p in paths) != 525 or
            sum(p.startswith("lua/") for p in paths) != 2349):
        raise ValueError("Incomplete donor catalog")
    selected = [r for r in candidates if r["path"] not in existing]
    expected = {}
    with ZipFile(base) as sea, ZipFile(donor) as src, ZipFile(output, "x", ZIP_DEFLATED) as out:
        old, new = scripts(src), scripts(sea)
        manager = serialized(sea.read(MANAGER))
        donor_manager = serialized(src.read(MANAGER))
        index, = [obj for obj in manager.objects.values() if obj.class_id == 147]
        raw = index.get_raw_data()
        count, = struct.unpack_from("<I", raw)
        end = 4 + sum(len(encode_string(r["path"])) + 12 for r in original)
        if count != len(original) or end > len(raw):
            raise ValueError("Unexpected ResourceManager layout")
        entries = bytearray(raw[4:end])
        by_path = {r["path"]: r for r in candidates}
        if practice:
            practice_decoder = DonorDecoder(src)
            battle_lab_resources.verify_catalog(src, by_path, practice_decoder, patched=False)
            if existing.keys() & {battle_lab_resources.STAGE_PATH, battle_lab_resources.TYPED_STAGE_PATH,
                                  battle_lab_resources.LUA_PATH}:
                raise ValueError('practice client resource collides with base mapping')
        for path in paths.intersection(existing):
            member = DATA + existing[path]["file"]
            if member in sea.NameToInfo:
                expected[member] = digest(sea.read(member))
                continue
            record = by_path[path]
            payload = src.read(DATA + record["file"])
            layout = resources.serialized(payload)
            if (list(layout["objects"]) != [existing[path]["path_id"]] or
                    layout["objects"][existing[path]["path_id"]]["class"] != 49 or
                    layout["scripts"] or layout["externals"]):
                raise ValueError(f"Unsupported existing mapping: {path}")
            out.writestr(member, payload)
            expected[member] = digest(payload)
        agreements = {}
        for record in selected:
            member = DATA + record["file"]
            if member in sea.NameToInfo or member in expected:
                raise ValueError(f"File collision: {member}")
            payload = src.read(member)
            layout = resources.serialized(payload)
            obj, = layout["objects"].values()
            if obj["class"] == 114:
                payload = relocate(payload, record["path_id"], old, new)
            elif (obj["class"] != 49 or list(layout["objects"]) != [record["path_id"]]
                  or layout["externals"] or layout["scripts"]):
                raise ValueError(f"Unsupported asset layout: {member}")
            if practice and record['path'] == battle_lab_resources.STAGE_PATH:
                payload = battle_lab_resources.modified_stage(payload, record['path_id'])
            if practice and record['path'] == battle_lab_resources.TYPED_STAGE_PATH:
                payload = battle_lab_resources.modified_typed_stage(bytes(payload), record['path_id'], practice_decoder)
            out.writestr(member, payload)
            expected[member] = digest(payload)
            manager.externals.append(donor_manager.externals[record["file_id"] - 1])
            entries.extend(encode_string(record["path"]))
            pointer = struct.pack("<iq", len(manager.externals), record["path_id"])
            entries.extend(pointer)
            if record["path"] in AGREEMENT_PATHS:
                if obj["class"] != 49:
                    raise ValueError(f"Expected agreement TextAsset: {member}")
                agreements[record["path"]] = pointer
        # The language keys share the donor's unsuffixed agreement bodies.
        for source_path in AGREEMENT_PATHS:
            source = by_path[source_path]
            for language in ("cn", "en", "th", "vn"):
                path = f"{source_path}_{language}"
                if path in existing or path in by_path:
                    raise ValueError(f"Agreement mapping collision: {path}")
                entries.extend(encode_string(path) + agreements[source_path])
                selected.append(dict(path=path, file=source["file"], path_id=source["path_id"]))
        source = by_path["_exceloutputasset/textmap"]
        for language in ("cn", "en", "th", "vn"):
            path, payload = localized_textmap(src, sea, source, old, new, language, practice=practice)
            filename = digest(payload)[:32]
            member = DATA + filename
            if path in existing or path in by_path or member in expected or member in sea.NameToInfo:
                raise ValueError("Chinese TextMap mapping collision")
            out.writestr(member, payload)
            expected[member] = digest(payload)
            external = copy.copy(donor_manager.externals[source["file_id"] - 1])
            external.path = filename
            manager.externals.append(external)
            entries.extend(encode_string(path) + struct.pack("<iq", len(manager.externals), source["path_id"]))
            selected.append(dict(path=path, file=filename, path_id=source["path_id"]))
        if practice:
            source = by_path[battle_lab_resources.LUA_TEMPLATE]
            path_id = source['path_id']
            payload = battle_lab_resources.script_asset(src.read(DATA + source['file']), path_id)
            filename = digest(payload)[:32]
            member = DATA + filename
            if member in expected or member in sea.NameToInfo:
                raise ValueError('practice Lua member collision')
            out.writestr(member, payload)
            expected[member] = digest(payload)
            external = copy.copy(donor_manager.externals[source["file_id"] - 1])
            external.path = filename
            manager.externals.append(external)
            path = battle_lab_resources.LUA_PATH
            entries.extend(encode_string(path) + struct.pack('<iq', len(manager.externals), path_id))
            selected.append(dict(path=path, file=filename, path_id=path_id))
        index.set_raw_data(struct.pack("<I", count + len(selected)) + entries + raw[end:])
        for info in sea.infolist():
            if is_signature(info.filename):
                continue
            with out.open(copy.copy(info), "w") as target:
                if info.filename == MANAGER:
                    target.write(manager.save())
                elif info.filename == LIB:
                    target.write(apply_dispatch_flag(sea.read(LIB)))
                else:
                    with sea.open(info) as source:
                        shutil.copyfileobj(source, target, 1024 * 1024)
    catalog = resources.resource_map(output)
    keys = ("path", "file", "path_id")
    if (catalog[:count] != original or
            [[r[k] for k in keys] for r in catalog[count:]] != [[r[k] for k in keys] for r in selected]):
        raise ValueError("ResourceManager readback mismatch")
    with ZipFile(output) as apk:
        if apk.testzip() or any(digest(apk.read(name)) != checksum for name, checksum in expected.items()):
            raise ValueError("APK readback mismatch")
        if practice:
            battle_lab_resources.verify_catalog(apk, {r['path']: r for r in catalog}, practice_decoder, patched=True)
    print(len(selected), "local resource mappings verified", sha(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "donor", "output"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dev-sign", action="store_true")
    mode.add_argument("--sign", action="store_true", help="use the SEA build signing configuration")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)
        unsigned = stage / "unsigned.apk"
        build(args.base, args.donor, unsigned)
        if args.sign or args.dev_sign:
            result = stage / "signed.apk"
            sign_apk(unsigned, stage / "aligned.apk", result, *signing_inputs(args.dev_sign), dev=args.dev_sign)
        else:
            result = unsigned
        result.rename(args.output)


