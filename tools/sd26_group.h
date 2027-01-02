/* Each half: metadata commit at sector 0, five checked records at sectors 8..127.
 * A new generation is visible only once every child was written and verified. */
#define SD26_HALF 128u
#define SD26_CHILD(base,i) ((base)+8u+SD25_HALF*(i))
typedef struct {
    arr_config_t arr;
    uint8_t valid, extra[4], enabled;
    int8_t live;
} sd26_meta;
_Static_assert(sizeof(sd26_meta)<=512u,"SD26 metadata");
UI_SMALL static int sd26_check(uint32_t base, sd25_payload *q, sd26_meta *m, uint32_t *gen)
{
    int r=sd25_read(base,m,sizeof *m,gen);
    if(r!=2)return r;
    if(m->valid>15 || m->enabled>1 || m->live< -1 || m->live>3 || !arr_valid(&m->arr,15u))return 0;
    for(unsigned i=0;i<5;i++){
        uint32_t g;
        if(i<4 && m->extra[i]>3)return 0;
        r=sd25_read(SD26_CHILD(base,i),q,sizeof *q,&g);
        if(r<0)return r;
        if(r!=2 || g!=*gen || ((i==4 || (m->valid&(1u<<i))) && !proj_ok(&q->p)))return 0;
    }
    return 2;
}
UI_SMALL static int sd26_pick(uint32_t base, sd25_payload *q, sd26_meta *m, uint32_t *gen, int save)
{
    uint32_t a,b;
    int x=sd26_check(base,q,m,&a), y=sd26_check(base+SD26_HALF,q,m,&b);
    if(x<0||y<0)return -1;
    if(x!=2&&y!=2){*gen=0;return save&&x==1&&y==1?0:-1;}
    unsigned latest=y==2&&(x!=2||(int32_t)(b-a)>0);
    *gen=latest?b:a;
    return save?1-(int)latest:(int)latest;
}
