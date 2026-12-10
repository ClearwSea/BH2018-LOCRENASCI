"""Bind a bounded SEA ARM image resolver to the exact staged runtime ZIP."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib
from io import BytesIO
from zipfile import ZipFile

from .peripheral import THEMES

HERE = Path(__file__).resolve().parent
CAVE = 0x41f1000
ENTRY = 0x1a04144
KEYS = (
    'peripheral-images/announcement.png',
    'peripheral-images/update.png',
    'peripheral-images/bridge1.png',
    'peripheral-images/bridge2.png',
    'event/Immediately/PicExtraStory9',
    *('peripheral-images/supply/' + k + '.png' for k in THEMES),
)


def image_header(runtime):
    from PIL import Image
    root = '/data/data/com.miHoYo.bh3oversea/files/runtime-verified-' + hashlib.sha256(runtime).hexdigest() + '/'
    rows = []
    with ZipFile(BytesIO(runtime)) as archive:
        manifest = json.loads(archive.read('manifest.json'))['files']
        for key in KEYS:
            if archive.namelist().count(key) != 1:
                raise ValueError('missing or duplicate ' + key)
            record, = [r for r in manifest if r['path'] == key]
            data = archive.read(key)
            if not 0 < len(data) <= 8*1024*1024 or len(data) != record['bytes'] or hashlib.sha256(data).hexdigest() != record['sha256']:
                raise ValueError('invalid runtime image ' + key)
            with Image.open(BytesIO(data)) as image:
                if image.format != 'PNG' or max(image.size) > 4096:
                    raise ValueError('invalid PNG ' + key)
                w,h = image.size
                image.verify()
            rows.append(f'    {{"{key}",{len(data)},{zlib.crc32(data)}u,{w},{h}}}')
    return '#define PRIVATE_ROOT "' + root + '"\nstatic const struct Asset assets[] = {\n' + ',\n'.join(rows) + '\n};\n'


def compile_payload(runtime):
    fallback = Path(os.environ.get('BH2018_ZIG_EXE', ''))
    zig = os.environ.get('ZIG') or shutil.which('zig') or str(fallback)
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        (dest / 'images.inc').write_text(image_header(runtime), encoding='ascii')
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=str(dest/'cache'))
        for source in ('private_png.S','private_png.c'):
            subprocess.run([zig,'cc','-target','arm-linux-musleabi','-mcpu=cortex_a9','-marm','-mfloat-abi=softfp',
                            '-mfpu=vfpv3-d16','-Os','-ffreestanding','-fPIC','-fvisibility=hidden','-fomit-frame-pointer',
                            '-fno-builtin','-fno-stack-protector','-I',tmp,'-c',str(HERE/source),'-o',source+'.o'],
                           check=True,cwd=tmp,env=env)
        (dest/'link.ld').write_text('SECTIONS { . = 0x41f1000; .text : { *(.text.entry) *(.text*) *(.rodata*) } /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) } }',encoding='ascii')
        subprocess.run([zig,'ld.lld','-T','link.ld','--oformat=binary','--no-undefined','-o','payload',
                        'private_png.S.o','private_png.c.o'],cwd=tmp,env=env,check=True)
        return (dest/'payload').read_bytes()


def guard_endless_timer(image, code_end):
    """Hide the activity countdown until its native response exists."""
    site, resume, no_timer = 0x20d5e3c, 0x20d5e48, 0x20d5efc
    if image[site:site+16].hex() != '000051e33000000a20004be23f0000eb' or image[no_timer:no_timer+12].hex() != '0400a0e110d04be2708cbde8':
        raise ValueError('endless activity timer preimage mismatch')
    cave = (code_end + 3) & ~3
    code = bytes.fromhex('000051e328c0911500005c130200000a20004be208c09fe50cf08fe004c09fe50cf08fe0')
    code += struct.pack('<ii', resume-(cave+0x20), no_timer-(cave+0x28))
    if cave < code_end or cave+len(code) > 0x4200000 or any(image[code_end:cave+len(code)]):
        raise ValueError('endless activity timer padding unavailable')
    image[site:site+12] = bytes.fromhex('00c09fe50cf08fe0') + struct.pack('<i',cave-(site+12))
    image[cave:cave+len(code)] = code
    return cave+len(code)


def open_world_map_from_remembered_legacy_chapter(image):
    """Return to the classic 2.4 Attack card carousel instead of opening a stale legacy chapter or unfinished 2.5 star-map."""
    # OnMapBtnClick's old-map switch reaches this block only for level type 7
    # after reading ESLastChapterID. The classic 2.4 card carousel path
    # (OnMapBtnClick default old-map branch) begins at 0x1cdad7c in the same stack frame.
    site, classic_map = 0x1cdb254, 0x1cdad7c
    source = bytes.fromhex('0410a0e10020a0e318d04be2f04bbde8b58e15ea')
    destination = bytes.fromhex('000f9fe5bc1d9fe500008fe0000091e7000090e5')
    if (image[site:site+len(source)] != source or
            image[classic_map:classic_map+len(destination)] != destination):
        raise ValueError('unexpected SEA legacy world map branch')
    distance = (classic_map - site - 8) // 4
    struct.pack_into('<I', image, site, 0xea000000 | (distance & 0xffffff))


def disable_galtouch_hexie(image):
    """Route classic avatars to GalTouch, newer avatars to GalInteract bubble, and prevent offline GalAsb download lockup."""
    # get_GalTouchHeXie (0x2616470) and get_GalTouchChangeChestAndPrivateToNormal (0x26165e0) -> 0
    preimage = bytes.fromhex('30482de908b08de2')
    for site in (0x2616470, 0x26165e0):
        if image[site:site+len(preimage)] != preimage:
            raise ValueError(f'unexpected GalTouch flag prologue at {site:#x}')
        # mov r0, #0; bx lr
        struct.pack_into('<II', image, site, 0xe3a00000, 0xe12fff1e)
    # get_GalInteractEnable (0x2616528): return 1 for generic bridge UI check (r0 == 0 at 0x25ca660)
    # and newer bubble-interact avatars (Kallen 111/112, Theresa 511, Fu Hua >= 600),
    # and 0 for classic GalTouch avatars (101..104, 201..204, 211..213, 301..312, 401..404, 501..504).
    enable_site = 0x2616528
    if image[enable_site:enable_site+len(preimage)] != preimage:
        raise ValueError(f'unexpected get_GalInteractEnable prologue at {enable_site:#x}')
    split_code = (
        0xe3500000,  # cmp r0, #0        (generic bridge bubble UI check at 0x25ca660)
        0x1350006f,  # cmpne r0, #111    (Kallen 第六夜想曲)
        0x13500070,  # cmpne r0, #112    (Kallen 圣仪装·今样)
        0x03a00001,  # moveq r0, #1
        0x012fff1e,  # bxeq lr
        0xe300c1ff,  # movw ip, #511     (Theresa 月下初拥)
        0xe150000c,  # cmp r0, ip
        0x03a00001,  # moveq r0, #1
        0x012fff1e,  # bxeq lr
        0xe3500f96,  # cmp r0, #600      (Fu Hua 601..604)
        0xa3a00001,  # movge r0, #1
        0xb3a00000,  # movlt r0, #0
        0xe12fff1e,  # bx lr
    )
    struct.pack_into(f'<{len(split_code)}I', image, enable_site, *split_code)
    # GalInteractManager.InteractBegin (0x1c80d70): pass avatarID (r6) in r0 to get_GalInteractEnable
    interact_site = 0x1c80d70
    if image[interact_site:interact_site+12] != bytes.fromhex('0000a0e30010a0e3ea5526eb'):
        raise ValueError(f'unexpected InteractBegin get_GalInteractEnable call at {interact_site:#x}')
    struct.pack_into('<I', image, interact_site, 0xe1a00006)  # mov r0, r6
    # GalInteractModule.DownloadGalAsb (0x1c830ac): always take the clean empty-list early return
    # so switching to Kallen or other avatars without GalAsb never pops a broken download or locks up bridge switching.
    dl_site = 0x1c830ac
    if image[dl_site:dl_site+4] != bytes.fromhex('5e0000ba'):
        raise ValueError(f'unexpected DownloadGalAsb branch at {dl_site:#x}')
    struct.pack_into('<I', image, dl_site, 0xea00005e)  # b #0x1c8322c
    # BaseGalTouchSystem::GetReaction (0x1c24f1c..0x1c24f24) rejects all body
    # parts when MiscData.AvatarGalTouchSwitch.BodyPartSwitches sets them false.
    switch_site = 0x1c24f1c
    if image[switch_site:switch_site+8] != bytes.fromhex('010050e3b900001a'):
        raise ValueError(f'unexpected GalTouch BodyPartSwitches check at {switch_site:#x}')
    # nop out bne #0x1c2520c at 0x1c24f20
    struct.pack_into('<I', image, switch_site + 4, 0xe320f000)


    # ConstValueDataReaderExtend.get_UseOldWorldMapLogic (0x261f9b4) -> return 1
    # Restore SEA 2.4 classic Attack card carousel instead of unfinished internal v2.5 star-map preview.
    old_map_site = 0x261f9b4
    if image[old_map_site:old_map_site+8] != bytes.fromhex('30482de908b08de2'):
        raise ValueError(f'unexpected get_UseOldWorldMapLogic prologue at {old_map_site:#x}')
    struct.pack_into('<II', image, old_map_site, 0xe3a00001, 0xe12fff1e)


def patch_local_recharge(image):
    """Port 1.9 local recharge client hooks: server-only product list, tier icons, and local click -> Cmd 761."""
    # 1. ChannelPayModule.CheckNeedGetProductListFromMarket (0x1703d00) -> return false
    market_site = 0x1703d00
    if image[market_site:market_site+8] != bytes.fromhex('f04f2de91cb08de2'):
        raise ValueError('unexpected CheckNeedGetProductListFromMarket prologue')
    struct.pack_into('<II', image, market_site, 0xe3a00000, 0xe12fff1e)
    # 2. MonoRechargeItem.GetPriceTierPicPath (0x1d67490) -> entry_recharge_icon (CAVE + 0x80)
    icon_site = 0x1d67490
    if image[icon_site:icon_site+12] != bytes.fromhex('f0482de910b08de2d4029fe5'):
        raise ValueError('unexpected GetPriceTierPicPath prologue')
    struct.pack_into('<III', image, icon_site, 0xe59fc000, 0xe08ff00c, (CAVE + 0x80) - (icon_site + 12))
    # 3. MonoShopRechargeTab.OnPucharseProduct (0x2c42ce0): call entry_recharge_click (CAVE + 0x100)
    #    then branch cleanly to epilogue (0x2c42d68), bypassing Overseas SDK Pay.
    click_site = 0x2c42ce0
    if image[click_site:click_site+8] != bytes.fromhex('20919cebb8039fe5'):
        raise ValueError('unexpected OnPucharseProduct SendClickRechargeButtonNotify site')
    bl_delta = ((CAVE + 0x100) - click_site - 8) // 4
    if not (-0x800000 <= bl_delta <= 0x7fffff):
        raise ValueError('entry_recharge_click out of BL range')
    struct.pack_into('<II', image, click_site, 0xeb000000 | (bl_delta & 0xffffff), 0xea00001f)


def patch_images(raw, runtime):
    from client_patches24 import DAMAGE_OUTPUT
    if hashlib.sha256(raw).hexdigest() != DAMAGE_OUTPUT:
        raise ValueError('unexpected pre-image-resolver ELF')
    payload = compile_payload(runtime)
    if not 64 < len(payload) < 0x4200000-CAVE or any(raw[CAVE:CAVE+len(payload)]):
        raise ValueError('unexpected payload size or occupied ELF padding')
    image = bytearray(raw)
    ph, = struct.unpack_from('<I',raw,28)
    rx, rw = ph+32, ph+64
    rx_end,mem_end = struct.unpack_from('<II',raw,rx+16)
    bss_end, = struct.unpack_from('<I',raw,rw+20)
    if rx_end != mem_end or rx_end > CAVE or bss_end != 0x43466c:
        raise ValueError('unexpected image resolver segment layout')
    if raw[ENTRY:ENTRY+12].hex() != 'f04f2de91cb08de20cd04de2':
        raise ValueError('unexpected TrySetupEventSprite prologue')
    struct.pack_into('<III',image,ENTRY,0xe59fc000,0xe08ff00c,CAVE-(ENTRY+12))
    image[CAVE:CAVE+len(payload)] = payload
    code_end = guard_endless_timer(image, CAVE+len(payload))
    open_world_map_from_remembered_legacy_chapter(image)
    disable_galtouch_hexie(image)
    patch_local_recharge(image)
    struct.pack_into('<II',image,rx+16,code_end,code_end)
    struct.pack_into('<I',image,rw+20,bss_end+4*len(KEYS))
    return bytes(image)
