"""Draws the profile banner: python3 build.py [path to personal-site]

Takes the 1844 map, the whale plates and the migration tracks from the site and
writes whales-light.svg and whales-dark.svg. One loop is one year. Needs Pillow.
"""
import base64, io, json, math, re, sys
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps

HERE = Path(__file__).parent
SITE = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'personal-site'
SRC = (SITE / 'index.html').read_text()

# the part of the sheet on show (map pixels, 6012 x 3200), drawn W wide
X0, Y0, CW, CH = 480, 30, 5200, 2790
W = 1200; K = W / CW; H = round(CH * K)
SECONDS, N, START = 60, 146, 128        # loop length, keyframes, opening day (early May)
GROW = 1.75
SERIF = "Georgia,'Times New Roman',serif"

THEMES = {
    'light': dict(paper='#e4effa', ink='#22324a', route='#22324a', pin='#a8432a', pinedge='#5e2414'),
    'dark':  dict(paper='#0d1a2b', ink='#d5e3f3', route='#a9c3e0', pin='#e0735a', pinedge='#f0b3a3'),
}
rgb = lambda h: tuple(int(h[i:i+2], 16) for i in (1, 3, 5))

# --- projection and tracks, straight from the site ---
CX, CY = (json.loads(re.search(rf'const {c} = (\[.*?\]);', SRC).group(1)) for c in ('CX', 'CY'))
def P(lon, lat):
    u, v = (lon + 140) / 30, (lat - 45) / 30
    f = [1, u, v, u*u, u*v, v*v, u**3, u*u*v, u*v*v, v**3]
    x = sum(a*b for a, b in zip(f, CX)) + 2940; y = sum(a*b for a, b in zip(f, CY)) - 68
    return (x - X0) * K, (y - Y0) * K

block = SRC[SRC.index('const WHALES = ['):SRC.index('const SF =')]
WHALES = []
for m in re.finditer(r"\{ id:'([\w-]+)', name:'([^']+)'(.*?)track:\[(.*?)\]\]", block, re.S):
    wid, name, attrs, tr = m.groups()
    track = [(int(a), float(b), float(c)) for a, b, c in re.findall(r'\[(\d+),(-?[\d.]+),(-?[\d.]+),', tr)]
    img = re.search(r"img:'([^']+)'", attrs)
    w, h = map(int, re.search(r'w:(\d+), h:(\d+)', attrs).groups())
    WHALES.append(dict(id=wid, name=name, img=img and img.group(1), w=w*K*GROW, h=h*K*GROW, track=track))
SHOW = {'beluga', 'gray', 'hump-hi', 'hump-al', 'sperm', 'orca', 'blue', 'squid'}
WHALES = [w for w in WHALES if w['id'] in SHOW]
assert len(WHALES) == len(SHOW)

def at(track, day):
    n = len(track); i = n - 1
    for j, t in enumerate(track):
        if t[0] <= day: i = j
    a, b, p0, p3 = track[i], track[(i+1) % n], track[i-1], track[(i+2) % n]
    t1 = b[0] + (365 if i + 1 >= n else 0); dd = day + 365 if day < a[0] else day
    u = (dd - a[0]) / (t1 - a[0])
    cr = lambda c: .5*(2*a[c] + (b[c]-p0[c])*u + (2*p0[c]-5*a[c]+4*b[c]-p3[c])*u*u + (3*a[c]-p0[c]-3*b[c]+p3[c])*u**3)
    return cr(1), cr(2)

def smooth(v, r):
    ks = [math.exp(-(i/r)**2) for i in range(-2*r, 2*r+1)]; s = sum(ks)
    return [sum(k*v[(j+i-2*r) % N] for i, k in enumerate(ks))/s for j in range(N)]

DAYS = [365*j/N for j in range(N)]
for w in WHALES: w.update(tall=[w['h']]*N, wide=[w['w']]*N)
for step in range(2):                   # the second pass knows how tall each tilted whale stands
    frames = [[] for _ in WHALES]
    for j0, d in enumerate(DAYS):
        pos = [list(P(*at(w['track'], d))) for w in WHALES]
        for _ in range(12):                 # nudge apart whales that would overlap
            for i, a in enumerate(WHALES):
                for j in range(i+1, len(WHALES)):
                    b = WHALES[j]; dx = pos[j][0]-pos[i][0]; dy = pos[j][1]-pos[i][1]
                    ny = (a['tall'][j0]+b['tall'][j0])/2*.9 + 24
                    if abs(dx) < (a['wide'][j0]+b['wide'][j0])/2 and abs(dy) < ny:
                        p = (ny-abs(dy))/2*(1 if dy >= 0 else -1)
                        pos[i][1] -= p; pos[j][1] += p
        px, py = P(-122.42, 37.77)          # and keep them off the SF pin, on the sea side
        for w, p in zip(WHALES, pos):
            if abs(p[1]-py) < w['h']/2 + 34: p[0] = min(p[0], px - w['w']/2 - 18) if p[0] < px + 60 else p[0]
        for w, p, f in zip(WHALES, pos, frames):
            f.append((min(max(p[0], w['w']/2+16), W-w['w']/2-16), min(max(p[1], w['tall'][j0]/2+14), H-w['tall'][j0]/2-(38 if w['img'] else 48))))

    for w, f in zip(WHALES, frames):
        xs, ys = smooth([p[0] for p in f], 2), smooth([p[1] for p in f], 2)
        # nose along the way it's swimming, leaning 22 degrees at most (a whale on end looks wrong); eased back to level when it's staying put
        vx = smooth([xs[(j+1) % N]-xs[j-1] for j in range(N)], 1)
        vy = smooth([ys[(j+1) % N]-ys[j-1] for j in range(N)], 1)
        cur = 1
        for lap in range(2):                # second lap settles the starting direction
            flips, tilts = [], []
            for dx, dy in zip(vx, vy):
                if abs(dx) > .8: cur = 1 if dx > 0 else -1
                still = min(1, math.hypot(dx, dy)/5)
                t = math.degrees(math.atan2(cur*dy, max(cur*dx, .001)))
                flips.append(cur); tilts.append(max(-22, min(22, t))*still)
        box = lambda p, q: smooth([p*abs(math.cos(math.radians(t))) + q*abs(math.sin(math.radians(t))) for t in tilts], 1)
        w.update(xs=xs, ys=ys, flips=flips, tilts=tilts, tall=box(w['h'], w['w']), wide=box(w['w'], w['h']))

