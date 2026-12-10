"""Typed equipment metadata from the 2.4 donor used by the client build."""
from modules24.presets_gm import read_native_catalog, _available


def verify_stage_signature(body, sign, sign_key):
    """SEA ARM RequestLevelEndReq: SHA256(body + UTF-8 key + XOR salt)."""
    import hashlib
    import hmac
    if not isinstance(body, bytes) or not isinstance(sign, bytes) or not isinstance(sign_key, str):
        raise TypeError('invalid stage signature inputs')
    expected = hashlib.sha256(body + sign_key.encode('utf-8') + b'A0SL8WDU2DS').hexdigest().encode('ascii')
    return hmac.compare_digest(sign, expected)


def stage_sync(state):
    """Encode current account snapshots after a successful settlement."""
    from types import SimpleNamespace
    import server24
    from proto24 import encode
    account = SimpleNamespace(data=state)
    from modules24.avatar_equip import equipment_snapshot
    messages = (('GetMainData', 11), ('GetAvatarData', 25))
    packets = [(cmd, encode(name + 'Rsp', server24.response(name, {}, account)))
               for name, cmd in messages]
    return packets + equipment_snapshot(state, b'', {}) + [
        (42, encode('GetStageDataRsp', server24.response('GetStageData', {}, account)))]

TABLES = {
    'avatardata': ('avatarID', ('weaponBaseTypeList',), ()),
    'avatarleveldata': ('level', (), ('cost',)),
    'weapondata': ('ID', (), ('baseType', 'cost', 'maxLv')),
    'stigmatadata': ('ID', (), ('baseType', 'cost', 'maxLv')),
    'dressdata': ('dressID', ('avatarIDList',), ('dressType',)),
}

