/* Working six-track snapshot; leaves internal A-D and arrangement untouched. */
#include "sd25_store.h"
typedef struct {
    project_t p;
    proj_trk_t extra[2];
    uint32_t bank_hash;
    uint8_t sd_ids[NPART];
} sd25_payload;
_Static_assert(sizeof(sd25_payload)<=23u*512u && sizeof(sd25_payload)<=sizeof work_scratch.flash.kitten,"SD25 snapshot capacity");
static void sd25_project(int save)
{
    if(song.playing||transport_req||rec_wait||!audio_quiet()){ui_message("STOP / RELEASE");return;}
    sd25_payload *q=(void*)work_scratch.flash.kitten;
    uint32_t gen=0; int ok=0;
    lcd_sync();
    sd25_mode=1;
    uint8_t r=sd_probe_boot();
    sd25_mode=0;
    if(r==SD_PROBE_OK && sd25_lba){
        sd_bus_start();
        int slot=sd25_pick(sd25_lba,q,sizeof *q,&gen,save);
        if(slot>=0){
            uint32_t base=sd25_lba+(uint32_t)slot*SD25_HALF;
            if(save){
                memset(q,0,sizeof *q);
                proj_capture(&q->p);
                proj_trk_capture(&q->extra[0],NHEAVY);
                proj_trk_capture(&q->extra[1],TRK_DRUM2);
                drum_tw_pack(q->extra[1].e,&drum_sts[1]);
                if(sd24_n)q->bank_hash=proj_hash(sd24_bank,24u*sd24_n);
                for(unsigned i=0;i<NPART;i++)q->sd_ids[i]=sd24_id(&trk[i]);
                if(!++gen)gen=1;
                ok=sd25_write(base,q,sizeof *q,gen);
            }else if(sd25_read(base,q,sizeof *q,&gen)==2 && proj_ok(&q->p)){
                /* No live state changes until the whole saved record passes validation. */
                project_apply(&q->p);
                fm1_irq_off();
                scene_extra_apply_pair(&q->p,&q->extra[0],&q->extra[1],3u);
                memset(sd24_sel,0,sizeof sd24_sel);
                if(sd24_n && q->bank_hash==proj_hash(sd24_bank,24u*sd24_n))
                    for(unsigned i=0;i<NPART;i++)
                        if(q->sd_ids[i]<=sd24_n)sd24_sel[i]=q->sd_ids[i];
                fm1_irq_on();
                ok=1;
            }
        }
        sd_release();
        sd_bus_finish();
    }
    lcd_init();
    ui.force=1;
    ui_message(ok?(save?"SD SAVED":"SD LOADED"):(!sd25_lba?"NO PROJECTS.K25":"SD FILE / IO ERR"));
}
