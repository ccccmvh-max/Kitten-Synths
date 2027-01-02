#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
enum { SD_PROBE_OK=4 };
static uint8_t media[48][512], sd_sector[512];
static int budget=-1;
static int sd_read_sector(uint32_t lba){assert(lba>=100&&lba<148);memcpy(sd_sector,media[lba-100],512);return SD_PROBE_OK;}
static int sd_write_sector(uint32_t lba){assert(lba>=100&&lba<148);if(budget==0){memcpy(media[lba-100],sd_sector,19);return 0;}if(budget>0)budget--;memcpy(media[lba-100],sd_sector,512);return 1;}
static uint32_t proj_hash(const void *p,uint32_t n){uint32_t h=2166136261u;const uint8_t *b=p;while(n--)h=(h^*b++)*16777619u;return h;}
#include "sd25_store.h"
static uint8_t old[9912], newer[9912], temp[9912], backup[48][512];
int main(void){
    sd25_head h={SD25_MAGIC,0,0,0,0};h.check=proj_hash(&h,16);memcpy(media[0],&h,sizeof h);memcpy(media[24],&h,sizeof h);
    uint32_t gen;assert(sd25_pick(100,temp,sizeof temp,&gen,1)==0 && !gen);
    memset(old,0x4a,sizeof old);memset(newer,0x6b,sizeof newer);
    assert(sd25_write(100,old,sizeof old,1));assert(sd25_pick(100,temp,sizeof temp,&gen,0)==0&&gen==1);
    memcpy(backup,media,sizeof media);
    for(int cut=0;cut<=20;cut++){
        memcpy(media,backup,sizeof media);budget=cut;
        assert(sd25_pick(100,temp,sizeof temp,&gen,1)==1&&gen==1);
        assert(!sd25_write(124,newer,sizeof newer,2));budget=-1;
        int latest=sd25_pick(100,temp,sizeof temp,&gen,0);
        /* A torn return can still leave a fully committed and valid header. */
        assert(latest>=0&&sd25_read(100+24*latest,temp,sizeof temp,&gen)==2);
        assert(!memcmp(temp,gen==1?old:newer,sizeof temp));
        assert(gen==1||gen==2);
    }
    memcpy(media,backup,sizeof media);
    assert(sd25_write(124,newer,sizeof newer,2));
    assert(sd25_pick(100,temp,sizeof temp,&gen,0)==1&&gen==2);
    assert(sd25_read(124,temp,sizeof temp,&gen)==2&&!memcmp(temp,newer,sizeof temp));
    media[25][30]^=1;
    assert(sd25_pick(100,temp,sizeof temp,&gen,0)==0&&gen==1);
    memset(media,0,sizeof media);
    assert(sd25_pick(100,temp,sizeof temp,&gen,1)==-1);
    puts("SD25 A/B atomic commit, every interrupted write, CRC/hash fallback and wrong file rejection PASS");
}
