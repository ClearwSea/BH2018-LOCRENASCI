"""One-shot private mailbox navigation on the SEA 2.4 Unity menu thread."""
import hashlib
import json
from pathlib import Path

BASE_UPDATE = 0x1C55390
MAIN_UPDATE = 0x22D4E40
TAIL = 0x22D4EFC
FRAME_COUNT = 0x3441F04
NAVIGATE = 0x2238D74
CAVE = 0x41F0800
PATH = b'/data/data/com.miHoYo.bh3oversea/files/gm-mailbox/battle-open\0'
EXPECT = {
    BASE_UPDATE: 'f0482de910b08de20040a0e118019fe5',
    MAIN_UPDATE: '704c2de910b08de20040a0e1b8009fe5',
    TAIL: '2301e6ea',
    FRAME_COUNT: '30482de908b08de268009fe568409fe5',
    NAVIGATE: '704c2de910b08de274019fe50140a0e1',
}


def assemble():
    rules = json.loads((Path(__file__).resolve().parents[1] / 'rules/native-patches.json').read_text(encoding='utf-8'))
    entry = rules['battle_lab_native']
    payload = bytes.fromhex(entry['payload_hex'])
    tail = bytes.fromhex(entry['tail_hex'])
    if hashlib.sha256(payload).hexdigest() != entry['payload_sha256']:
        raise ValueError('battle_lab_native payload checksum mismatch')
    return payload, tail


def patch(raw):
    from metadata import Elf

    elf = Elf(raw)
    for va, before in EXPECT.items():
        value = bytes.fromhex(before)
        offset = elf.offset(va, len(value), executable=True)
        if raw[offset:offset + len(value)] != value:
            raise ValueError(f'SEA training entry preimage mismatch at {va:#x}')
    payload, tail = assemble()
    if CAVE + len(payload) > 0x41F1000 or elf.offset(CAVE, len(payload), executable=True) != CAVE:
        raise ValueError('SEA training executable padding layout changed')
    if any(raw[CAVE:CAVE + len(payload)]):
        raise ValueError('SEA training executable padding is already in use')
    image = bytearray(raw)
    offset = elf.offset(TAIL, 4, executable=True)
    image[offset:offset + 4] = tail
    image[CAVE:CAVE + len(payload)] = payload
    return bytes(image)
