import math, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
S=1024
img=Image.new('RGBA',(S,S),(0,0,0,0))
# rounded background gradient
grad=Image.new('RGBA',(S,S),(0,0,0,0))
px=grad.load()
for y in range(S):
    for x in range(S):
        t=(x*0.35+y*0.65)/(S*1.0)
        # dark navy to vivid blue
        r=int(8+22*t); g=int(32+96*t); b=int(84+150*t)
        px[x,y]=(r,g,b,255)
mask=Image.new('L',(S,S),0); ImageDraw.Draw(mask).rounded_rectangle((28,28,S-28,S-28), radius=220, fill=255)
img=Image.composite(grad, Image.new('RGBA',(S,S),(0,0,0,0)), mask)
# soft glow spots
glow=Image.new('RGBA',(S,S),(0,0,0,0)); gd=ImageDraw.Draw(glow)
gd.ellipse((90,70,540,520), fill=(120,200,255,70)); glow=glow.filter(ImageFilter.GaussianBlur(90))
img=Image.alpha_composite(img, Image.composite(glow, Image.new('RGBA',(S,S),(0,0,0,0)), mask))
glow2=Image.new('RGBA',(S,S),(0,0,0,0)); g2=ImageDraw.Draw(glow2); g2.ellipse((520,520,1010,1010), fill=(0,220,255,65)); glow2=glow2.filter(ImageFilter.GaussianBlur(80))
img=Image.alpha_composite(img, Image.composite(glow2, Image.new('RGBA',(S,S),(0,0,0,0)), mask))
d=ImageDraw.Draw(img)
# subtle circuit traces background
for pts in [((90,840),(250,840),(330,760)), ((720,190),(860,190),(920,250)), ((90,300),(170,300),(230,360))]:
    d.line(pts, fill=(150,220,255,55), width=10, joint='curve')
for cx,cy in [(90,840),(330,760),(720,190),(920,250),(230,360)]:
    d.ellipse((cx-14,cy-14,cx+14,cy+14), fill=(160,230,255,120))
# --- wine glass ---
WHITE=(242,250,255,255); CYAN=(124,231,255,255); DEEP=(18,112,240,255); LIGHT=(176,244,255,255)
cx=430
# bowl outline path
left=[]; right=[]
for i in range(61):
    t=i/60.0
    # from rim y=240 down to bottom y=604, bowl narrows from 150 to 18
    y=240+364*t
    w=154*math.cos(t*math.pi/2)**0.82 + 18
    left.append((cx-w,y)); right.append((cx+w,y))
# fill bowl
poly=left+right[::-1]
d.polygon(poly, fill=(22,74,152,150))
# liquid (lower part of bowl) - smooth gradient masked by bowl shape
liq=[]; lr=[]
for i in range(31):
    t=i/30.0
    y=380+224*t
    w=154*math.cos((0.42+0.58*t)*math.pi/2)**0.82 + 18
    liq.append((cx-w,y)); lr.append((cx+w,y))
lpoly=liq+lr[::-1]
lmask=Image.new('L',(S,S),0); ImageDraw.Draw(lmask).polygon(lpoly, fill=255)
lg=Image.new('RGBA',(S,S),(0,0,0,0)); lp=lg.load()
for y in range(S):
    t=max(0.0,min(1.0,(y-380)/224.0))
    col=(int(34+58*t), int(132+84*t), int(246+9*t), 255)
    for x in range(S):
        lp[x,y]=col
img.paste(lg, (0,0), lmask)
d=ImageDraw.Draw(img)
# liquid top ellipse
d.ellipse((cx-112,368,cx+112,398), fill=(150,238,255,255))
d.ellipse((cx-92,373,cx+92,392), fill=(205,248,255,255))
# bubbles
for (bx,by,br) in [(cx-38,470,15),(cx+28,520,20),(cx+62,440,10),(cx-64,540,9),(cx+4,580,11)]:
    d.ellipse((bx-br,by-br,bx+br,by+br), outline=(220,250,255,230), width=6)
# bowl outline
d.line(left, fill=WHITE, width=20, joint='curve')
d.line(right, fill=WHITE, width=20, joint='curve')
d.arc((cx-154,206,cx+154,274), 0, 180, fill=WHITE, width=20)
# stem + base
d.line((cx,604,cx,776), fill=WHITE, width=20)
d.ellipse((cx-28,596,cx+28,630), fill=WHITE)
d.rounded_rectangle((cx-150,786,cx+150,812), radius=13, fill=WHITE)
d.arc((cx-150,752,cx+150,840), 0, 180, fill=WHITE, width=14)
# sparkles
for (sx,sy,sr) in [(250,330,10),(600,300,7),(320,610,7)]:
    d.line((sx-sr,sy,sx+sr,sy), fill=(210,248,255,240), width=5); d.line((sx,sy-sr,sx,sy+sr), fill=(210,248,255,240), width=5)
# --- AI chip ---
x0,y0,x1,y1=620,470,880,730
# pins
for i in range(4):
    off=48+i*50
    d.rounded_rectangle((x0-34,y0+off-12,x0-2,y0+off+12), radius=6, fill=(160,235,255,255))
    d.rounded_rectangle((x1+2,y0+off-12,x1+34,y0+off+12), radius=6, fill=(160,235,255,255))
    d.rounded_rectangle((x0+off-12,y0-34,x0+off+12,y0-2), radius=6, fill=(160,235,255,255))
    d.rounded_rectangle((x0+off-12,y1+2,x0+off+12,y1+34), radius=6, fill=(160,235,255,255))
# chip body
d.rounded_rectangle((x0,y0,x1,y1), radius=46, fill=(8,28,64,248), outline=(160,235,255,255), width=16)
# inner neural nodes
nx=[(x0+42,y0+92),(x0+42,y0+168),(x0+100,y0+130),(x0+100,y0+206)]
for a in range(len(nx)):
    for b in range(a+1,len(nx)):
        if abs(nx[a][1]-nx[b][1])>40 or abs(nx[a][0]-nx[b][0])>40:
            d.line((nx[a],nx[b]), fill=(96,200,255,180), width=6)
for (x,y) in nx:
    d.ellipse((x-16,y-16,x+16,y+16), fill=(190,248,255,255), outline=(60,170,255,255), width=6)
# AI text on right part of chip
try:
    f=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 94)
except Exception:
    f=ImageFont.load_default()
d.text((x0+126,y0+136),'AI', font=f, fill=(240,252,255,255))
# small circuit connections from glass to chip
d.line((560,470,596,470,620,500), fill=(150,230,255,190), width=10, joint='curve')
# save preview at 512/256
img.save('docs/app_icon.png')
img.resize((256,256), Image.LANCZOS).save('docs/app_icon_256.png')
sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]
img.resize((256,256), Image.LANCZOS).save('docs/app_icon.ico', format='ICO', sizes=sizes)
print('icon done')