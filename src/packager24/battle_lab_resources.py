"""Compose the original practice scenario against the authenticated SEA resources."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import struct
from zipfile import ZipFile

STAGE_ID = 10998
STAGE_PATH = 'data/_exceloutput/stagedata_main'
TYPED_STAGE_PATH = '_exceloutputasset/stagedata_main'
TYPED_ROW = 'MoleMole.LevelMetaData'
LUA_NAME = 'Lua/Levels/GM/Battle-Lab.lua'
LUA_PATH = LUA_NAME.lower()
LUA_TEMPLATE = 'lua/base/leveldesignnormal.lua'
SCRIPT = Path(__file__).with_name('battle-lab.lua')
TITLE = 'GM_BattleLab_Name'
DETAIL = 'GM_BattleLab_Detail'
TEXTS = {
    'cn': ('虚拟训练场', '练习攻击。零体力，无通关奖励。'),
    'en': ('Virtual Training Ground', 'Practice attacks with your current team. No stamina cost or clear rewards.'),
    'th': ('สนามฝึกเสมือนจริง', 'ฝึกโจมตีด้วยทีมปัจจุบัน ไม่ใช้พลังงานและไม่มีรางวัลผ่านด่าน'),
    'vn': ('Sân tập ảo', 'Luyện tấn công với đội hình hiện tại. Không tốn thể lực và không có thưởng vượt ải.'),
}
STAGE_CATALOGS = (
    'trainingleveldata', 'stagetutorialdata', 'stagedata_main', 'stagedata_activity',
    'stagedata_mp', 'stagedata_story', 'stagedata_storymapped', 'mpstagedata', 'roguestagedata',
)
BAKED = {
    '_baked/bakedabilitydata': 'e7bd7e03171b0773b0cf925b1b99f01d7ef1263c39001a77764fe37022c47fa6',
    '_baked/stringmap': 'eaca90f0d07c425670ef3b0fba2b28f5a92664bedc0b23dfea416d07f57cb3dc',
}
MODELS = {'UlyssesFast': ('UL_020', '2'), 'DeadWalker': ('DG_010', '1'), 'RobotAssistant': ('RO_020', '3')}
CAPABILITIES = ('model', 'ai', 'hp', 'reset', 'life', 'shield', 'sp')


def localized_labels(language):
    return dict(zip((TITLE, DETAIL), TEXTS[language], strict=True))


def rows(payload):
    table = csv.DictReader(StringIO(payload.decode('utf-8-sig'), newline=''), delimiter='\t')
    records = list(table)
    return table.fieldnames, records


def practice_table(payload):
    fields, old_rows = rows(payload)
    if fields is None or any(None in row or None in row.values() for row in old_rows):
        raise ValueError('invalid SEA stage table field count')
    training, = [r for r in old_rows if r['levelId'] == '901001']
    source, = [r for r in old_rows if r['levelId'] == '10202']
    if any(r['levelId'] == str(STAGE_ID) for r in old_rows):
        raise ValueError('duplicate practice stage ID')
    if (training['type'], training['battleType'], source['luaFile']) != (
            '13', '1', 'Lua/Levels/MainLine_Stage02/Level 2-2.lua'):
        raise ValueError('unexpected SEA training and environment references')
    practice = dict(training, levelId=str(STAGE_ID), Comment='Virtual Training Ground',
                    name=TITLE, tag='0', scoinInside='0', firstDisplayDropList='',
                    firstDropList='0', recommendPlayerLevel='1', unlockPlayerLevel='1',
                    preLevelID='0', displayTitle=TITLE, displayDetail=DETAIL,
                    briefPicPath=source['briefPicPath'], detailPicPath=source['detailPicPath'],
                    luaFile=LUA_NAME, challengeList='', hardLevel='13', hardCoeff='13',
                    reviveTimes='0', loseDescList='', MonsterAttrShow='2', StageDetailID='0')
    if set(practice) != set(fields):
        raise ValueError('practice stage field contract changed')
    if not payload.endswith(b'\n'):
        raise ValueError('unterminated SEA stage TSV')
    ending = b'\r\n' if payload.endswith(b'\r\n') else b'\n'
    candidate = payload + '\t'.join(practice[name] for name in fields).encode('utf-8') + ending
    new_fields, new_rows = rows(candidate)
    if (new_fields, new_rows) != (fields, [*old_rows, practice]):
        raise ValueError('practice stage TSV readback mismatch')
    return candidate


def _text_asset(template, path_id, name, payload, *, change_name=False):
    from build_local24 import serialized
    from donor import resources
    from pack24 import aligned, encode_string

    file = serialized(template)
    obj, = file.objects.values()
    if obj.path_id != path_id or obj.class_id != 49 or file.externals or file.script_types:
        raise ValueError('invalid practice TextAsset template')
    raw = obj.get_raw_data()
    original_name, original_payload = resources.text_asset(raw)
    tail_at = len(encode_string(original_name)) + len(aligned(struct.pack('<i', len(original_payload)) + original_payload))
    if raw[tail_at:] != bytes(4) or (not change_name and name != original_name):
        raise ValueError('unexpected SEA TextAsset tail or name')
    value = encode_string(name) + aligned(struct.pack('<i', len(payload)) + payload) + raw[tail_at:]
    obj.set_raw_data(value)
    result = file.save()
    check = serialized(result).objects[path_id]
    if (check.class_id != 49 or check.get_raw_data() != value or
            resources.text_asset(check.get_raw_data()) != (name, payload)):
        raise ValueError('practice TextAsset readback failed')
    return result


def modified_stage(original, path_id):
    from build_local24 import serialized
    from donor import resources

    name, payload = resources.text_asset(serialized(original).objects[path_id].get_raw_data())
    return _text_asset(original, path_id, name, practice_table(payload))


def _typed_practice(training, source):
    return dict(training, levelId=STAGE_ID, name=TITLE, tag=[0], scoinInside=0.0,
                firstDisplayDropList=[], firstDropList='0', recommendPlayerLevel=1,
                unlockPlayerLevel=1, preLevelID=[0], displayTitle=TITLE, displayDetail=DETAIL,
                briefPicPath=source['briefPicPath'], detailPicPath=source['detailPicPath'],
                luaFile=LUA_NAME, challengeList=[], hardLevel=13, HardCoeff=13,
                reviveTimes=0, loseDescList=[], MonsterAttrShow=[2], StageDetailID=0)


def _encode_typed_change(field, value):
    from pack24 import encode_string

    if type(value) is str:
        return encode_string(value)
    if type(value) is int:
        return struct.pack('<i', value)
    if type(value) is float:
        return struct.pack('<f', value)
    if type(value) is list and all(type(item) is int for item in value):
        return struct.pack('<i' + 'i' * len(value), len(value), *value)
    raise ValueError('unsupported native practice row field: ' + field)


def modified_typed_stage(original, path_id, decoder):
    """Append to the ScriptableObject used by LevelMetaDataReader."""
    from build_local24 import serialized
    from donor import resources

    file = serialized(original)
    obj, = file.objects.values()
    if obj.class_id != 114 or obj.path_id != path_id:
        raise ValueError('unexpected SEA typed StageData_MainAsset object')
    raw = obj.get_raw_data()
    reader = resources.Reader(raw, 28)
    if reader.string() != 'StageData_Main':
        raise ValueError('unexpected SEA typed StageData_MainAsset name')
    count_at = reader.pos
    count = reader.read('i')
    spans = []
    old_rows = decoder.rows(raw, TYPED_ROW, spans)
    training_index, = [i for i, row in enumerate(old_rows) if row['levelId'] == 901001]
    source, = [row for row in old_rows if row['levelId'] == 10202]
    training = old_rows[training_index]
    if (count != len(old_rows) or any(row['levelId'] == STAGE_ID for row in old_rows) or
            (training['type'], training['battleType']) != (13, 1)):
        raise ValueError('unexpected SEA typed training preimage')
    practice = _typed_practice(training, source)
    reader.pos = spans[training_index][0]
    pieces = []
    for name, pointer in decoder.fields(decoder.names[TYPED_ROW]):
        start = reader.pos
        value = decoder.value(reader, pointer)
        if value != training[name]:
            raise ValueError('SEA typed training field preimage mismatch: ' + name)
        pieces.append(raw[start:reader.pos] if value == practice[name]
                      else _encode_typed_change(name, practice[name]))
    if reader.pos != spans[training_index][1]:
        raise ValueError('typed practice template row boundary changed')
    payload_end = spans[-1][1]
    candidate = (raw[:count_at] + struct.pack('<i', count + 1) + raw[count_at + 4:payload_end]
                 + b''.join(pieces) + raw[payload_end:])
    if decoder.rows(candidate, TYPED_ROW) != [*old_rows, practice]:
        raise ValueError('typed practice row readback mismatch')
    obj.set_raw_data(candidate)
    result = file.save()
    check = serialized(result).objects[path_id]
    if check.class_id != 114 or check.get_raw_data() != candidate:
        raise ValueError('typed practice asset readback mismatch')
    return result


def script_asset(template, path_id):
    return _text_asset(template, path_id, 'battle-lab.lua', SCRIPT.read_bytes(), change_name=True)


def _verify_abilities(ability, stringmap):
    from donor import resources

    reader = resources.Reader(stringmap, 28)
    if reader.string() != 'StringMap':
        raise ValueError('unexpected practice StringMap identity')
    strings = [reader.string() for _ in range(reader.read('I'))]
    if reader.read('I') != 0x0AE0E230 or reader.pos != len(stringmap):
        raise ValueError('unexpected practice StringMap boundary')
    reader = resources.Reader(ability, 28)
    if reader.string() != 'BakedAbilityData':
        raise ValueError('unexpected practice AbilityData identity')
    entry_count = reader.read('I')
    end = reader.pos + entry_count * 8
    entries = list(struct.iter_unpack('<II', ability[reader.pos:end]))
    reader.pos = end
    override_count = reader.read('I')
    end = reader.pos + override_count * 12
    overrides = list(struct.iter_unpack('<III', ability[reader.pos:end]))
    reader.pos = end
    packed_size = reader.read('I')
    packed = ability[reader.pos:reader.pos + packed_size]
    reader.pos += packed_size
    reader.align()
    if (reader.read('I') != 0x5DC6E40E or reader.pos != len(ability) or
            any(key >= len(strings) or offset >= len(packed) for key, offset in entries) or
            any(max(key, variant) >= len(strings) or offset >= len(packed) for key, variant, offset in overrides)):
        raise ValueError('invalid practice AbilityData index or boundary')
    named_entries = {strings[key]: offset for key, offset in entries}
    named_overrides = {(strings[key], strings[variant]): offset for key, variant, offset in overrides}
    scopes = {
        'Monster_Invincible_WithoutEffect': named_entries['Monster_Invincible_WithoutEffect'],
        'MP_Monster_HPRatio': named_entries['MP_Monster_HPRatio'],
        'Elite_EliteShield': named_entries['Elite_EliteShield'],
        'Level_Avatar_FullSP': named_entries['Level_Avatar_FullSP'],
    }
    for model in MODELS:
        if ('Elite_EliteShield', model) in named_overrides:
            scopes['Elite_EliteShield:' + model] = named_overrides['Elite_EliteShield', model]
    starts = sorted({*named_entries.values(), *named_overrides.values(), len(packed)})
    return {name: sha256(packed[start:starts[starts.index(start) + 1]]).hexdigest()
            for name, start in scopes.items()}


def verify_catalog(archive, index, decoder, *, patched):
    """Validate table identity, Lua wire format and the unmodified native packed pair."""
    from build_local24 import DATA, serialized
    from donor import resources

    def get(path, class_id):
        record = index[path]
        obj = serialized(archive.read(DATA + record['file'])).objects[record['path_id']]
        if obj.class_id != class_id:
            raise ValueError('unexpected practice resource class: ' + path)
        return obj.get_raw_data()

    stage = None
    for leaf in STAGE_CATALOGS:
        path = 'data/_exceloutput/' + leaf
        _, content = resources.text_asset(get(path, 49))
        _, data = rows(content)
        ids = [r for r in data if any(r.get(key) == str(STAGE_ID) for key in ('levelId', 'LevelID', 'StoryID', 'level'))]
        if len(ids) != int(patched and path == STAGE_PATH):
            raise ValueError('unexpected practice ID occurrences: ' + path)
        if ids:
            stage, = ids
    typed = decoder.rows(get(TYPED_STAGE_PATH, 114), TYPED_ROW)
    typed_rows = [row for row in typed if row['levelId'] == STAGE_ID]
    if len(typed_rows) != int(patched):
        raise ValueError('unexpected practice ID count in native LevelMetaData')
    baked = {path: get(path, 114) for path in BAKED}
    for path, expected in BAKED.items():
        if sha256(baked[path][28:]).hexdigest() != expected:
            raise ValueError('changed packed ability/StringMap payload: ' + path)
    roots = _verify_abilities(baked['_baked/bakedabilitydata'], baked['_baked/stringmap'])
    _, content = resources.text_asset(get('data/_exceloutput/monsterconfigdata', 49))
    _, monsters = rows(content)
    observed = {row['monsterName']: (row['subTypeName'], row['Nature']) for row in monsters
                if row['monsterName'] in MODELS and row['typeName'] == 'Default'}
    if observed != MODELS:
        raise ValueError('native model references for practice changed')
    if not patched:
        if LUA_PATH in index:
            raise ValueError('practice Lua path collision')
        return
    if stage['luaFile'] != LUA_NAME or stage['name'] != TITLE or stage['staminaCost'] != '0':
        raise ValueError('wrong practice stage readback')
    training, = [row for row in typed if row['levelId'] == 901001]
    source, = [row for row in typed if row['levelId'] == 10202]
    if typed_rows != [_typed_practice(training, source)]:
        raise ValueError('wrong native practice LevelMetaData row')
    if resources.text_asset(get(LUA_PATH, 49)) != ('battle-lab.lua', SCRIPT.read_bytes()):
        raise ValueError('practice Lua body readback failed')
    for language, expected in TEXTS.items():
        mapping = resources.Reader(get('_exceloutputasset/textmap_' + language, 114), 28)
        if mapping.string() != 'TextMap_' + language:
            raise ValueError('practice label language mismatch')
        found = {}
        for _ in range(mapping.read('i')):
            key, value = mapping.string(), mapping.string()
            if key in (TITLE, DETAIL):
                if key in found:
                    raise ValueError('duplicate practice TextMap key')
                found[key] = value
        if tuple(found.get(key) for key in (TITLE, DETAIL)) != expected:
            raise ValueError('practice labels readback failed for ' + language)
    return {'stage_id': STAGE_ID, 'typed_stage_table': TYPED_STAGE_PATH, 'typed_stage_rows': len(typed),
            'lua_sha256': sha256(SCRIPT.read_bytes()).hexdigest(),
            'baked_body_sha256': BAKED, 'ability_roots_sha256': roots,
            'localized_tables': list(TEXTS), 'models': MODELS}


def verify_apk(path, donor):
    from donor import DonorDecoder, resources

    required = {LUA_PATH, TYPED_STAGE_PATH, *BAKED, 'data/_exceloutput/monsterconfigdata',
                *('data/_exceloutput/' + leaf for leaf in STAGE_CATALOGS),
                *('_exceloutputasset/textmap_' + language for language in TEXTS)}
    records = [r for r in resources.resource_map(path) if r['path'] in required]
    index = {r['path']: r for r in records}
    if len(index) != len(records) or index.keys() != required:
        raise ValueError('missing or duplicate practice resource mapping')
    with ZipFile(path) as archive, ZipFile(donor) as reference:
        return verify_catalog(archive, index, DonorDecoder(reference), patched=True)


def stage_capabilities(stage):
    path = stage / 'docs/battle-lab24.json'
    payload = (json.dumps({'stage_id': STAGE_ID, 'capabilities': CAPABILITIES}, indent=2) + '\n').encode()
    with path.open('xb') as target:
        target.write(payload)
    manifest = stage / 'manifest.json'
    value = json.loads(manifest.read_text(encoding='utf-8'))
    value['files'].append({'path': 'docs/battle-lab24.json', 'sha256': sha256(payload).hexdigest(),
                           'bytes': len(payload)})
    manifest.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