sperm = next(w for w in WHALES if w['id'] == 'sperm'); squid = next(w for w in WHALES if w['id'] == 'squid')
def km(d):
    (o, a), (p, b) = at(sperm['track'], d), at(squid['track'], d); r = math.radians
    return 6371*math.acos(min(1, math.sin(r(a))*math.sin(r(b)) + math.cos(r(a))*math.cos(r(b))*math.cos(r(o-p))))
near = [km(d) <= 700 for d in DAYS]

# --- pictures ---
def uri(im, fmt, **kw):
    b = io.BytesIO(); im.save(b, fmt, **kw)
    return f'data:image/{fmt.lower()};base64,' + base64.b64encode(b.getvalue()).decode()

def sheet(theme):
    im = Image.open(SITE / 'images/greenhow-1844.jpg').convert('RGB'); s = im.width/6012
    im = im.crop([round(v*s) for v in (X0, Y0, X0+CW, Y0+CH)]).resize((1900, round(1900*CH/CW)), Image.LANCZOS)
    if theme == 'dark':                 # same engraving, printed in pale ink on deep water
        g = im.convert('L'); hi = sorted(g.resize((200, 107)).tobytes())[200*107*6//10]     # open water
        g = g.point(lambda v: max(0, min(255, round((v-90)/(hi-90)*255))))
        im = ImageOps.colorize(g, '#a9c3e0', '#0d1a2b', mid='#4a6485', midpoint=130)
    return uri(im, 'WEBP', quality=62, method=6)

def plate(w, theme):
    im = Image.open(SITE / w['img']).convert('RGBA'); px = round(w['w']*2.4)
    im = im.resize((px, round(px*im.height/im.width)), Image.LANCZOS)
    a = im.getchannel('A'); c = im.convert('RGB'); g = c.convert('L').convert('RGB')
    c = Image.blend(g, c, .4)
    sl, ic = (.62, (104, 99, 84)) if w['id'] == 'beluga' else (.79, (28, 36, 51)) if theme == 'light' else (.72, (72, 85, 104))
    c = Image.merge('RGB', [ch.point(lambda v, k=k: min(255, int(v*sl+k))) for ch, k in zip(c.split(), ic)])
    m = 4; big = Image.new('L', (im.width+2*m, im.height+2*m)); big.paste(a, (m, m))
    edge = big.filter(ImageFilter.MaxFilter(5)).point(lambda v: int(v*(.5 if theme == 'light' else .75)))
    out = Image.new('RGBA', big.size, rgb('#22324a' if theme == 'light' else '#d5e3f3') + (0,)); out.putalpha(edge)
    top = Image.new('RGBA', big.size); top.paste(c, (m, m)); top.putalpha(big)
    return uri(Image.alpha_composite(out, top), 'WEBP', quality=80, method=6)

glyph = re.search(r'<g id="sp-squid".*?>(.*?)</g>\s*</defs>', SRC, re.S).group(1)
rose = re.search(r'<path d="(M0\.00 -8\.50[^"]+)"', SRC).group(1)

# --- drawing ---
def frames_css(name, prop, vals):
    out = []
    for j in range(N+1):
        if 0 < j < N and vals[j-1] == vals[j] == vals[(j+1) % N]: continue
        out.append(f'{100*j/N:.2f}%{{{prop}:{vals[j % N]}}}')
    return f'@keyframes {name}{{{"".join(out)}}}'

def draw(theme):
    t = THEMES[theme]; j0 = round(START/365*N) % N
    css, body, labels, routes = [], [], [], []
    for w in WHALES:
        i = w['id'].replace('-', '')
        mv = [f'translate({x:.1f}px,{y:.1f}px)' for x, y in zip(w['xs'], w['ys'])]
        rt = [f'rotate({r:.1f}deg)' for r in w['tilts']]
        fl = [f'scaleX({f})' for f in w['flips']]
        rule = lambda c, vals: css.append(frames_css(c, 'transform', vals) + f'.{c}{{transform:{vals[j0]};animation-name:{c}}}')
        rule('m'+i, mv); rule('r'+i, rt); rule('f'+i, fl)
        if w['img']:
            m = 4/2.4
            art = f'<image href="{plate(w, theme)}" x="{-w["w"]/2-m:.1f}" y="{-w["h"]/2-m:.1f}" width="{w["w"]+2*m:.1f}" height="{w["h"]+2*m:.1f}"/>'
            lab = f'<g class="a l{i}"><text class="lab">{w["name"]}</text></g>'
            rule('l'+i, [f'translate(0,{h/2+14:.1f}px)' for h in w['tall']])
            pts = [P(*at(w['track'], 365*q/240)) for q in range(240)]
            routes.append('M' + 'L'.join(f'{x:.0f} {y:.0f}' for x, y in pts) + 'Z')
            cls = ''
        else:
            art = f'<g stroke-linejoin="round" stroke-linecap="round" transform="scale({w["w"]/120:.3f}) translate(-60 -30)">{glyph}</g>'
            lab = '<text class="lab" x="-26" y="27" style="text-anchor:start">rematch<tspan x="-26" dy="1.2em">sperm whale wins 99%</tspan></text>'
            op = ['1' if n else '0' for n in near]
            css.append(frames_css('seen', 'opacity', op) + f'.seen{{opacity:{op[j0]};animation-name:seen}}')
            cls = ' seen'
        body.append(f'<g class="a m{i}"><g class="{("a"+cls) if cls else "s"}"><g class="a r{i}"><g class="a f{i}">{art}</g></g></g></g>')
        labels.append(f'<g class="a m{i}"><g class="{("a"+cls) if cls else "s"}">{lab}</g></g>')

    sx, sy = P(-122.42, 37.77)
    rx, ry, rw = 67, H-58, 270       # the month ruler
    css.append(f'@keyframes year{{0%{{transform:translate(0,0)}}100%{{transform:translate({rw}px,0)}}}}.year{{transform:translate({rw*START/365:.1f}px,0);animation-name:year}}')
    ticks = ''.join(f'M{rx+rw*k/12:.1f} {ry-5}v10' for k in range(13))
    months = ''.join(f'<text class="mo" x="{rx+rw*(k+.5)/12:.1f}" y="{ry+22}">{c}</text>' for k, c in enumerate('jfmamjjasond'))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">Neena Naikar, cs @ purdue, coinbase</title>
<desc id="d">An 1844 map of the North Pacific with whales swimming a year of their migrations.</desc>
<style>
.a{{animation:{SECONDS}s linear {-SECONDS*START/365:.2f}s infinite}}
text{{font-family:{SERIF};fill:{t['ink']};paint-order:stroke;stroke:{t['paper']};stroke-linejoin:round}}
.lab{{font-size:15px;font-style:italic;text-anchor:middle;stroke-width:4px}}
.mo{{font-size:12px;font-style:italic;text-anchor:middle;stroke-width:3px}}
{"".join(css)}
@media (prefers-reduced-motion:reduce){{.a{{animation:none}}}}
</style>
<rect width="{W}" height="{H}" fill="{t['paper']}"/>
<image href="{sheet(theme)}" width="{W}" height="{H}" preserveAspectRatio="none"/>
<path d="{''.join(routes)}" fill="none" stroke="{t['route']}" stroke-width="1.5" stroke-dasharray=".1 5" stroke-linecap="round" opacity=".5"/>
<g transform="translate({sx:.0f} {sy:.0f}) scale(1.35)"><circle r="11" fill="{t['paper']}" stroke="{t['pinedge']}" stroke-width=".8"/><path d="{rose}" fill="{t['pin']}" stroke="{t['pinedge']}" stroke-width=".5" stroke-linejoin="round"/></g>
<text x="{sx+20:.0f}" y="{sy+6:.0f}" font-size="17" font-weight="bold" stroke-width="4">SF</text>
{''.join(body)}{''.join(labels)}
<text x="64" y="{H/2-8:.0f}" font-size="60" stroke-width="8">Neena Naikar</text>
<text x="67" y="{H/2+30:.0f}" font-size="26" font-style="italic" stroke-width="6">cs @ purdue, coinbase</text>
<path d="M{rx} {ry}h{rw}{ticks}" fill="none" stroke="{t['ink']}" stroke-width="1.2"/>{months}
<circle class="a year" cx="{rx}" cy="{ry}" r="7" fill="{t['paper']}" stroke="{t['ink']}" stroke-width="2"/>
<g fill="none" stroke="{t['ink']}"><rect x="1.5" y="1.5" width="{W-3}" height="{H-3}" stroke-width="3" opacity=".55"/><rect x="7.5" y="7.5" width="{W-15}" height="{H-15}" opacity=".55"/></g>
</svg>'''

for theme in THEMES:
    out = HERE / f'whales-{theme}.svg'; out.write_text(draw(theme)); print(out.name, out.stat().st_size//1024, 'KB')
