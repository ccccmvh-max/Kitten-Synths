/* GPL-3.0-only. Fixed-size, preallocated file; two copies, commit header last.
 * No FAT or directory writes. All data I/O confined to its validated extent. */
#define SD25_HALF 24u
#define SD25_SECTORS (2u*SD25_HALF)
#define SD25_MAGIC 0x2135324bu
typedef struct { uint32_t magic, gen, n, hash, check; } sd25_head;
static int sd25_read(uint32_t base, void *data, uint32_t n, uint32_t *gen)
{
    sd25_head h;
    *gen=0;
    if(sd_read_sector(base)!=SD_PROBE_OK)return -1;
    memcpy(&h,sd_sector,sizeof h);
    if(h.magic!=SD25_MAGIC || h.check!=proj_hash(&h,16u))return 0;
    if(!h.gen)return !h.n&&!h.hash ? 1:0; /* initialized empty */
    if(h.n!=n)return 0;
    uint8_t *d=data;
    for(uint32_t off=0;off<n;off+=512u){
        if(sd_read_sector(base+1u+off/512u)!=SD_PROBE_OK)return -1;
        uint32_t k=n-off<512u?n-off:512u;
        memcpy(d+off,sd_sector,k);
    }
    if(proj_hash(data,n)!=h.hash)return 0;
    *gen=h.gen;
    return 2;
}
/* Returns target copy (0/1) and generation, or -1 on I/O/uninitialized file.
 * A valid older copy remains usable if the newer payload/header is torn. */
static int sd25_pick(uint32_t base, void *data, uint32_t n, uint32_t *gen, int save)
{
    uint32_t a,b;
    int x=sd25_read(base,data,n,&a);
    int y=sd25_read(base+SD25_HALF,data,n,&b);
    if(x<0||y<0)return -1;
    if(x!=2&&y!=2){
        *gen=0;
        return save&&x==1&&y==1?0:-1;
    }
    unsigned latest=(y==2&&(x!=2||(int32_t)(b-a)>0));
    *gen=latest?b:a;
    return save?1-(int)latest:(int)latest;
}
static int sd25_write(uint32_t base, const void *data, uint32_t n, uint32_t gen)
{
    const uint8_t *d=data;
    sd25_head h={SD25_MAGIC,gen,n,proj_hash(data,n),0};
    h.check=proj_hash(&h,16u);
    for(uint32_t off=0;off<n;off+=512u){
        uint32_t k=n-off<512u?n-off:512u, lba=base+1u+off/512u;
        memset(sd_sector,0,512);
        memcpy(sd_sector,d+off,k);
        if(!sd_write_sector(lba)||sd_read_sector(lba)!=SD_PROBE_OK||
           memcmp(sd_sector,d+off,k))return 0;
    }
    memset(sd_sector,0,512);memcpy(sd_sector,&h,sizeof h);
    /* Commit only after every payload sector has been written and read back. */
    return sd_write_sector(base)&&sd_read_sector(base)==SD_PROBE_OK&&
           !memcmp(sd_sector,&h,sizeof h);
}
