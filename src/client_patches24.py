"""Reproduce audited SEA 2.4 ARM client patches as raw ELF data.

This does not modify or build an APK. Weather remains OPEN.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
import copy
import struct
import uuid

ROOT = Path(__file__).resolve().parents[1]
OUT = (ROOT / 'work/r14-client').resolve()
ORIGINAL = 'd1640ccb856bc0b3a021c72c80a8b528bff0bbc8ac4700aa2a7ae0f1398bb6a5'
EXPECTED = '8e7c91c787b3f47747fee9ca51cac572c772651c91c8adb7ead8ef46d8672174'
OFFSET = 0x2fb3364
DAMAGE_INPUT = '8b9b8cb38c6e8208f0c96652e29044bdfb3f134264c6b35e15255a39a837ec0a'
DAMAGE_OUTPUT = '4f6cf43f17119603865bf5bb0b6dd2e56750efba8a65961d0a5a3dd55ce9f496'
DAMAGE_SITE = 0x262e354
DAMAGE_PREIMAGE = bytes.fromhex('0200a0e3dc0084e50400a0e1')
DAMAGE_CAVE = 0x41f0320
DAMAGE_ENTRY = DAMAGE_CAVE + 4
DAMAGE_CACHE = 0x4634668
DAMAGE_PATH = b'/data/data/com.miHoYo.bh3oversea/files/damage-mode.bin\0'
DAMAGE_CHANNELS = (0x08, 0x0c, 0x14, 0x10)
_PROGRAM_HEADER = struct.Struct('<8I')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _damage_helper():
    rules = json.loads((Path(__file__).resolve().parent / 'rules/native-patches.json').read_text(encoding='utf-8'))
    entry = rules['damage_switch']
    payload = bytes.fromhex(entry['payload_hex'])
    jump = bytes.fromhex(entry['jump_hex'])
    if hashlib.sha256(payload).hexdigest() != entry['payload_sha256']:
        raise ValueError('damage_switch payload checksum mismatch')
    return payload, jump


def _check_damage_instructions(payload, jump):
    from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs

    arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    original = [(op.mnemonic, op.op_str) for op in arm.disasm(DAMAGE_PREIMAGE, DAMAGE_SITE)]
    entry = list(arm.disasm(jump, DAMAGE_SITE))
    instructions = list(arm.disasm(payload[4:-len(DAMAGE_PATH)], DAMAGE_ENTRY))
    if (len(entry) != 1 or entry[0].mnemonic != 'b' or int(entry[0].op_str[1:], 16) != DAMAGE_ENTRY
            or len(instructions) * 4 != len(payload) - len(DAMAGE_PATH) - 4
            or [(op.mnemonic, op.op_str) for op in instructions[-4:-1]] != original
            or instructions[-1].mnemonic != 'b'
            or int(instructions[-1].op_str[1:], 16) != DAMAGE_SITE + 12):
        raise ValueError('damage trampoline failed ARM disassembly checks')
    for op in instructions[:-1]:
        if op.mnemonic.startswith('b') and op.op_str.startswith('#'):
            target = int(op.op_str[1:], 16)
            if not DAMAGE_ENTRY <= target <= instructions[-1].address or target % 4:
                raise ValueError('damage helper branch leaves its code range')


def build_damage_switch(raw):
    """Add the SEA 2.4 1×/20× selector to the audited post-feedback ARM ELF."""
    from metadata import Elf

    if digest(raw) != DAMAGE_INPUT:
        raise ValueError('unexpected SEA post-feedback ELF SHA-256')
    elf = Elf(raw)
    site = elf.offset(DAMAGE_SITE, len(DAMAGE_PREIMAGE), executable=True)
    if raw[site:site + len(DAMAGE_PREIMAGE)] != DAMAGE_PREIMAGE:
        raise ValueError('SEA damage site preimage mismatch')
    payload, jump = _damage_helper()
    _check_damage_instructions(payload, jump)
    # LOAD[RX] ends in an unused portion of a page, and LOAD[RW] ends in
    # zero-initialized BSS. Keep segment addresses/offsets and all sections.
    phoff, = struct.unpack_from('<I', raw, 28)
    entry_size, header_count = struct.unpack_from('<HH', raw, 42)
    if (entry_size, header_count) != (_PROGRAM_HEADER.size, 6):
        raise ValueError('unexpected SEA program header table')
    rx_offset, rw_offset = (phoff + entry_size * i for i in (1, 2))
    rx = list(_PROGRAM_HEADER.unpack_from(raw, rx_offset))
    rw = list(_PROGRAM_HEADER.unpack_from(raw, rw_offset))
    if (rx != [1, 0, 0, 0, DAMAGE_CAVE, DAMAGE_CAVE, 5, 0x10000]
            or rw != [1, 0x4200000, 0x4200000, 0x4200000, 0x3a54a8, 0x434668, 6, 0x10000]
            or rw[2] + rw[5] != DAMAGE_CACHE):
        raise ValueError('unexpected SEA damage segment preimages')
    cave_end = DAMAGE_CAVE + len(payload)
    if cave_end > (DAMAGE_CAVE | 0xfff) + 1 or any(raw[DAMAGE_CAVE:cave_end]):
        raise ValueError('SEA executable padding is unavailable')
    image = bytearray(raw)
    # The already-resolved path branches straight to site+8; that mov stays native.
    image[site:site + 4] = jump
    image[DAMAGE_CAVE:cave_end] = payload
    rx[4] = rx[5] = cave_end
    rw[5] += 4
    _PROGRAM_HEADER.pack_into(image, rx_offset, *rx)
    _PROGRAM_HEADER.pack_into(image, rw_offset, *rw)
    result = bytes(image)
    rebuilt = Elf(result)
    if (digest(result) != DAMAGE_OUTPUT
            or rebuilt.offset(DAMAGE_ENTRY, len(payload) - 4, executable=True) != DAMAGE_ENTRY
            or rebuilt.sections != elf.sections
            or any((header[6] & 3) == 3 for header in rebuilt.loads)):
        raise ValueError('SEA damage ELF layout failed readback')
    return result


def build_empty_shop_resource(apk_path, dest):
    """Make the missing SEA ShopDiscountAsset with an empty serialized list."""
    from donor import resources
    from build_baked24 import scripts
    from build_local24 import serialized
    from pack24 import encode_string

    if not Path(apk_path).is_file():
        raise FileNotFoundError(apk_path)
    path = '_exceloutputasset/shopdiscount'
    data = 'assets/bin/Data/'
    catalog = resources.resource_map(apk_path)
    if any(row['path'] == path for row in catalog):
        raise ValueError('shop discount resource already exists')
    template, = [r for r in catalog if r['path'] == '_exceloutputasset/textmap']
    with zipfile.ZipFile(apk_path) as apk:
        from metadata import records
        meta = apk.read('assets/bin/Data/Managed/Metadata/global-metadata.dat')
        h = struct.unpack_from('<64I', meta)
        if h[:2] != (0xFAB11BAF, 23):
            raise ValueError('unexpected SEA metadata version')
        types = records(meta, h[40], h[41], '<20I8H2I')
        fields = records(meta, h[24], h[25], '<4I')
        def string(index):
            start = h[6] + index
            return meta[start:meta.index(0, start)].decode()
        asset_type, = [row for row in types if string(row[0]) == 'ShopDiscountAsset' and string(row[1]) == 'MoleMole']
        if [string(fields[i][0]) for i in range(asset_type[12], asset_type[12] + asset_type[22])] != ['itemList', 'assetPath']:
            raise ValueError('unexpected ShopDiscountAsset fields')
        if b'_ExcelOutputAsset/ShopDiscount' not in meta:
            raise ValueError('missing reader asset path in metadata')
        ids = scripts(apk)
        target, = [pid for pid, name in ids.items()
                   if name == ('ShopDiscountAsset', 'MoleMole', 'Assembly-CSharp.dll')]
        source = serialized(apk.read(data + template['file']))
        obj = source.objects[template['path_id']]
        original = obj.get_raw_data()
        reader = resources.Reader(original, 28)
        if reader.string() != 'TextMap':
            raise ValueError('unexpected asset template')
        manager_scripts = serialized(apk.read(data + 'globalgamemanagers.assets'))
        props = manager_scripts.objects[target].read_typetree()['m_PropertiesHash']
        expected_hash = bytes(props[f'bytes[{i}]'] for i in range(16))
        if expected_hash.hex() != 'd8547575657194084738b8d25270e4ad':
            raise ValueError('unexpected SEA ShopDiscountAsset type hash')
        header = bytearray(original[:28])
        if struct.unpack_from('<i', header, 16)[0] != 1:
            raise ValueError('unexpected script reference')
        struct.pack_into('<q', header, 20, target)
        body = bytes(header) + encode_string('ShopDiscount') + struct.pack('<I', 0) + encode_string('_ExcelOutputAsset/ShopDiscount')
        obj.set_raw_data(body)
        typ = obj.serialized_type
        source.script_types[typ.script_type_index].local_identifier_in_file = target
        typ.old_type_hash = expected_hash
        typ.script_id = uuid.uuid5(uuid.NAMESPACE_URL, 'local24/MoleMole.ShopDiscountAsset').bytes
        payload = source.save()
        check = serialized(payload)
        if check.objects[template['path_id']].get_raw_data() != body:
            raise ValueError('shop asset readback mismatch')
        parsed = resources.serialized(payload)
        if parsed['scripts'] != [(1, target)]:
            raise ValueError('shop script reference readback mismatch')
        if check.objects[template['path_id']].serialized_type.old_type_hash != expected_hash:
            raise ValueError('shop type hash readback mismatch')
        filename = digest(payload)[:32]
        if data + filename in apk.namelist():
            raise ValueError('shop asset filename collision')
        manager = serialized(apk.read(data + 'globalgamemanagers'))
        index, = [entry for entry in manager.objects.values() if entry.class_id == 147]
        raw = index.get_raw_data()
        count, = struct.unpack_from('<I', raw)
        end = 4 + sum(len(encode_string(row['path'])) + 12 for row in catalog)
        if count != len(catalog) or end > len(raw):
            raise ValueError('unexpected ResourceManager index')
        external = copy.copy(manager.externals[template['file_id'] - 1])
        external.path = filename
        manager.externals.append(external)
        entry = encode_string(path) + struct.pack('<iq', len(manager.externals), template['path_id'])
        index.set_raw_data(struct.pack('<I', count + 1) + raw[4:end] + entry + raw[end:])
        manager_bytes = manager.save()
        dest.mkdir(parents=True, exist_ok=False)
        (dest / 'globalgamemanagers').write_bytes(manager_bytes)
        (dest / filename).write_bytes(payload)
        (dest / 'shop-resource.json').write_text(json.dumps({'path': path, 'file': filename,
            'path_id': template['path_id'], 'script_id': target, 'type_hash': expected_hash.hex(),
            'asset_sha256': digest(payload), 'manager_sha256': digest(manager_bytes)}, indent=2), encoding='utf-8')
        print('ShopDiscount empty asset:', path, 'script', target, 'SHA-256', digest(payload))


def verify_empty_shop_resource(apk_path):
    from donor import resources
    from build_local24 import serialized
    path = '_exceloutputasset/shopdiscount'
    records = [row for row in resources.resource_map(apk_path) if row['path'] == path]
    if len(records) != 1:
        raise ValueError('shop resource mapping missing or duplicated')
    row = records[0]
    with zipfile.ZipFile(apk_path) as apk:
        payload = apk.read('assets/bin/Data/' + row['file'])
        file = serialized(payload)
        obj = file.objects[row['path_id']]
        if obj.serialized_type.old_type_hash.hex() != 'd8547575657194084738b8d25270e4ad':
            raise ValueError('shop resource type hash mismatch')
        if resources.serialized(payload)['scripts'] != [(1, 3751)]:
            raise ValueError('shop resource script mismatch')
        raw = obj.get_raw_data()
        reader = resources.Reader(raw, 28)
        if (reader.string() != 'ShopDiscount' or reader.read('i') != 0 or
                reader.string() != '_ExcelOutputAsset/ShopDiscount' or reader.pos != len(raw)):
            raise ValueError('shop resource body is not an empty list')
        print('Verified resource mapping, SEA script/type and zero-row list:', row, digest(payload))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('xapk', type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--feedback-r9', action='store_true', help='patch feedback entry on the pinned r9 APK')
    p.add_argument('--shop-resource', action='store_true', help='construct an empty SEA ShopDiscount asset')
    p.add_argument('--verify-shop-resource', action='store_true', help='verify an assembled APK shop asset')
    args = p.parse_args()
    dest = args.output.resolve()
    if args.verify_shop_resource:
        verify_empty_shop_resource(args.xapk)
        return
    if args.shop_resource:
        allowed = [(ROOT / 'work' / name).resolve() for name in ('r16-client', 'r17-client', 'r18-client')]
        if not any(dest.is_relative_to(root) for root in allowed) or dest.exists():
            p.error('shop resource output must be a new directory under work/r16-client, work/r17-client or work/r18-client')
        build_empty_shop_resource(args.xapk, dest)
        return
    if not dest.is_relative_to(OUT) or dest.exists():
        p.error('output must be a new file inside work/r14-client')
    if args.feedback_r9:
        with zipfile.ZipFile(args.xapk) as apk:
            original = apk.read('lib/armeabi-v7a/libil2cpp.so')
        offset = 0x1cde594
        before = bytes.fromhex('f04f2de91cb08de224d04de20040a0e1')
        if digest(original) != '1de666dc967fa95f3fd5962ac93febb425480be2ed8b5bcae5b0c59370723d50' or original[offset:offset+16] != before:
            raise ValueError('r9 ELF or feedback entry preimage mismatch')
        result = original[:offset] + bytes.fromhex('1eff2fe1') + original[offset+4:]
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as f:
            f.write(result)
        if dest.read_bytes() != result:
            raise ValueError('ELF readback mismatch')
        print(json.dumps({'input_sha256': digest(original), 'output_sha256': digest(result),
                          'offset': hex(offset), 'before': before[:4].hex(),
                          'after': result[offset:offset+4].hex(), 'output': str(dest)}))
        return
    doc = (ROOT / 'tools/phase2-controlflow-patch.md').read_text(encoding='utf-8')
    blocks = re.findall(r'```text\s+([a-f0-9\s]+)```', doc)
    before, after = (bytes.fromhex(b) for b in blocks[:2])
    if len(before) != 188 or len(after) != 188:
        raise ValueError('Unexpected patch document')
    with zipfile.ZipFile(args.xapk) as outer:
        with outer.open('com.miHoYo.bh3oversea.apk') as member, zipfile.ZipFile(member) as apk:
            original = apk.read('lib/armeabi-v7a/libil2cpp.so')
    if digest(original) != ORIGINAL or original[OFFSET:OFFSET + 188] != before:
        raise ValueError('Original SEA ELF or patch preimage mismatch')
    result = original[:OFFSET] + after + original[OFFSET + 188:]
    if digest(result) != EXPECTED:
        raise ValueError('Patched ELF hash mismatch')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as f:
        f.write(result)
    if digest(dest.read_bytes()) != EXPECTED:
        raise ValueError('ELF readback mismatch')
    print(json.dumps({'input_sha256': ORIGINAL, 'output_sha256': EXPECTED,
                      'offset': hex(OFFSET), 'bytes': 188, 'output': str(dest)}))


if __name__ == '__main__':
    main()
