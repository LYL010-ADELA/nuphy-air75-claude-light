"""snap.py NAME  -> read current frame/config into state/snap_NAME_*.bin ; snap.py diff A B"""
import sys, importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('nl',str(Path(__file__).with_name('nuphy_light.py'))); nl=importlib.util.module_from_spec(s); s.loader.exec_module(nl)
D=nl.STATE
if sys.argv[1]=='diff':
    a,b=sys.argv[2],sys.argv[3]
    for k in ('config','frame'):
        A=(D/f'snap_{a}_{k}.bin').read_bytes(); B=(D/f'snap_{b}_{k}.bin').read_bytes()
        d=[(i,A[i],B[i]) for i in range(min(len(A),len(B))) if A[i]!=B[i]]
        print(k, len(A), len(B), 'diff:', ' '.join(f'{i}:{x:02x}->{y:02x}' for i,x,y in d) or 'none')
else:
    h,_=nl.open_device(); F,C=nl.read_current(h); h.close()
    (D/f'snap_{sys.argv[1]}_frame.bin').write_bytes(F); (D/f'snap_{sys.argv[1]}_config.bin').write_bytes(C)
    print('config blocks:'); [print('  ',C[b:b+24].hex(' ')) for b in (14,137)]
    print('config 0..14:', C[:14].hex(' '), '| 251..262:', C[251:].hex(' '))
    print('frame tail 1016..1032:', F[1016:].hex(' '))
