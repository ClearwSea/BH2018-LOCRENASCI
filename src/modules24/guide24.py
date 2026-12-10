"""Native guide reward claims, committed by AccountState.dispatch_module."""
from proto24 import decode, encode

MODULE_NAME = 'guide24'
HANDLED_CMDS = (185,)


def claim(state, payload, ctx):
    identity = decode('GetGuideRewardReq', payload).get('guide_id', 0)
    config = ctx.get('native_guides', {}).get(identity)
    claimed = state.get('guide_reward_claimed', [])
    if not config or not config[0] or identity in claimed:
        return [(186, encode('GetGuideRewardRsp', {'retcode':1}))]
    reward, sync = ctx['grant_reward'](state, ctx['resolve_reward'](config[0]))
    state.setdefault('guide_reward_claimed', []).append(identity)
    return [(186, encode('GetGuideRewardRsp', {'retcode':0, 'reward_list':[reward]}))] + sync


def register(registry, helpers):
    registry[185] = claim
