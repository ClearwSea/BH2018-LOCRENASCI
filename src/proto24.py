"""SEA 2.4 protobuf payloads and native serializer provenance.

Nested message fields accept encoded submessage bytes. Unknown field values can
be inspected with iter_fields. This module does not implement game framing.
"""
from dataclasses import dataclass


# Each value contains the Write overload's VA and its field-header call sites.
# All offsets were measured against this SEA 2.4 ARMv7 libil2cpp.so.
SOURCE_SHA256 = "d1640ccb856bc0b3a021c72c80a8b528bff0bbc8ac4700aa2a7ae0f1398bb6a5"
COMMANDS = {
    "GetDispatch": (133, 134),
    "GetPlayerToken": (4, 5),
    "PlayerLogin": (6, 7),
    "GetMainData": (10, 11),
}
WRITERS = {
    "GetDispatchReq": (0x6901b0, (
    )),
    "GetDispatchRsp": (0x690794, (
    )),
    "GetMainDataReq": (0x6d3358, (
        ("type_list", 1, 0, "enum*", 0x6d35b0),
    )),
    "GetMainDataRsp": (0x6d523c, (
        ("retcode", 1, 0, "enum", 0x6d5404),
        ("nickname", 2, 2, "string", 0x6d55a4),
        ("level", 3, 0, "uint32", 0x6d5624),
        ("exp", 4, 0, "uint32", 0x6d56a4),
        ("hcoin", 5, 0, "uint32", 0x6d5724),
        ("scoin", 6, 0, "uint32", 0x6d57a4),
        ("stamina", 7, 0, "uint32", 0x6d5824),
        ("stamina_recover_left_time", 8, 0, "uint32", 0x6d58a4),
        ("stamina_recover_config_time", 9, 0, "uint32", 0x6d5924),
        ("skill_point", 10, 0, "uint32", 0x6d59a4),
        ("skill_point_recover_left_time", 11, 0, "uint32", 0x6d5a24),
        ("skill_point_recover_config_time", 12, 0, "uint32", 0x6d5aa4),
        ("skill_point_limit", 13, 0, "uint32", 0x6d5b24),
        ("equipment_size_limit", 14, 0, "uint32", 0x6d5ba4),
        ("friends_point", 15, 0, "uint32", 0x6d5c24),
        ("self_desc", 16, 2, "string", 0x6d5cac),
        ("pay_hcoin", 17, 0, "uint32", 0x6d5d2c),
        ("free_hcoin", 18, 0, "uint32", 0x6d5dac),
        ("assistant_avatar_id", 19, 0, "uint32", 0x6d5e2c),
        ("is_allow_cost_senior_equip_on_cur_device", 20, 0, "bool", 0x6d5eac),
        ("birthday", 21, 0, "uint32", 0x6d5f2c),
        ("month_recharge_price", 22, 0, "uint32", 0x6d5fac),
        ("wait_del_hcoin", 23, 0, "uint32", 0x6d602c),
        ("on_medal_id", 24, 0, "uint32", 0x6d60ac),
        ("anti_addict", 25, 2, "message", 0x6d6120),
        ("today_recharge_price", 26, 0, "uint32", 0x6d61f4),
        ("use_frame_id", 27, 0, "uint32", 0x6d6274),
        ("is_all", 28, 0, "bool", 0x6d62f4),
        ("mcoin", 29, 0, "uint32", 0x6d6374),
        ("open_panel_activity_list", 30, 0, "enum*", 0x6d64b4),
        ("video_popup_list", 31, 2, "message*", 0x6d6730),
    )),
    "GetPlayerTokenReq": (0x6eaedc, (
        ("account_type", 1, 0, "uint32", 0x6eb090),
        ("account_uid", 2, 2, "string", 0x6eb118),
        ("account_token", 3, 2, "string", 0x6eb1a0),
        ("account_ext", 4, 2, "string", 0x6eb228),
        ("token", 5, 2, "string", 0x6eb2b0),
        ("version", 6, 2, "string", 0x6eb338),
        ("device", 7, 2, "string", 0x6eb3c0),
        ("tag", 8, 0, "int32", 0x6eb440),
        ("uid", 9, 0, "uint32", 0x6eb4c0),
        ("system_info", 10, 2, "string", 0x6eb548),
        ("ipv4_str", 11, 2, "string", 0x6eb5d0),
        ("ipv6_str", 12, 2, "string", 0x6eb658),
        ("cps", 13, 2, "string", 0x6eb6e0),
        ("device_uuid", 14, 2, "string", 0x6eb768),
        ("transfer_code", 15, 2, "string", 0x6eb7f0),
        ("transfer_pwd", 16, 2, "string", 0x6eb878),
        ("ip_info_str", 17, 2, "string", 0x6eb900),
        ("risk_raw_data", 18, 2, "string", 0x6eb988),
        ("risk_sign", 19, 2, "string", 0x6eba10),
    )),
    "GetPlayerTokenRsp": (0x6ecd80, (
        ("retcode", 1, 0, "enum", 0x6ecf34),
        ("uid", 2, 0, "uint32", 0x6ed278),
        ("token", 3, 2, "string", 0x6ed300),
        ("account_type", 4, 0, "uint32", 0x6ed380),
        ("account_uid", 5, 2, "string", 0x6ed408),
        ("tag", 6, 0, "int32", 0x6ed488),
        ("transfer_code", 15, 2, "string", 0x6ed510),
        ("transfer_pwd_expire_time", 16, 0, "uint32", 0x6ed590),
        ("is_bind_access", 17, 0, "bool", 0x6ed610),
        ("fightserver_ip", 18, 0, "uint32", 0x6ed690),
        ("fightserver_port", 19, 0, "uint32", 0x6ed710),
        ("msg", 20, 2, "string", 0x6ed798),
        ("black_list_end_time", 21, 0, "uint32", 0x6ed818),
    )),
    "PlayerLoginReq": (0x756940, (
        ("login_random_num", 1, 0, "uint32", 0x756b08),
        ("last_server_packet_id", 2, 0, "uint32", 0x756b8c),
        ("cps", 3, 2, "string", 0x756c18),
        ("check_sum", 4, 2, "string", 0x756ca4),
        ("device_uuid", 5, 2, "string", 0x756d30),
        ("android_signatures", 6, 2, "string", 0x756dbc),
        ("language", 7, 2, "string", 0x756e48),
        ("advertiser_id", 8, 2, "string", 0x756ed4),
    )),
    "PlayerLoginRsp": (0x7579ac, (
        ("retcode", 1, 0, "enum", 0x757b60),
        ("msg", 2, 2, "string", 0x757dbc),
        ("is_first_login", 4, 0, "bool", 0x757e3c),
        ("last_client_packet_id", 5, 0, "uint32", 0x757ebc),
        ("region_name", 6, 2, "string", 0x757f44),
        ("cg_type", 9, 0, "enum", 0x757fc4),
    )),
}


