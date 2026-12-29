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

p=src/'ui.c'
s=p.read_text()
a=s.index('UI_SMALL static uint32_t preset_pos(')
s=s[:a]+Path(__file__).with_name('memory7_az.h').read_text()+'\n'+s[a:]
s=sub(s,'    *total = browse_count() + up_count() + nf;', '''    if(az_active()){
        az_build();*total=az_count;
        for(uint32_t i=0;i<az_count;i++)if(az_order[i]==cur)return i;
        return 0;
    }
    *total = browse_count() + up_count() + nf;''')
for fn,code in [('preset_at','return base_at(az_order[n%az_count],k);'),('preset_kind','return base_kind(az_order[n%az_count]);')]:
    a=s.index('{',s.index('static '+('uint32_t ' if fn=='preset_at' else 'const char *')+fn+'('))+1
    s=s[:a]+'\n    if(az_active()){az_build();'+code+'}'+s[a:]
s=sub(s,'fav_at = (int8_t)(n < fav_list(b)', 'fav_at = (int8_t)(!az_active() && n < fav_list(b)')
s=sub(s,'if (fav_at < 0 || cur != (uint32_t)fav_at)', 'if (az_active() || fav_at < 0 || cur != (uint32_t)fav_at)')
a=s.index('UI_SMALL static void browse_engine(')
b=s.index('\n}',a)+2
s=s[:a]+'''UI_SMALL static void browse_engine(int32_t steps)
{
    uint32_t tr=trk_index(TSEL),i,n,total,cur=preset_pos(&total),b[FAV_N],nf=fav_list(b);
    if(tr>=NPART)return;
    if(az_active())i=NENGINES;
    else if(cur<nf)i=NENGINES+1u;
    else for(i=0;i<NENGINES && BROWSE_ENGINES[i]!=TSEL->eng_req;i++) {}
    for(n=0;n<NENGINES+2u;n++){
        i=(i+(steps>0?1u:NENGINES+1u))%(NENGINES+2u);
        if(i==NENGINES+1u && !nf)continue;
        if(i<NENGINES && !eng_allowed(tr,BROWSE_ENGINES[i]))continue;
        if(!session_leave(TSEL))return;
        az_on[tr]=(i==NENGINES);fav_at=-1;
        if(i>=NENGINES){
            preset_go(0);ui_message(i==NENGINES?"A-Z":"FAVORITOS");return;
        }
        select_engine(BROWSE_ENGINES[i]);session_enter(TSEL);return;
    }
}'''+s[b:]
p.write_text(s)
edit('ui_draw.c','fav_window(cur) ? "FAV" : ENGINES','az_active() ? "A-Z" : fav_window(cur) ? "FAV" : ENGINES')
edit('splash.c','"SAMPLES / PREVIEW / EDIT RAM"','"SAMPLES / PREVIEW / A-Z"')
edit('../..'+'/tests/ui_pages_test.c','static int up_used(uint32_t k) { return k < 2; }','''static void session_user_base(uint32_t k,int16_t *p){(void)k;memset(p,0,sizeof(int16_t)*P_COUNT);}
static int up_used(uint32_t k) { return k < 2; }''')
edit('../../tests/project_test.c','    proj_capture(&q);\n    host_tracks_init();','''    trk[0].p[P_ATK]=37;trk[0].p[P_REV]=71;
    proj_capture(&q);
    host_tracks_init();''')
edit('../../tests/project_test.c','    ok = q.drdly == 77','''    if(trk[0].p[P_ATK]!=37 || trk[0].p[P_REV]!=71)return 1;
    puts("V07 saved project sound recall PASS");
    ok = q.drdly == 77''')

# Only the alphabetical view reverses columns; USER rows show their engine too.
edit('ui.c','static int up_used(uint32_t k);','static uint32_t az_user_engine(uint32_t k);\nstatic int up_used(uint32_t k);')
edit('upreset.c','static void session_user_base(','''static uint32_t az_user_engine(uint32_t k){return up_used(k)?up_rec(k)->engine%NENGINES:0;}
static void session_user_base(''')
edit('../../tests/ui_pages_test.c','static void session_user_base(','''static uint32_t az_user_engine(uint32_t k){return k%NENGINES;}
static void session_user_base(''')
edit('ui_draw.c','''        cv_text(14, y, &FONT_S, tag, sel ? C_GRAY : C_DIM);
        cv_text(100, y, &FONT_S, nm, sel ? C_WHITE : C_GRAY);''','''        if(az_active()){
            uint32_t eng=e==NENGINES?az_user_engine(k):e;
            cv_text(14,y,&FONT_S,nm,sel?C_WHITE:C_GRAY);
            cv_text(142,y,&FONT_S,ENGINES[eng]->name,sel?C_GRAY:C_DIM);
        } else {
            cv_text(14, y, &FONT_S, tag, sel ? C_GRAY : C_DIM);
            cv_text(100, y, &FONT_S, nm, sel ? C_WHITE : C_GRAY);
        }''')

p=src/'ui.c'
s=p.read_text().replace('fav_list(uint32_t *b)','fav_list(uint16_t *b)')
s=s.replace('uint32_t b[FAV_N], nf','uint16_t b[FAV_N]; uint32_t nf').replace('uint32_t b[FAV_N];','uint16_t b[FAV_N];')
s=s.replace(', b[FAV_N];','; uint16_t b[FAV_N];').replace(',b[FAV_N],nf=', '; uint16_t b[FAV_N]; uint32_t nf=')
p.write_text(s)
