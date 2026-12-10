"""make_icon.py: draws the app's launcher icon as Android vector drawables (an adaptive icon: background, foreground and a one-colour layer for themed icons), in the colours of the README banner.

    python3 -I android/tools/make_icon.py [A|B|C] [--svg DIR]

A is the default: the watch showing the hub's grid of apps, every tile in its app's colour. B: the banner's watch with its list of apps (hub, Counter, Tennis Score). C: the hub tile with the apps around it.
Writes app/src/main/res/drawable/ic_launcher_{background,foreground,monochrome}.xml and mipmap-anydpi-v26/ic_launcher{,_round}.xml; --svg also writes a preview of the whole icon.
Everything is drawn on a 108 x 108 grid; the part that every launcher shape keeps is the middle 66 x 66.
"""
import os
def rr(x,y,w,h,r):
    return (f"M{x+r},{y}H{x+w-r}A{r},{r} 0 0 1 {x+w},{y+r}V{y+h-r}A{r},{r} 0 0 1 {x+w-r},{y+h}H{x+r}A{r},{r} 0 0 1 {x},{y+h-r}V{y+r}A{r},{r} 0 0 1 {x+r},{y}Z")
def circ(cx,cy,r): return f"M{cx-r},{cy}A{r},{r} 0 1 1 {cx+r},{cy}A{r},{r} 0 1 1 {cx-r},{cy}Z"
def line(x1,y1,x2,y2): return f"M{x1},{y1}L{x2},{y2}"
# a shape: (pathData, fill|None, stroke|None, strokeWidth)
def F(d,c): return (d,c,None,0)
def S(d,c,w): return (d,None,c,w)
INDIGO='#0C0A20'; CARD='#261E54'; MINT='#80D3B2'; RIM='#5A5778'; WHITE='#F6F4FF'; LAV='#B8B2E6'
GREEN='#2EA680'; ORANGE='#F08E17'; PURPLE='#8A63D2'; BLUE='#2A72D6'; BALL='#D4E84A'; MARS='#C8532E'
def grid(x,y,s,gap,r,c):   # the hub's 2x2 grid
    q=(s-gap)/2; return [F(rr(x+i*(q+gap),y+j*(q+gap),q,q,r),c) for j in (0,1) for i in (0,1)]
def plus(cx,cy,l,w,c): return [S(line(cx-l,cy,cx+l,cy),c,w),S(line(cx,cy-l,cx,cy+l),c,w)]
def die(cx,cy,c,r=1.5): return [F(circ(cx+dx,cy+dy,r),c) for dx,dy in ((-5,-5),(5,-5),(0,0),(-5,5),(5,5))]

# glyphs, each centred on (cx,cy) and about 2*r wide
def g_plus(cx,cy,r,c=WHITE): return plus(cx,cy,r*.5,r*.26,c)
def g_dice(cx,cy,r,c=WHITE): d=r*.5; return [F(circ(cx+dx*d,cy+dy*d,r*.17),c) for dx,dy in ((-1,-1),(1,-1),(0,0),(-1,1),(1,1))]
def g_ball(cx,cy,r): return [F(circ(cx,cy,r*.62),BALL)]
def g_mars(cx,cy,r): return [F(circ(cx-r*.22,cy+r*.1,r*.3),'#F2C9A8'),F(circ(cx+r*.28,cy-r*.28,r*.2),'#5FD08A'),F(circ(cx+r*.3,cy+r*.34,r*.14),'#F2C9A8')]

