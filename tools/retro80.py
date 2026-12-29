"""V06 after fav30.py. Preserve all unaffected BANK slots."""
from pathlib import Path
import sys,re
src=Path(sys.argv[1])/'firmware/src'
def edit(name,old,new):
    p=src/name
    s=p.read_text()
    assert s.count(old)==1,old
    p.write_text(s.replace(old,new))
f=src/'eng_noise.c'
s=f.read_text()
i=s.index('\n',s.index('preset_t NOISE_PRESETS[]'))
j=s.index('\n};',i)
ocean,=[l for l in s[i:j].splitlines() if '{"OCEAN"' in l]
f.write_text(s[:i]+'\n'+ocean+s[j:])
# Keep original OCEAN gain after moving it from local slot 4 to 0.
f=src/'engines.c'
s=f.read_text()
s,n=re.subn(r'(\bpreset_trim\s*\(\s*uint32_t\s+(\w+)\s*,\s*uint32_t\s+(\w+)\s*\)\s*\{)',lambda m:m[1]+'\n    if ('+m[2]+' == ENGI_NOISE) '+m[3]+' = 4;',s)
if n==1: f.write_text(s)
else: edit('ui.c','preset_trim(t->eng_req % NENGINES, pi)', 'preset_trim(t->eng_req % NENGINES, t->eng_req == ENGI_NOISE ? 4u : pi)')
repl=[]
for eng,kind,patches in [
(0,'ANALOG',[
('BASS','ITALO BASS','{0,3,44,0,42,19,17,55},{0,52,36,19},47,1,FX(3,0,0,2),XP(P_TRANS+1,-24)'),
('BASS','NIGHT DRIVE','{1,8,56,0,59,13,12,43},{2,78,87,27},14,1,FX(0,7,0,3),XP(P_TRANS+1,-24,P_GLIDE+1,23,P_GLMODE+1,1)'),
('STAB','ARENA BRASS','{0,13,63,0,49,12,12,58},{8,64,80,31},48,0,FX(0,21,6,26)'),
('PAD','VHS STRINGS','{0,21,61,0,57,4,0,42},{65,97,103,84},12,0,FX(0,48,8,43),XP(P_LRATE+1,24,P_LD_PIT+1,1)'),
('PAD','MIAMI SUN','{4,9,47,0,72,8,0,38},{32,79,91,67},-19,0,FX(0,36,22,44),XP(P_LRATE+1,29,P_LD_SHP+1,34)'),
('LEAD','LASER SOLO','{0,7,51,0,67,26,17,64},{1,51,95,34},41,1,FX(4,10,37,21),XP(P_GLIDE+1,31,P_GLMODE+1,1)'),
('KEYS','POLY CHORD','{1,11,52,0,64,12,0,58},{4,62,54,38},25,0,FX(0,35,10,21)')]),
(1,'DIGITAL',[
('KEYS','TINE 86','{4,1,1,14,68,31,0,0},{0,83,27,51},0,0,FX(0,39,9,27),XP(P_LD_AMP+1,12,P_LRATE+1,76)'),
('PLUCK','CRYSTAL ARP','{4,2,1,12,43,17,0,0},{0,53,0,31},0,0,FX(0,16,30,25)'),
('LEAD','FM SUNRISE','{4,1,2,3,39,27,7,0},{7,74,96,39},0,1,FX(0,22,24,29),XP(P_LRATE+1,75,P_LD_PIT+1,1,P_GLIDE+1,14)')])]:
    f=src/('eng_'+kind.lower()+'.c')
    a=f.read_text()
    i=a.index('\n};',a.index('preset_t '+kind+'_PRESETS[]'))
    for cat,name,params in patches:
        repl.append('    {BK_%s, %d, "%s"},'%(cat,eng,name))
    f.write_text(a[:i].rstrip().rstrip(',')+',\n'+''.join('    {"%s",%s},\n'%(name,params) for _,name,params in patches)+a[i:])
f=src/'ui.c'
s=f.read_text()
it=iter(repl)
s,n=re.subn(r'\{BK_\w+, ENGI_NOISE, "(?!OCEAN")[^"]+"\}',lambda m:next(it).strip()[:-1],s)
assert n==10
f.write_text(s)
# Tag new favourites on disk to distinguish them from old noise IDs.
edit('ui.c','UI_SMALL static void side_fill(','''static int retro_slot(uint32_t id)
{
    if (id >= NBANK) return 0;
    if (!bank_ready) bank_resolve();
    uint32_t e=BANK[id].e;
    return (e==0 || e==1) && bank_pi[id]+(e==0?7u:3u)>=ENGINES[e]->npresets;
}
UI_SMALL static void side_fill(''')
edit('ui.c','memcpy(r->fav, fav, sizeof r->fav);','''for (uint32_t i=0;i<FAV_N;i++) {
        uint16_t k=fav[i];
        if (retro_slot(k)) k |= 0x4000u;
        if(i<16) r->fav[i]=k; else r->extra[i-16]=k;
    }''')
edit('ui.c','    memcpy(r->extra, fav + 16, sizeof r->extra);','')
edit('ui.c','memcpy(fav + 16, r->extra, sizeof r->extra);','''memcpy(fav + 16, r->extra, sizeof r->extra);
        uint32_t n=0;
        for(uint32_t i=0;i<FAV_N;i++) {
            uint16_t k=fav[i];
            if(k==FAV_NONE || retro_slot(k)) continue;
            if((k & 0xff00u)==0x4000u && retro_slot(k & 255u)) k &= 255u;
            fav[n++]=k;
        }
        while(n<FAV_N) fav[n++]=FAV_NONE;''')
edit('splash.c','"V05 FAV30"','"V06 RETRO 80"')
