from pathlib import Path
import sys
src=Path(sys.argv[1])/'firmware/src'
p=src/'ui.c'
s=p.read_text()
for old,new in [('GRAND PNO','KAWAI GRAND'),('SOFT PNO','SLOW STR'),('WARM PNO','CELLO SHORT')]:
    assert old in s,old
    s=s.replace(old,new)
p.write_text(s)
p=src/'splash.c'
s=p.read_text()
assert 'V07 RETRO 80' in s
p.write_text(s.replace('V07 RETRO 80','V08 ACOUSTIC'))
