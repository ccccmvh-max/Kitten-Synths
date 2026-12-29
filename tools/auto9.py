from pathlib import Path
src=Path('sloop/firmware/src')
def edit(file,a,b):
 p=src/file
 s=p.read_text()
 assert a in s,a
 p.write_text(s.replace(a,b))
edit('splash.c','V08 ACOUSTIC','V09 AUTODRUM')
edit('felucca.c','#include "ui_studio.c"','#define KITTEN_AUTO_DEVICE 1\n#include "ui_studio.c"')
u='ui_studio.c'
for f in [u,'ui_input.c']:
 edit(f,'(drum_page + 1u) % 3u','(drum_page + 1u) % 4u')
edit(u,'drum_page + s, 0, 2','drum_page + s, 0, 3')
a='UI_SMALL static void drum_screen_draw(void)\n{'
edit(u,a,Path('tools/auto9.h').read_text()+'\n'+a+'''
    if(drum_page==3){
        if(ui.force || ui.msg_t==1 || ui.msg_t==40)ad_draw();
        return;
    }
    ad_arm=0;
''')
edit(u,'        b = k;\n        if ((b == B_OCTDN','''        b = k;
        if(drum_page==3 && (b==B_OCTDN || b==B_OCTUP)){
            ad_go(b==B_OCTDN);return;
        }
        ad_arm=0;
        if ((b == B_OCTDN''')
edit(u,'    if (drum_page == 2u && notes)', '''    if(drum_page==3){
        for(k=0;k<4;k++)if((s=panel_enc(EN_K1+k))){
            ad_k[k]=(uint8_t)clamp(ad_k[k]+s,0,k?100:15);
            ad_arm=0;ui.force=1;
        }
        return;
    }
    if (drum_page == 2u && notes)''')
test=Path('sloop/tests/preview128_test.c')
body=Path('tools/auto9.h').read_text().split('#ifdef KITTEN_AUTO_DEVICE')[0]
test.write_text(test.read_text().replace('int main(void)', '''
#undef TDS
#define TDS (\u0026trk[song.sel])
'''+body+'''
int main(void)''').replace('    return 0;', '''
    song.playing=0;
    for(int t=0;t<2;t++){
      song.sel=t?TRK_DRUM2:TRK_DRUM;
      for(int n=16;n<=128;n*=2){
        TDS->p[P_SLEN]=n;
        for(int st=0;st<16;st++)for(int part=0;part<4;part++){
          ad_k[0]=st;
          ad_make(part);
          assert(TDS->seq_active && dstep_has(TDS->dstep,0));
          for(int k=0;k<n;k++){
            assert(!(dstep_has(TDS->dstep+k,4)&&dstep_has(TDS->dstep+k,5)));
            assert(TDS->micro[k]>=-3 && TDS->micro[k]<=3);
          }
        }
      }
    }
    puts("AUTO DRUM 512 patterns, 2 tracks, 16 styles, 4 sections and 4 lengths PASS");
    return 0;'''))
