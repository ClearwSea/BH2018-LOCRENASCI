/* SEA 2.4 ARMv7, invoked from the Unity UI thread. */
typedef unsigned U;
typedef void *Obj;
#define FN(address, type) ((type)(base + (address)))
struct Asset { char key[48]; unsigned size, crc, width, height; };
#include "images.inc"

static int matches(Obj key, const char *name) {
    if (!key) return 0;
    U n = ((U *)key)[2];
    const unsigned short *s = (const unsigned short *)((char *)key + 12);
    for (U i = 0; i < n; ++i)
        if (!name[i] || s[i] != (unsigned char)name[i]) return 0;
    return !name[n];
}

static int os(int number, int a, int b, int c) {
    register int nr __asm__("r7") = number;
    register int x __asm__("r0") = a;
    register int y __asm__("r1") = b;
    register int z __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(x) : "r"(nr), "r"(y), "r"(z) : "memory","cc");
    return x;
}

static Obj klass(U base, const char *ns, const char *name) {
    U count = 0;
    Obj domain = FN(0x3a5cf30, Obj(*)(void))();
    if (!domain) return 0;
    Obj *list = FN(0x3a5cf3c, Obj*(*)(Obj,U*))(domain,&count);
    if (!list || count > 1024) return 0;
    for (U i=0; i<count; ++i) {
        Obj image = FN(0x3a5ca14, Obj(*)(Obj))(list[i]);
        Obj k = FN(0x3a5ca38, Obj(*)(Obj,const char*,const char*))(image,ns,name);
        if (k) return k;
    }
    return 0;
}

static Obj method(U base, Obj k, const char *name, int argc) {
    return k ? FN(0x3a5ca60, Obj(*)(Obj,const char*,int))(k,name,argc) : 0;
}

static Obj read_png(U base, const struct Asset *asset) {
    char file[256];
    U i=0;
    for (; i<sizeof(PRIVATE_ROOT)-1; ++i) file[i]=PRIVATE_ROOT[i];
    for (const char *p=asset->key; *p; ++p) file[i++] = *p;
    file[i] = 0;
    int fd = os(5,(int)file,0100000,0); /* open read-only, O_NOFOLLOW */
    if (fd < 0) return 0;
    Obj bytes = 0;
    if (os(19,fd,0,2) == (int)asset->size && os(19,fd,0,0)==0) {
        Obj byte = klass(base,"System","Byte");
        if (byte) bytes = FN(0x3a5ca00, Obj(*)(Obj,U))(byte,asset->size);
    }
    if (bytes) {
        unsigned char *data = (unsigned char *)bytes + 16;
        U got=0, crc=~0u;
        while (got < asset->size) {
            int n=os(3,fd,(int)(data+got),asset->size-got);
            if (n<=0) break;
            got+=(U)n;
        }
        for (U j=0; j<got; ++j) {
            crc ^= data[j];
            for (int k=0;k<8;++k) crc=(crc>>1)^(0xedb88320u & -(crc&1u));
        }
        if (got!=asset->size || ~crc!=asset->crc) bytes=0;
    }
    os(6,fd,0,0);
    return bytes;
}

typedef Obj (*Invoke)(Obj,Obj,Obj*,Obj*);
static Obj load(U base, const struct Asset *asset, Obj *texture_out) {
    Obj bytes = read_png(base,asset);
    if (!bytes) return 0;
    Obj k=klass(base,"UnityEngine","Texture2D");
    Obj ctor=method(base,k,".ctor",2), load_image=method(base,k,"LoadImage",1);
    Obj object_class=klass(base,"UnityEngine","Object");
    Obj destroy=method(base,object_class,"Destroy",1);
    Obj set_flags=method(base,object_class,"set_hideFlags",1);
    typedef Obj (*Create)(Obj,float*,float*,float,U,int,float*);
    Create create=FN(0x3a5c9e8, Create(*)(const char*))("UnityEngine.Sprite::INTERNAL_CALL_Create");
    if (!ctor || !load_image || !create || !destroy || !set_flags) return 0;
    Invoke invoke=FN(0x3a5d200,Invoke);
    Obj texture=FN(0x3a5d19c,Obj(*)(Obj))(k), ex=0, sprite=0;
    if (!texture) return 0;
    int two=2;
    Obj args[]={&two,&two};
    invoke(ctor,texture,args,&ex);
    if (!ex) {
        Obj ok=invoke(load_image,texture,&bytes,&ex);
        if (!ex && ok && *(unsigned char *)FN(0x3a5d1c8,Obj(*)(Obj))(ok)) {
            float rect[]={0,0,(float)asset->width,(float)asset->height};
            float pivot[]={0.5f,0.5f}, border[]={0,0,0,0};
            sprite=create(texture,rect,pivot,100.0f,0,0,border);
        }
    }
    if (sprite) {
        /* DontUnloadUnusedAsset (32) is needed on both native objects. */
        int flags=32;
        Obj flag_arg=&flags;
        ex=0; invoke(set_flags,texture,&flag_arg,&ex);
        if (!ex) invoke(set_flags,sprite,&flag_arg,&ex);
        if (ex) { ex=0; invoke(destroy,0,&sprite,&ex); sprite=0; }
    }
    if (!sprite) { ex=0; invoke(destroy,0,&texture,&ex); }
    *texture_out = sprite ? texture : 0;
    return sprite;
}

static void destroy_object(U base, Obj object) {
    if (!object) return;
    Obj destroy=method(base,klass(base,"UnityEngine","Object"),"Destroy",1), ex=0;
    if (destroy) FN(0x3a5d200,Invoke)(destroy,0,&object,&ex);
}

