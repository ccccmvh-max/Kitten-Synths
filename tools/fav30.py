"""Apply after V04. Keep the 80-byte V04 settings prefix and all bank IDs."""
import sys,re
from pathlib import Path
src=Path(sys.argv[1])/'firmware/src'
def sub(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
def change(file,a,b):
    p=src/file
    p.write_text(sub(p.read_text(),a,b))
p=src/'ui.c'
s=p.read_text()
bank=[]
for eng,kind,patches in [
(0,'ANALOG',[
('BASS','VELVET SUB','{2,3,28,0,66,8,24,52},{1,72,98,22},12,1,FX(2,0,0,0),XP(P_TRANS+1,-24,P_GLIDE+1,19)'),
('BASS','PULSE FUNK','{4,5,45,8,44,31,26,64},{0,46,46,17},49,1,FX(5,5,0,3),XP(P_TRANS+1,-24,P_LRATE+1,37,P_LD_SHP+1,14)'),
('LEAD','NEON GLIDE','{0,10,57,0,82,18,8,64},{3,73,109,35},19,1,FX(2,19,32,22),XP(P_GLIDE+1,42,P_GLMODE+1,1)'),
('LEAD','SILK SOLO','{2,4,36,0,99,9,0,54},{9,62,103,43},7,1,FX(0,14,24,29),XP(P_LRATE+1,81,P_LD_PIT+1,1,P_GLIDE+1,26)'),
('PAD','DUSK PWM','{4,14,58,14,61,6,0,36},{52,86,101,79},8,0,FX(0,47,9,42),XP(P_LRATE+1,23,P_LD_SHP+1,24)'),
('PAD','SOLAR STR','{0,17,60,0,74,7,0,40},{36,84,93,69},14,0,FX(0,39,14,45)'),
('KEYS','POLY 84','{0,9,55,0,55,13,4,55},{5,65,58,42},34,0,FX(0,33,8,19)')]),
(1,'DIGITAL',[
('BASS','FM RUBBER','{4,1,1,2,63,23,9,0},{0,58,56,19},0,1,FX(0,0,0,3),XP(P_TRANS+1,-24)'),
('KEYS','AURORA EP','{4,1,1,14,49,56,2,0},{3,89,39,60},0,0,FX(0,34,16,36)'),
('PLUCK','PRISM PLK','{4,2,1,5,54,23,2,0},{0,61,4,39},0,0,FX(0,18,35,27)')])]:
    f=src/('eng_'+kind.lower()+'.c')
    a=f.read_text()
    i=a.index('\n};',a.index('preset_t '+kind+'_PRESETS[]'))
    for cat,name,params in patches:
        bank.append('    {BK_%s, %d, "%s"},'%(cat,eng,name))
    f.write_text(a[:i].rstrip().rstrip(',')+',\n'+''.join('    {"%s",%s},\n'%(name,params) for _,name,params in patches)+a[i:])
i=s.index('\n};',s.index(' BANK[] = {'))
s=s[:i]+'\n'+'\n'.join(bank)+s[i:]
s=sub(s,'#define FAV_N 16u','#define FAV_N 30u').replace('FULL (16)','FULL (30)').replace('up to 16 sounds','up to 30 sounds')
a=s.index('static uint16_t fav[FAV_N]')
s=s[:a]+'static uint16_t fav[FAV_N] = {'+', '.join(['FAV_NONE']*30)+'};'+s[s.index(';',a)+1:]
s=sub(s,'uint16_t fav[FAV_N];\n    uint32_t fcrc;', '''uint16_t fav[16];
    uint32_t fcrc;
    uint16_t extra[14];
    uint32_t crc30;''')
s=sub(s,'memcpy(r->fav, fav, sizeof fav);','memcpy(r->fav, fav, sizeof r->fav);')
s=sub(s,'r->fcrc = st_crc32(&r->fmagic, 4u + sizeof r->fav);','''r->fcrc = st_crc32(&r->fmagic, 4u + sizeof r->fav);
    memcpy(r->extra, fav + 16, sizeof r->extra);
    r->crc30 = st_crc32(&r->fmagic, 68u);''')
s=sub(s,'        memcpy(fav, r->fav, sizeof fav);','''    {
        memcpy(fav, r->fav, sizeof r->fav);
        memset(fav + 16, 0xff, sizeof r->extra);
        if (r->crc30 == st_crc32(&r->fmagic, 68u))
            memcpy(fav + 16, r->extra, sizeof r->extra);
    }''')
change('project.c','sizeof(side_rec_t) == 80u','sizeof(side_rec_t) == 112u')
a=s.index('UI_SMALL static void browse_engine(')
s=s[:a]+s[s.index('\n}',a)+2:]
i=s.index('\n}',s.index('static void preset_go('))+2
s=s[:i]+'''
/* K2: FAV before ANALOG. K1 loops within FAV. PRESETS still browses all. */
UI_SMALL static uint32_t fav_window(uint32_t cur)
{
    uint32_t b[FAV_N];
    if (fav_at < 0 || cur != (uint32_t)fav_at) return 0;
    return fav_list(b);
}
UI_SMALL static void browse_engine(int32_t steps)
{
    uint32_t i,n,total,cur=preset_pos(&total),b[FAV_N],nf=fav_list(b);
    if (cur < nf) i=NENGINES;
    else for (i=0;i<NENGINES && BROWSE_ENGINES[i]!=TSEL->eng_req;i++) {}
    for(n=0;n<=NENGINES;n++) {
        i=(i+(steps>0?1u:NENGINES))%(NENGINES+1u);
        if(i==NENGINES) {
            if(nf) {preset_go(0);ui_message("FAVORITOS");return;}
        } else if(eng_allowed(trk_index(TSEL),BROWSE_ENGINES[i])) {
            fav_at=-1;
            select_engine(BROWSE_ENGINES[i]);
            return;
        }
    }
}
'''+s[i:]
p.write_text(s)
f=src/'ui_input.c'
a=f.read_text()
i=a.index(';',a.index('cur = preset_pos(&total)'))+1
f.write_text(a[:i]+'\n            {uint32_t nf=fav_window(cur); if(nf) total=nf;}'+a[i:])
change('ui_draw.c','draw_column(1, "ENG", ENGINES[TSEL->eng_req]->name','draw_column(1, "ENG", fav_window(cur) ? "FAV" : ENGINES[TSEL->eng_req]->name')
change('splash.c','"V04 PRESETS"','"V05 FAV30"')