@dataclass(frozen=True)
class Field:
    name: str
    number: int
    wire: int
    kind: str
    header_offset: int

    @property
    def repeated(self):
        return self.kind.endswith("*")


from bridge_schema24 import BRIDGE_WRITERS

WRITERS.update(BRIDGE_WRITERS)

SCHEMAS = {
    message: {name: Field(name, number, wire, kind, offset)
              for name, number, wire, kind, offset in rows}
    for message, (_, rows) in WRITERS.items()
}


def varint(value):
    if type(value) is not int or not 0 <= value < 1 << 64:
        raise ValueError("expected unsigned 64-bit integer")
    payload = bytearray()
    while value >= 128:
        payload.append((value & 127) | 128)
        value >>= 7
    payload.append(value)
    return bytes(payload)


def read_varint(data, offset):
    value = 0
    for index in range(10):
        if offset == len(data):
            raise ValueError("truncated varint")
        byte = data[offset]
        offset += 1
        if index == 9 and byte > 1:
            raise ValueError("varint overflow")
        value |= (byte & 127) << (index * 7)
        if byte < 128:
            return value, offset
    raise ValueError("varint overflow")


def iter_fields(data):
    offset = 0
    while offset < len(data):
        key, offset = read_varint(data, offset)
        number, wire = key >> 3, key & 7
        if not 0 < number < 1 << 29:
            raise ValueError("invalid field number")
        if wire == 0:
            value, offset = read_varint(data, offset)
        else:
            if wire == 2:
                size, offset = read_varint(data, offset)
            elif wire in (1, 5):
                size = {1: 8, 5: 4}[wire]
            else:
                raise ValueError(f"unsupported wire type {wire}")
            if size > len(data) - offset:
                raise ValueError("truncated field")
            value = data[offset:offset + size]
            offset += size
        yield number, wire, value


def _encode_value(kind, value):
    if kind == "string":
        if not isinstance(value, str):
            raise ValueError("expected string")
        value = value.encode("utf-8")
    if kind in ("string", "message"):
        if not isinstance(value, bytes):
            raise ValueError("expected encoded submessage bytes")
        return varint(len(value)) + value
    if kind == "bool":
        if type(value) is not bool:
            raise ValueError("expected boolean")
        return varint(int(value))
    lower, upper = (0, 1 << 32) if kind == "uint32" else (-(1 << 31), 1 << 31)
    if type(value) is not int or not lower <= value < upper:
        raise ValueError(f"invalid {kind} value")
    return varint(value & ((1 << 64) - 1))


def encode(message, values):
    schema = SCHEMAS[message]
    if unknown := values.keys() - schema.keys():
        raise ValueError(f"unknown fields for {message}: {sorted(unknown)}")
    result = bytearray()
    for field in schema.values():
        if field.name not in values:
            continue
        value = values[field.name]
        if field.repeated and not isinstance(value, (list, tuple)):
            raise ValueError(f"expected a sequence for {field.name}")
        key = varint((field.number << 3) | field.wire)
        for item in value if field.repeated else (value,):
            result += key + _encode_value(field.kind.rstrip("*"), item)
    return bytes(result)


def _decode_value(kind, value):
    if kind == "string":
        return value.decode("utf-8")
    if kind == "bool":
        return bool(value)
    if kind in ("int32", "enum"):
        value &= 0xffffffff
        return value - (1 << 32) if value & (1 << 31) else value
    if kind == "uint32" and value >= 1 << 32:
        raise ValueError("uint32 overflow")
    return value


def decode(message, payload):
    schema = {field.number: field for field in SCHEMAS[message].values()}
    result = {}
    for number, wire, value in iter_fields(payload):
        field = schema.get(number)
        if field is None:
            continue
        kind = field.kind.rstrip("*")
        if field.repeated and field.wire == 0 and wire == 2:
            offset = 0
            items = result.setdefault(field.name, [])
            while offset < len(value):
                item, offset = read_varint(value, offset)
                items.append(_decode_value(kind, item))
            continue
        if wire != field.wire:
            raise ValueError(f"wrong wire type for {field.name}")
        item = _decode_value(kind, value)
        if field.repeated:
            result.setdefault(field.name, []).append(item)
        else:
            result[field.name] = item
    return result