int setup(U base, Obj image, Obj key) {
    if (!image || !key) return 0;
    U *handles=(U *)(base+0x463466c);
    for (U i=0; i<sizeof(assets)/sizeof(*assets); ++i) {
        if (!matches(key,assets[i].key)) continue;
        Obj sprite=handles[i] ? FN(0x3a5d0ec,Obj(*)(U))(handles[i]) : 0;
        /* A GC handle keeps the wrapper alive, not its Unity native object. */
        Obj cached_texture=0;
        int sprite_alive=sprite && FN(0x352da0c,Obj(*)(Obj,Obj))(sprite,0);
        if (sprite_alive) cached_texture=FN(0x3434c04,Obj(*)(Obj,Obj))(sprite,0);
        if (handles[i] && (!sprite_alive || !cached_texture ||
                           !FN(0x352da0c,Obj(*)(Obj,Obj))(cached_texture,0))) {
            if (sprite_alive) destroy_object(base,sprite);
            FN(0x3a5d0f0,void(*)(U))(handles[i]);
            handles[i]=0;
            sprite=0;
        }
        if (!sprite) {
            Obj texture=0;
            sprite=load(base,&assets[i],&texture);
            if (!sprite) return 0;
            handles[i]=FN(0x3a5d0e4,U(*)(Obj,int))(sprite,0);
            if (!handles[i]) { destroy_object(base,sprite); destroy_object(base,texture); return 0; }
        }
        /* Only supply images use the stock envelope fitter and oversized Pic.
         * Announcement, bridge, and ExtraStory9 images retain their original layout. */
        if (i >= 4) {
            Obj fitter_class=klass(base,"UnityEngine.UI","AspectRatioFitter");
            if (!fitter_class) return 0;
            Obj type=FN(0x3a5ca98,Obj(*)(Obj))(fitter_class);
            Obj type_object=type ? FN(0x3a5d2a4,Obj(*)(Obj))(type) : 0;
            if (!type_object) return 0;
            Obj fitter=FN(0x3041d04,Obj(*)(Obj,Obj,Obj))(image,type_object,0);
            if (fitter) FN(0x2f96bd8,void(*)(Obj,int,Obj))(fitter,0,0);
            Obj rect=FN(0x25ee414,Obj(*)(Obj,Obj))(image,0);
            if (!rect) return 0;
            FN(0x35c90d0,void(*)(Obj,float,float,Obj))(rect,0.0f,0.0f,0);
        }
        /* The bulletin Pics prefab is Sliced, whose zero-border fallback
         * passes false to GenerateSimpleSprite even when preserveAspect is set. */
        if (i == 0) {
            Obj rect=FN(0x25ee414,Obj(*)(Obj,Obj))(image,0);
            Obj parent=rect ? FN(0x3445208,Obj(*)(Obj,Obj))(rect,0) : 0;
            if (parent && FN(0x3446d14,int(*)(Obj,Obj))(parent,0)==2) {
                Obj frame=FN(0x344768c,Obj(*)(Obj,int,Obj))(parent,0,0);
                Obj pics=FN(0x344768c,Obj(*)(Obj,int,Obj))(parent,1,0);
                if (frame && pics==rect) {
                    FN(0x35c90d0,void(*)(Obj,float,float,Obj))(rect,774.0f,192.0f,0);
                    FN(0x35c90d0,void(*)(Obj,float,float,Obj))(frame,780.0f,198.0f,0);
                }
            }
            FN(0x25e54d0,void(*)(Obj,int,Obj))(image,0,0);
        }
        FN(0x25f7ca8,void(*)(Obj,int,Obj))(image,1,0);
        FN(0x25e5424,void(*)(Obj,Obj,Obj))(image,sprite,0);
        return 1;
    }
    return 0;
}

Obj local_recharge_icon(U base, Obj product) {
    const char *icon = 0;
    if (matches(product, "local_hcoin_60")) icon = "HardCoinTier1";
    else if (matches(product, "local_hcoin_300")) icon = "HardCoinTier5";
    else if (matches(product, "local_hcoin_980")) icon = "HardCoinTier10";
    else if (matches(product, "local_hcoin_1980")) icon = "HardCoinTier20";
    else if (matches(product, "local_hcoin_3280")) icon = "HardCoinTier50";
    else if (matches(product, "local_hcoin_6480")) icon = "HardCoinTier60";
    return icon ? FN(0x3a5d22c, Obj(*)(const char *))(icon) : 0;
}

void local_recharge_click(U base, Obj network, Obj product) {
    if (!network || !product) return;
    const char *prefix = "local_hcoin_";
    if (((U *)product)[2] < 12) return;
    const unsigned short *s = (const unsigned short *)((char *)product + 12);
    for (U i = 0; i < 12; ++i)
        if (s[i] != (unsigned char)prefix[i]) return;
    Obj k = klass(base, "System", "Guid");
    if (!k) return;
    Obj make = method(base, k, "NewGuid", 0);
    Obj format = method(base, k, "ToString", 0);
    if (!make || !format) return;
    Invoke invoke = FN(0x3a5d200, Invoke);
    Obj ex = 0;
    Obj boxed = invoke(make, 0, 0, &ex);
    if (!boxed || ex) return;
    Obj value = FN(0x3a5d1c8, Obj(*)(Obj))(boxed);
    Obj nonce = invoke(format, value, 0, &ex);
    if (!nonce || ex) return;
    Obj cny = FN(0x3a5d22c, Obj(*)(const char *))("CNY");
    if (!cny) return;
    FN(0x1367168, void(*)(Obj, Obj, Obj, Obj, Obj))(network, nonce, cny, product, 0);
}
