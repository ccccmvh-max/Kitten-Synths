#include "sd26_group.h"
UI_SMALL static void sd26_capture(sd25_payload *q)
{
    memset(q,0,sizeof *q);
    proj_capture(&q->p);
    proj_trk_capture(&q->extra[0],NHEAVY);
    proj_trk_capture(&q->extra[1],TRK_DRUM2);
    drum_tw_pack(q->extra[1].e,&drum_sts[1]);
    if(sd24_n)q->bank_hash=proj_hash(sd24_bank,24u*sd24_n);
    for(unsigned i=0;i<NPART;i++)q->sd_ids[i]=sd24_id(&trk[i]);
}
UI_SMALL static void sd26_apply(sd25_payload *q)
{
    project_apply(&q->p);
    fm1_irq_off();
    scene_extra_apply_pair(&q->p,&q->extra[0],&q->extra[1],3u);
    memset(sd24_sel,0,sizeof sd24_sel);
    if(sd24_n && q->bank_hash==proj_hash(sd24_bank,24u*sd24_n))
        for(unsigned i=0;i<NPART;i++)
            if(q->sd_ids[i]<=sd24_n)sd24_sel[i]=q->sd_ids[i];
    fm1_irq_on();
}
UI_SMALL static int sd26_save(uint32_t base, sd25_payload *q, uint32_t gen)
{
    sd26_meta m={0};
    m.arr=arrangement;m.enabled=!!arrangement_enabled;m.live=live_sec;
    for(unsigned i=0;i<5;i++){
        if(i==4)sd26_capture(q);
        else{
            memset(q,0,sizeof *q);
            if(proj_ok(&proj_slot[i])){
                m.valid|=1u<<i;m.extra[i]=scene_extra_valid[i];
                q->p=proj_slot[i];memcpy(q->extra,scene_extra[i],sizeof q->extra);
            }
        }
        if(!sd25_write(SD26_CHILD(base,i),q,sizeof *q,gen))return 0;
    }
    return sd25_write(base,&m,sizeof m,gen);
}
/* All records prevalidated by pick. Return -1 on unexpected second-pass error.
 * Caller restores internal scenes (not modified in flash) on that error. */
UI_SMALL static int sd26_load(uint32_t base, sd25_payload *q, uint32_t gen)
{
    sd26_meta m;uint32_t g;
    if(sd25_read(base,&m,sizeof m,&g)!=2 || g!=gen)return 0;
    for(unsigned i=0;i<5;i++){
        if(sd25_read(SD26_CHILD(base,i),q,sizeof *q,&g)!=2 || g!=gen)return -1;
        if(i==4)sd26_apply(q);
        else{
            proj_slot[i]=q->p;
            if(!(m.valid&(1u<<i)))proj_slot[i].magic=0;
            memcpy(scene_extra[i],q->extra,sizeof q->extra);
            scene_extra_valid[i]=m.extra[i];
        }
    }
    arrangement=m.arr;arrangement_enabled=m.enabled;live_sec=m.live;
    return 1;
}
UI_SMALL static void sd26_rollback(void)
{
    /* Hydrating extras uses the live tracks, so preserve the current working pattern. */
    song_backup();
    for(unsigned i=0;i<4;i++){proj_fetch(i);scene_extra_valid[i]=0;}
    scene_extra_boot();
    song_restore();
    arrangement=persist_saved.arrangement;arrangement_enabled=0;live_sec=-1;
    sec_dirty=scene_extra_dirty=song_dirty=0;
}
UI_SMALL static void sd26_project(int save)
{
    if(song.playing||transport_req||rec_wait||!audio_quiet()){ui_message("STOP / RELEASE");return;}
    sd25_payload *q=(void*)work_scratch.flash.kitten;
    sd26_meta m;uint32_t gen=0;int ok=0;
    lcd_sync();sd25_mode=2;
    uint8_t r=sd_probe_boot();
    sd25_mode=0;
    if(r==SD_PROBE_OK && sd25_lba){
        sd_bus_start();
        int slot=sd26_pick(sd25_lba,q,&m,&gen,save);
        if(slot>=0){
            uint32_t base=sd25_lba+(uint32_t)slot*SD26_HALF;
            if(save){if(!++gen)gen=1;ok=sd26_save(base,q,gen);}
            else ok=sd26_load(base,q,gen);
        }
        sd_release();sd_bus_finish();
    }
    lcd_init();ui.force=1;
    if(ok<0){sd26_rollback();ui_message("IO ERR / INTERNAL A-D");return;}
    if(ok){sd26_session=1;sec_dirty=scene_extra_dirty=song_dirty=0;}
    ui_message(ok?(save?"SD PROJECT SAVED":"SD PROJECT LOADED"):(!sd25_lba?"NO PROJECTS.K26":"SD FILE / IO ERR"));
}