def load(apk_path):
    import hashlib
    from pathlib import Path
    with Path(apk_path).open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != '41b0dfa3ed7ffb07cee808acab3691c7ada5f28361023b0c88f3b2aa2a2af042':
            raise ValueError('unexpected 2.4 donor APK')
    raw = read_native_catalog(apk_path, (*TABLES, 'stagedata_main', 'materialdata', 'playerleveldata', 'rewarddata'))
    tables = {}
    for name, (key, lists, integers) in TABLES.items():
        rows = {}
        for source in raw[name]:
            if not _available(source):
                continue
            identity = int(source[key])
            if identity in rows:
                raise ValueError(f'duplicate {name} id {identity}')
            row = {field: [int(x) for x in source[field].split(',') if x] for field in lists}
            row.update({field: int(source[field]) for field in integers})
            rows[identity] = row
        if not rows:
            raise ValueError(f'empty {name}')
        tables[name] = rows
    def lookup(table, identity):
        return tables[table].get(identity)
    stages = {}
    scalar_fields = ('unlockPlayerLevel', 'maxProgress', 'staminaCost', 'enterTimes',
                     'maxAvatarExpReward', 'maxScoinReward')
    for row in raw['stagedata_main']:
        if not _available(row):
            continue
        identity = int(row['levelId'])
        if identity in stages:
            raise ValueError(f'duplicate stage id {identity}')
        config = {field: int(row[field]) for field in scalar_fields}
        config['levelId'] = identity
        config['unlockStarNum'] = int(row['unlockStarNum'])
        config['restrictList'] = [int(x) for x in row['restrictList'].split(',') if x]
        config['type'] = int(row['type'])
        for field in ('playerExpReward', 'avatarExpReward', 'scoinReward'):
            config[field] = int(row[field])
        config['challengeRewards'] = [int(part.split(':')[1]) for part in row['challengeList'].split(',') if part and part != '0']
        config['firstDisplayDropList'] = [tuple(int(x) for x in part.split(':'))
                                          for part in row['firstDisplayDropList'].split(',') if part]
        config['preLevelID'] = [int(x) for x in row['preLevelID'].split(',') if x]
        config['challengeCount'] = len([x for x in row['challengeList'].split(',') if x and x != '0'])
        stages[identity] = config
    if not stages:
        raise ValueError('empty stage catalog')
    materials = {int(row['ID']): row for row in raw['materialdata'] if _available(row)}
    weapons = {int(row['ID']): row for row in raw['weapondata'] if _available(row)}
    player_levels = {int(row['level']): row for row in raw['playerleveldata'] if _available(row)}
    avatar_levels = {int(row['level']): row for row in raw['avatarleveldata'] if _available(row)}
    rewards = {int(row['RewardID']): row for row in raw['rewarddata'] if _available(row)}

    def stage_available(state, config):
        if config['levelId'] != 10101 or config['type'] != 1 or config['unlockStarNum'] != 0 or any(config['restrictList']):
            raise ValueError('OPEN stage availability outside audited 1-1')
        return True

    def stage_plan(state, config, stage):
        """1.9 first-display compatibility policy, not historical drop RNG."""
        if config['levelId'] != 10101 or stage.get('progress', 0) != 0 or stage.get('is_done', False):
            raise ValueError('OPEN stage drop policy outside first clear 1-1')
        level = state['main']['level']
        if level not in player_levels or level >= max(player_levels):
            raise ValueError('OPEN captain capped EXP conversion; cannot safely start')
        plan = []
        for item_id, level, count in config['firstDisplayDropList']:
            if item_id in materials and item_id not in weapons:
                row = materials[item_id]
            elif item_id in weapons and item_id not in materials:
                row = weapons[item_id]
                level = level or 1
            else:
                raise ValueError('OPEN ambiguous first-clear item metadata')
            if count <= 0:
                raise ValueError('invalid first-clear display quantity')
            plan.append({'item_id': item_id, 'level': level, 'num': count,
                         'rarity': int(row['rarity']), 'is_equip_drop': False})
        return plan
    def stage_settle(state, config, active, drops, challenges):
        from proto24 import varint
        if config['levelId'] != 10101 or not active['first_clear']:
            raise ValueError('OPEN stage settlement outside first clear 1-1')
        stage = next(row for row in state['stage_list'] if row['id'] == 10101)
        main = state['main']
        old_challenges = set(stage.get('challenge_index_list', []))
        messages = []
        for index in challenges:
            if index in old_challenges:
                continue
            reward = rewards[config['challengeRewards'][index]]
            fields = ('RewardExp', 'RewardSCoin', 'RewardStamina', 'RewardSkillPoint', 'RewardFriendPoint', 'RewardDutyPoint')
            if any(int(reward[k]) for k in fields) or any(int(reward[f'RewardItem{i}ID']) for i in range(1, 6)):
                raise ValueError('OPEN unsupported challenge reward')
            amount = int(reward['RewardHCoin'])
            main['hcoin'] = main.get('hcoin', 0) + amount
            main['free_hcoin'] = main.get('free_hcoin', 0) + amount
            reward_wire = b'\x18' + varint(amount)
            messages.append(b'\x08' + varint(index) + b'\x12' + varint(len(reward_wire)) + reward_wire)
        def add_exp(target, amount, rows, limit, captain=False):
            level, exp = target['level'], target.get('exp', 0) + amount
            if level not in rows or level > limit:
                raise ValueError('invalid stored level')
            while level < limit and exp >= int(rows[level]['exp']):
                needed = int(rows[level]['exp'])
                if needed <= 0 or level + 1 not in rows:
                    raise ValueError('invalid level table')
                exp -= needed
                level += 1
                if captain:
                    main['scoin'] += int(rows[level]['scBonus'])
                    main['stamina'] += int(rows[level]['staminaBonus'])
            if level == limit and exp:
                if captain:
                    raise ValueError('OPEN captain capped EXP conversion')
                exp = min(exp, int(rows[level]['exp']))
            target.update(level=level, exp=exp)
        main['scoin'] += config['scoinReward']
        add_exp(main, config['playerExpReward'], player_levels, max(player_levels), True)
        avatar_limit = int(player_levels[main['level']]['avatarLevelLimit'])
        for avatar in state['avatar_list']:
            if avatar['avatar_id'] in active['avatar_id_list']:
                add_exp(avatar, config['avatarExpReward'], avatar_levels, avatar_limit)
        for item in drops:
            identity, count, level = item['item_id'], item['num'], item['level']
            if identity in materials and identity not in weapons:
                matches = [x for x in state['material_list'] if x['id'] == identity]
                if len(matches) > 1:
                    raise ValueError('duplicate material')
                row = matches[0] if matches else {'id': identity, 'num': 0}
                row['num'] += count
                if row['num'] > int(materials[identity]['quantityLimit']):
                    raise ValueError('material limit exceeded')
                if not matches:
                    state['material_list'].append(row)
            elif identity in weapons and identity not in materials:
                if level < 1 or level > int(weapons[identity]['maxLv']):
                    raise ValueError('invalid weapon level')
                used = {x['unique_id'] for key in ('weapon_list', 'stigmata_list') for x in state[key]}
                uid = max(used, default=0) + 1
                for _ in range(count):
                    if uid >= 2**32:
                        raise ValueError('equipment uid exhausted')
                    state['weapon_list'].append({'unique_id': uid, 'id': identity, 'level': level, 'exp': 0})
                    uid += 1
            else:
                raise ValueError('OPEN unsupported drop type')
        return {'player_exp_reward': config['playerExpReward'], 'avatar_exp_reward': config['avatarExpReward'],
                'scoin_reward': config['scoinReward'], 'challenge_list': messages}
    def stage_preflight(state, config, stage, plan, avatars):
        """Check the maximum first-clear award on a disposable account copy."""
        if not any(row['id'] == config['levelId'] for row in state['stage_list']):
            state['stage_list'].append(stage)
        stage_settle(state, config, {'first_clear': True, 'avatar_id_list': avatars},
                     plan, list(range(config['challengeCount'])))
        from server24 import AccountState
        AccountState._validate(state)
    return lookup, stages.get, stage_available, stage_plan, stage_settle, stage_preflight
