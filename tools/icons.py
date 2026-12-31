from pathlib import Path
import math,zlib,json
data={f.stem:f.read_bytes() for f in Path("build/icons").glob('*.mask')}
data['glow']=bytes(round(255*max(0,1-((x-47.5)**2+(y-47.5)**2)/48**2)**3) for y in range(96) for x in range(96))
assert all(len(p)==9216 for p in data.values())
Path('Deck/PortalLab/assets/ui.dat').write_bytes(zlib.compress(b''.join(data.values()),9))
Path('Deck/PortalLab/assets/ui.json').write_text(json.dumps(list(data)))
print(len(data),'vector controls')
