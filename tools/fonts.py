"""Static text glyphs for the SDL2 front end, built with the two OFL faces."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import zlib,json
src=Path('tools/fonts')
chars=''.join(chr(i) for i in range(32,127))+'’·…–—×‹›→↓↑•“”'
width=2048
canvas=Image.new('L',(width,2048));draw=ImageDraw.Draw(canvas)
x=y=maxh=0;atlas={}
for sz in (13,14,15,16,17,18,19,20,21,22,23,24,26,28,30,32,36,38,40,44,48,54):
    face='manrope' if sz<22 else 'spacegrotesk'
    f=ImageFont.truetype(str(src/(face+'.ttf')),sz)
    f.set_variation_by_axes([700 if sz>=22 else 780 if sz in [13,17,19,21] else 590])
    atlas[sz]={}
    for letter in chars:
        l,t,r,b=f.getbbox(letter,anchor='ls');w=r-l;h=b-t
        if x+w+3>=width:x=0;y+=maxh+3;maxh=0
        draw.text((x-l,y-t),letter,font=f,anchor='ls',fill=255)
        atlas[sz][letter]=(x,y,w,h,l,t,round(f.getlength(letter)*64))
        maxh=max(h,maxh);x+=w+3
height=y+maxh+1
assert height<2048
Path('Deck/PortalLab/assets/type.dat').write_bytes(zlib.compress(canvas.crop((0,0,width,height)).tobytes(),9))
Path('Deck/PortalLab/assets/type.json').write_text(json.dumps([width,height,atlas],separators=(',',':')))
print('Font atlas',width,height)
