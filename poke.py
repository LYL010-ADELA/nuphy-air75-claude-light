"""poke.py REL=VAL ...   patch config bytes at block+REL in BOTH blocks, from the live config. Prefix f for absolute frame offset: f1020=0x10"""
import sys, importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('nl',str(Path(__file__).with_name('nuphy_light.py'))); nl=importlib.util.module_from_spec(s); s.loader.exec_module(nl)
h,_=nl.open_device()
try:
    F,C=nl.read_current(h)
    f=nl.to_write(nl.FRAME_WRITE_HEAD,F); c=nl.to_write(nl.CONFIG_WRITE_HEAD,C)
    for arg in sys.argv[1:]:
        k,v=arg.split('='); v=int(v,0)
        if k.startswith('f'): f[int(k[1:])]=v
        else:
            for b in nl.CONFIG_BLOCKS: c[b+int(k)]=v
    nl.write(h,f,c)
    F2,C2=nl.read_current(h)
finally: h.close()
print('blocks now:'); [print('  ',C2[b:b+24].hex(' ')) for b in nl.CONFIG_BLOCKS]
