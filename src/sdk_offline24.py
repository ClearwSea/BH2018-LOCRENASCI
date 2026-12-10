import hashlib, struct, zlib

EXPECTED = '259c5ab32f17cf95598bca1f82250a9f3f585f73ae8c704383030e677b5ffb02'
TARGETS = {
    ('Lcom/ljoy/chatbot/core/sfsapi/SendRequestTask;', 'run', 'V'),
    ('Lcom/ljoy/chatbot/bot/SendSwitchLanRequestTask;', 'run', 'V'),
    ('Lcom/bluepay/pay/Client$1;', 'run', 'V'),
    ('Lcom/appsflyer/AppsFlyerLib;', 'sendTrackingWithEvent', 'VLLLLLZ'),
    ('Lcom/facebook/unity/FB;', 'Init', 'VL'),
    ('Lcom/facebook/unity/FB;', 'ActivateApp', 'VL'),
    ('Lcom/facebook/unity/FB;', 'LogAppEvent', 'VL'),
    ('Lcom/facebook/unity/FB;', 'Logout', 'VL'),
}

def patch(raw):
    if hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError('unexpected original dex')
    d = bytearray(raw)
    ss, so, ts, to, ps, po, fs, fo, ms, mo, cs, co = struct.unpack_from('<12I', d, 0x38)
    def uleb(o):
        n=0; shift=0
        while True:
            x=d[o]; o+=1; n |= (x & 127) << shift
            if not x & 128: return n,o
            shift += 7
            if shift > 35: raise ValueError('bad uleb')
    def s(i):
        o=struct.unpack_from('<I',d,so+4*i)[0]; _,o=uleb(o)
        return bytes(d[o:d.index(0,o)]).decode('utf-8',errors='replace')
    def t(i): return s(struct.unpack_from('<I',d,to+4*i)[0])
    found={}
    for i in range(cs):
        cl,=struct.unpack_from('<I',d,co+32*i)
        name=t(cl)
        if name not in {target[0] for target in TARGETS}: continue
        o=struct.unpack_from('<I',d,co+32*i+24)[0]
        sf,o=uleb(o); ins,o=uleb(o); direct,o=uleb(o); virtual,o=uleb(o)
        for _ in range(sf+ins): _,o=uleb(o); _,o=uleb(o)
        for count in (direct,virtual):
            mid=0
            for _ in range(count):
                delta,o=uleb(o); flags,o=uleb(o); code,o=uleb(o); mid+=delta
                owner, proto, nameidx = struct.unpack_from('<HHI',d,mo+mid*8)
                shorty,ret,params = struct.unpack_from('<III',d,po+proto*12)
                target = (name, s(nameidx), s(shorty))
                if target not in TARGETS or t(ret)!='V': continue
                if target in found or not code: raise ValueError('ambiguous SDK entry')
                size=struct.unpack_from('<I',d,code+12)[0]
                if size < 2: raise ValueError('unexpected SDK method')
                pos=code+16
                found[target]=(pos,bytes(d[pos:pos+8]).hex(),size)
                opcode = d[pos]
                d[pos:pos+2]=b'\x0e\x00' # return-void: disable optional online initialization
                if opcode in (0x39, 0x62):
                    d[pos+2:pos+4]=b'\x00\x00'  # retain original instruction boundary
                elif opcode != 0x12:
                    raise ValueError('unexpected entry opcode')
    if set(found)!=TARGETS: raise ValueError('missing SDK init methods')
    d[12:32]=hashlib.sha1(d[32:]).digest()
    struct.pack_into('<I',d,8,zlib.adler32(d[12:]) & 0xffffffff)
    print('Disabled online SDK initialization:',found)
    return bytes(d)
