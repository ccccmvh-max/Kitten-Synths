from pathlib import Path
import re
p=Path('firmware/src/ui_vis.c')
s=p.read_text().replace('#define VIS_N 12u','#define VIS_N 5u')
s=re.sub(r'static const char \*const VIS_NAME\[VIS_N\] = \{.*?\};','static const char *const VIS_NAME[VIS_N] = {"OSCILLOSCOPE","SPECTRUM","SPECTROGRAM","LISSAJOUS","VU METERS"};',s,flags=re.S)
s=re.sub(r'(?m)^        case (?:5|6|7|8|9|10): vis_\w+\(\); break;\n','',s)
s=s.replace('default: vis_sloop(); break;','default: vis_scope(); break;').replace('"/12"','"/5"').replace('    vis_update();','    vis_style %= VIS_N;\n    vis_update();')
p.write_text(s)
