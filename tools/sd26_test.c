#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define UI_SMALL
enum {SD_PROBE_OK=4};
static uint8_t media[256][512],backup[256][512],sd_sector[512];
static int budget=-1;
static int sd_read_sector(uint32_t lba){assert(lba>=100&&lba<356);memcpy(sd_sector,media[lba-100],512);return SD_PROBE_OK;}
static int sd_write_sector(uint32_t lba){assert(lba>=100&&lba<356);if(budget==0){memcpy(media[lba-100],sd_sector,19);return 0;}if(budget>0)budget--;memcpy(media[lba-100],sd_sector,512);return 1;}
static uint32_t proj_hash(const void *p,uint32_t n){uint32_t h=2166136261u;const uint8_t*b=p;while(n--)h=(h^*b++)*16777619u;return h;}
typedef struct {uint32_t magic;uint8_t data[9908];} project_t;
typedef struct {project_t p;} sd25_payload;
typedef struct {uint8_t a[36];} arr_config_t;
static int proj_ok(const project_t*p){return p->magic==0x1234;}
static int arr_valid(const arr_config_t*a,unsigned m){return a->a[0]==1 && m==15;}
#include "sd25_store.h"
#include "sd26_group.h"
static sd25_payload q;
static int save(uint32_t base,uint32_t gen){
    sd26_meta m={.arr={{1}},.valid=15,.extra={3,3,3,3},.enabled=1,.live=2};
    for(unsigned i=0;i<5;i++){
        q.p.magic=0x1234;memset(q.p.data,gen*10+i,sizeof q.p.data);
        if(!sd25_write(SD26_CHILD(base,i),&q,sizeof q,gen))return 0;
    }
    return sd25_write(base,&m,sizeof m,gen);
}
static void check(unsigned latest,uint32_t gen){
    sd26_meta m;uint32_t g;
    assert(sd26_pick(100,&q,&m,&g,0)==(int)latest&&g==gen);
    uint32_t base=100+latest*SD26_HALF;
    assert(sd26_check(base,&q,&m,&g)==2 && g==gen);
    assert(m.valid==15 && m.enabled==1 && m.live==2);
    for(unsigned i=0;i<5;i++){
        assert(sd25_read(SD26_CHILD(base,i),&q,sizeof q,&g)==2 && g==gen);
        for(unsigned j=0;j<sizeof q.p.data;j++)assert(q.p.data[j]==gen*10+i);
    }
}
int main(void){
    sd25_head h={SD25_MAGIC,0,0,0,0};h.check=proj_hash(&h,16);
    memcpy(media[0],&h,sizeof h);memcpy(media[128],&h,sizeof h);
    sd26_meta m;uint32_t g;
    assert(sd26_pick(100,&q,&m,&g,1)==0&&!g);
    assert(save(100,1));check(0,1);memcpy(backup,media,sizeof media);
    for(int cut=0;cut<107;cut++){
        memcpy(media,backup,sizeof media);budget=cut;assert(!save(228,2));budget=-1;
        int latest=sd26_pick(100,&q,&m,&g,0);assert(latest>=0);assert(g==1||g==2);
        check((unsigned)latest,g);
    }
    memcpy(media,backup,sizeof media);assert(save(228,2));check(1,2);
    media[128+8+24*2+2][41]^=1;check(0,1);
    memset(media,0,sizeof media);assert(sd26_pick(100,&q,&m,&g,1)<0);
    puts("SD26 five-record project + metadata: 107 interrupted writes, whole-generation fallback and corruption rejection PASS");
}
