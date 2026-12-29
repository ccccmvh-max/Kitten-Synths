from pathlib import Path
import sys
src=Path(sys.argv[1])/'firmware/src'
def sub(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
def edit(file,a,b):
    p=src/file
    p.write_text(sub(p.read_text(),a,b))
p=src/'ui.c'
s=p.read_text()
s=sub(s,'#define FAV_N 30u','#define FAV_N 60u').replace('FULL (30)','FULL (60)').replace('up to 30 sounds','up to 60 sounds')
i=s.index('static uint16_t fav[FAV_N]')
s=s[:i]+'static uint16_t fav[FAV_N] = {'+', '.join(['FAV_NONE']*60)+'};'+s[s.index(';',i)+1:]
s=sub(s,'uint32_t crc30;', 'uint32_t crc30;\n    uint16_t tail[30];\n    uint32_t crc60;')
s=sub(s,'else r->extra[i-16]=k;', 'else if(i<30) r->extra[i-16]=k; else r->tail[i-30]=k;')
s=sub(s,'r->crc30 = st_crc32(&r->fmagic, 68u);','r->crc30 = st_crc32(&r->fmagic, 68u);\n    r->crc60 = st_crc32(&r->fmagic, 132u);')
s=sub(s,'memcpy(fav + 16, r->extra, sizeof r->extra);','''memcpy(fav + 16, r->extra, sizeof r->extra);
        memset(fav+30,255,sizeof r->tail);
        if(r->crc60==st_crc32(&r->fmagic,132u)) memcpy(fav+30,r->tail,sizeof r->tail);''')
edit('project.c','sizeof(side_rec_t) == 112u','sizeof(side_rec_t) == 176u')
# Reuse the exact factory initialisation (including Kitten's trims).
a=s.index('    for (i = 0; i < P_E0;',s.index('static void apply_preset_to('))
b=s.index('    fm6_track_loaded(t);',a)
factory='''static void session_factory(track_t *t,int16_t *v)
{
    const engine_t *e=ENGINES[t->eng_req%NENGINES];
    uint32_t pi=t->preset % e->npresets,i;
    int keep_arp=0,kbd_hold=0;
    memcpy(v,t->p,sizeof t->p);
'''+s[a:b].replace('t->p[','v[').replace('preset_extras(t->p,','preset_extras(v,')+'}\n'
i=s.index('UI_SMALL static int preset_go_to(')
s=s[:i]+factory+Path(__file__).with_name('memory7.h').read_text()+'\n'+s[i:]
s=sub(s,'    fav_at = (int8_t)(n < fav_list(b)', '    if (!session_leave(TSEL)) return;\n    fav_at = (int8_t)(n < fav_list(b)')
s=sub(s,'if (!up_load(k)) pv_sound(TSEL);','if (!up_load(k)) {session_enter(TSEL); pv_sound(TSEL);}')
s=sub(s,'    apply_preset(k);\n    pv_sound(TSEL);','    apply_preset(k);\n    session_enter(TSEL);\n    pv_sound(TSEL);')
s=sub(s,'            fav_at=-1;\n            select_engine(BROWSE_ENGINES[i]);','''            if(!session_leave(TSEL)) return;
            fav_at=-1;
            select_engine(BROWSE_ENGINES[i]);
            session_enter(TSEL);''')
# The physical encoders and editor select a single destination per action.
p.write_text(s)
edit('upreset.c','UI_SMALL static int up_load_to(','''static void session_user_base(uint32_t k,int16_t *p){up_values(up_rec(k),p);}
UI_SMALL static int up_load_to(''')
edit('upreset.c','if (!up_load(k)) pv_sound(TSEL);','if(!session_leave(TSEL))return;\n        if (!up_load(k)) {session_enter(TSEL);pv_sound(TSEL);}')
edit('upreset.c','    rc = op == 1u ? up_put(k, 0) : up_store(k, 0);','''    rc = op == 1u ? up_put(k, 0) : up_store(k, 0);
    if(!rc)for(uint32_t tr=0;tr<NPART;tr++){
        uint32_t pos=session_find(tr*512u+NBANK+k);
        if(pos<edits_used){
            uint32_t len=session_len(pos);
            for(uint32_t j=pos+len;j<edits_used;j++)edits[j-len]=edits[j];
            edits_used-=len;
        }
    }''')
edit('project.c','    d->preset = trk[j].preset;','''    d->preset = trk[j].preset;
    if(j<NPART && trk[j].user && trk[j].user<=UP_SLOTS)
        d->preset=(uint8_t)(0xc0u+trk[j].user-1u);''')
edit('project.c','        memcpy(t->step, s->step, sizeof t->step);','''        if(k<NPART && s->preset>=0xc0u && s->preset<0xc0u+UP_SLOTS){
            t->preset=0;t->user=(uint8_t)(s->preset-0xc0u+1u);
        }
        memcpy(t->step, s->step, sizeof t->step);''')
edit('project.c','    kd_apply(KS_N - 1u, q);','    kd_apply(KS_N - 1u, q);\n    session_boot_reset();')
edit('splash.c','"V06 RETRO 80"','"V07 RETRO 80"')
edit('splash.c','"2 DRUM TRACKS"','"2 DRUM TRACKS / 60 FAV"')
edit('splash.c','"SAMPLES / PREVIEW"','"SAMPLES / PREVIEW / EDIT RAM"')