# ---- A "Hub screen": the watch showing the hub's app grid, each tile in its app's colour. The watch is kept well inside the safe zone (52 of 108 high), the grid is centred on the screen.
def A():
    W,H=36,52; X=54-W/2; Y=54-H/2
    fg=[F(rr(X,Y,W,H,11),'#000000'), S(rr(X,Y,W,H,11),RIM,2.2)]
    t=13.4; gap=3; x0=54-t-gap/2; y0=54-t-gap/2
    tiles=[(GREEN,g_hub),(ORANGE,g_plus),(PURPLE,g_dice),(BLUE,None)]          # the hub, Counter, Dice, Tennis Score
    spots=[(x0+(k%2)*(t+gap), y0+(k//2)*(t+gap)) for k in range(4)]
    for (c,g),(x,y) in zip(tiles,spots):
        cx,cy=x+t/2,y+t/2
        fg.append(F(rr(x,y,t,t,4.2),c))
        fg+= (g(cx,cy,t/2) if g else [F(circ(cx,cy,4.4),BALL), S(f"M{cx-3.4},{cy-3}Q{cx},{cy} {cx-3.4},{cy+3}",BLUE,.8), S(f"M{cx+3.4},{cy-3}Q{cx},{cy} {cx+3.4},{cy+3}",BLUE,.8)])
    mono=[S(rr(X,Y,W,H,11),'#000000',2.6)]+[F(rr(x,y,t,t,4.2),'#000000') for x,y in spots]
    return fg,mono
# ---- B "Cards": the banner's watch with its list of apps: the hub first, then Counter and Tennis Score
def g_hub(cx,cy,r,c=WHITE):
    q=r*.46; gp=r*.14; return [F(rr(cx-q-gp/2+i*(q+gp),cy-q-gp/2+j*(q+gp),q,q,q*.3),c) for j in (0,1) for i in (0,1)]
def B():
    X,Y,W,H=32,22,44,64
    fg=[F(rr(X,Y,W,H,13),'#000000'), S(rr(X,Y,W,H,13),RIM,2.4)]
    ch=15; gap=2.8; y0=29.5; cols=[(GREEN,g_hub),(ORANGE,g_plus),(BLUE,None)]
    for k,(c,g) in enumerate(cols):
        y=y0+k*(ch+gap); cy=y+ch/2; cx=43.8
        fg+=[F(rr(37,y,34,ch,6),CARD), F(circ(cx,cy,5.2),c)]
        fg+= (g(cx,cy,5.2) if g else [F(circ(cx,cy,3.1),BALL), S(f"M{cx-2.4},{cy-2.1}Q{cx},{cy} {cx-2.4},{cy+2.1}",BLUE,0.55), S(f"M{cx+2.4},{cy-2.1}Q{cx},{cy} {cx+2.4},{cy+2.1}",BLUE,0.55)])
        fg+=[F(rr(51.2,cy-3.6,14.5,2.7,1.35),WHITE), F(rr(51.2,cy+1.1,8.5,2,1),'#8A84B8')]
    mono=[S(rr(X,Y,W,H,13),'#000000',3)]+[S(rr(37,y0+k*(ch+gap),34,ch,6),'#000000',2.2) for k in range(3)]
    return fg,mono
# ---- C "Orbit": the hub tile with the apps around it
def C():
    fg=[F(rr(32,32,44,44,14),GREEN)]
    q=12.2; gp=4; x0=54-q-gp/2
    fg+=[F(rr(x0+i*(q+gp),x0+j*(q+gp),q,q,3.8),WHITE) for j in (0,1) for i in (0,1)]
    sats=[(25,25,ORANGE,g_plus),(83,25,PURPLE,g_dice),(25,83,BLUE,None),(83,83,MARS,g_mars)]
    for cx,cy,c,g in sats:
        fg+=[F(circ(cx,cy,10.6),INDIGO), F(circ(cx,cy,8.4),c)]
        fg+= (g(cx,cy,8.4) if g else [F(circ(cx,cy,5.2),BALL)])
    mono=[S(rr(32,32,44,44,14),'#000000',3)]+[F(rr(x0+i*(q+gp),x0+j*(q+gp),q,q,3.8),'#000000') for j in (0,1) for i in (0,1)]
    mono+=[F(circ(cx,cy,7),'#000000') for cx,cy,_,_ in sats]
    return fg,mono

def svg(shapes, bg=None, size=108, extra=''):
    o=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" width="{size}" height="{size}">{extra}']
    if bg: o.append(bg)
    for d,f,s,w in shapes:
        o.append(f'<path d="{d}" fill="{f or "none"}"'+(f' stroke="{s}" stroke-width="{w}" stroke-linecap="round"' if s else '')+'/>')
    o.append('</svg>'); return '\n'.join(o)
BG_SVG_DEF='<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1A1448"/><stop offset="1" stop-color="#0C0A20"/></linearGradient></defs>'
BG_RECT='<rect width="108" height="108" fill="url(#g)"/>'
def xml_vec(shapes, bg=False, mono=False):
    o=['<vector xmlns:android="http://schemas.android.com/apk/res/android"'+(' xmlns:aapt="http://schemas.android.com/aapt"' if bg else '')+' android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">']
    if bg:
        o.append('    <path android:pathData="M0,0h108v108h-108z"><aapt:attr name="android:fillColor"><gradient android:type="linear" android:startX="0" android:startY="0" android:endX="108" android:endY="108"><item android:offset="0" android:color="#FF1A1448"/><item android:offset="1" android:color="#FF0C0A20"/></gradient></aapt:attr></path>')
    for d,f,s,w in shapes:
        a=f'android:pathData="{d}"'
        if f: a+=f' android:fillColor="#FF{f[1:]}"'
        if s: a+=f' android:strokeColor="#FF{s[1:]}" android:strokeWidth="{w}" android:strokeLineCap="round" android:strokeLineJoin="round"'
        o.append(f'    <path {a}/>')
    o.append('</vector>'); return '\n'.join(o)+'\n'


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('concept', nargs='?', default='A', choices='ABC'); ap.add_argument('--svg')
    a = ap.parse_args()
    fg, mono = {'A': A, 'B': B, 'C': C}[a.concept]()
    res = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'src', 'main', 'res')
    for d in ('drawable', 'mipmap-anydpi-v26'): os.makedirs(os.path.join(res, d), exist_ok=True)
    for name, text in (('ic_launcher_background', xml_vec([], bg=True)), ('ic_launcher_foreground', xml_vec(fg)), ('ic_launcher_monochrome', xml_vec(mono))):
        open(os.path.join(res, 'drawable', name + '.xml'), 'w').write(text)
    adaptive = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
"""
    for name in ('ic_launcher', 'ic_launcher_round'): open(os.path.join(res, 'mipmap-anydpi-v26', name + '.xml'), 'w').write(adaptive)
    if a.svg: open(os.path.join(a.svg, f'icon-{a.concept}.svg'), 'w').write(svg(fg, BG_RECT, extra=BG_SVG_DEF))
