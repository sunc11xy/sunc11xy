#!/usr/bin/env python3
"""Generate an animated, original racetrack from a GitHub contribution calendar on a schematic Marina Bay circuit.

Uses only Python's standard library. Run --demo for an explicitly labelled sample.
"""
from __future__ import annotations
import argparse
from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone
from html import escape
import json
import math
import os
from pathlib import Path
import random
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

QUERY = '''query RaceCalendar($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}'''

# Independent schematic of Marina Bay's 19-turn layout from the supplied map.
# Begins at the start/finish straight and advances toward Turn 1.
MAP_POINTS = [
 (1634,428),(1604,156),(1594,133),(1576,124),(1539,119),(1514,105),
 (1490,78),(1475,65),(1455,68),(1448,87),(1438,164),(1442,215),
 (1460,268),(1482,327),(1494,382),(1498,445),(1491,468),(1471,480),
 (1420,485),(1080,460),(1020,451),(967,430),(710,281),(690,277),
 (677,285),(660,306),(581,425),(568,442),(557,446),(540,432),
 (450,344),(427,326),(407,330),(377,352),(186,693),(184,714),
 (196,740),(224,763),(270,790),(291,800),(298,824),(306,882),
 (321,902),(381,946),(402,969),(425,1009),(441,1014),(449,1001),
 (466,905),(503,706),(516,633),(539,568),(572,502),(584,492),
 (599,501),(766,630),(795,645),(829,650),(1281,675),(1294,687),
 (1296,721),(1305,744),(1328,758),(1361,766),(1595,776),
 (1615,767),(1633,747),(1661,704),(1670,680),(1663,639)
]
PIXEL=2
CONTROL=[(34+(x-180)*0.345,69+(y-65)*0.345) for x,y in MAP_POINTS]
PALETTES = {
    'dark': dict(bg='#0d1117', border='#30363d', text='#e6edf3', muted='#9ba6b2',
                 road='#343b45', edge='#68727e', lane='#646d77', rim='#a8afb5',
                 levels=['#3e4650','#785635','#a96b37','#e28b42','#ffbb71'],
                 divider='#30363d', shadow='#12161c'),
    'light': dict(bg='#ffffff', border='#d1d9e0', text='#232831', muted='#626b75',
                  road='#dfe3e8', edge='#767f89', lane='#909aa4', rim='#606974',
                  levels=['#c9ced3','#e0b58b','#c78244','#aa5720','#8b3d0b'],
                  divider='#d1d9e0', shadow='#dfe4e8'),
}


def get_calendar(login: str, token: str, now: datetime) -> list[tuple[date, int]]:
    end = now.date()
    start = end - timedelta(days=364)
    first = datetime.combine(start, time.min, tzinfo=timezone.utc)
    payload = {'query': QUERY, 'variables': {'login': login,
               'from': first.isoformat(), 'to': now.isoformat()}}
    request = Request('https://api.github.com/graphql',
                      data=json.dumps(payload).encode(),
                      headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json',
                               'Accept': 'application/vnd.github+json', 'User-Agent': 'github-grand-prix'})
    try:
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'GitHub GraphQL request failed (HTTP {exc.code}). Check workflow token permissions.') from exc
    except URLError as exc:
        raise RuntimeError('Could not reach GitHub GraphQL API; no images were overwritten.') from exc
    if result.get('errors'):
        raise RuntimeError('GitHub GraphQL returned an error: ' + '; '.join(str(e.get('message', 'unknown')) for e in result['errors']))
    user = result.get('data', {}).get('user')
    if not user:
        raise RuntimeError(f'GitHub user not found: {login}')
    entries = user['contributionsCollection']['contributionCalendar']['weeks']
    counts = {}
    for week in entries:
        for day in week['contributionDays']:
            when = date.fromisoformat(day['date'])
            if start <= when <= end:
                amount = day['contributionCount']
                if type(amount) is not int or amount < 0:
                    raise RuntimeError(f'Invalid contribution count for {when}')
                counts[when] = amount
    missing = [start + timedelta(days=i) for i in range(365) if start + timedelta(days=i) not in counts]
    if missing:
        raise RuntimeError(f'Incomplete calendar: {len(missing)} dates missing. Refusing to invent activity.')
    return sorted(counts.items())


def demo_calendar(end: date) -> list[tuple[date, int]]:
    rng = random.Random(48)
    return [(end - timedelta(days=364-i), rng.choice([0,0,0,0,1,2,3,5,7,10,14])) for i in range(365)]


def level(n: int) -> int:
    return 0 if n == 0 else 1 if n <= 2 else 2 if n <= 5 else 3 if n <= 9 else 4


def circuit():
    """Densified centreline for moving the car along the schematic."""
    out=[]
    for a,b in zip(CONTROL, CONTROL[1:]+CONTROL[:1]):
        n=max(1,math.ceil(math.dist(a,b)/1.2))
        out.extend((a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(n))
    return out+[out[0]]

def pixel_layers(points):
    core={(round(x/PIXEL),round(y/PIXEL)) for x,y in points}
    def expand(r):
        return {(x+dx,y+dy) for x,y in core for dx in range(-r,r+1)
                for dy in range(-r,r+1) if dx*dx+dy*dy<=r*r+1}
    return expand(2),expand(1),core

def pixel_runs(cells,fill):
    rows={}
    for x,y in cells: rows.setdefault(y,[]).append(x)
    out=[]
    for y,xs in sorted(rows.items()):
        xs=sorted(set(xs)); start=last=xs[0]
        for x in xs[1:]+[10**9]:
            if x!=last+1:
                out.append(f'<rect x="{start*PIXEL-PIXEL/2:g}" y="{y*PIXEL-PIXEL/2:g}" width="{(last-start+1)*PIXEL}" height="{PIXEL}" fill="{fill}"/>')
                start=x
            last=x
    return ''.join(out)

def arc_lengths(points):
    lengths = [0.0]
    for a,b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a,b))
    return lengths


def point_at(points, lengths, distance):
    distance %= lengths[-1]
    i = min(bisect_right(lengths, distance)-1, len(points)-2)
    a,b = points[i], points[i+1]
    t = (distance-lengths[i])/(lengths[i+1]-lengths[i])
    dx,dy = b[0]-a[0],b[1]-a[1]
    norm = math.hypot(dx,dy)
    return a[0]+dx*t, a[1]+dy*t, dx/norm, dy/norm


def poly_path(points, close=False):
    return 'M' + ' L'.join(f'{x:.2f},{y:.2f}' for x,y in points) + (' Z' if close else '')


def car():
    """Original papaya-inspired top-down pixel sprite; nose points up."""
    art=[
 '.....BBB.....','...BBYYYBB...','..BOOOOOOOB..','.BOOBBOBBOOB.',
 '.BBB.BOB.BBB.','.....BOB.....','.WWW.BOB.WWW.','WSSW.BOB.WSSW',
 'WSSWBBYBBWSSW','WWWWBOKOBWWWW','....BKKKB....','...BOOOOOB...',
 '..BOYOKOYOB..','..BOOOKOOOB..','..BOOOOOOOB..','...BOOOOOB...',
 '.WWWBOOOBWWW.','WSSWBOOOBWSSW','WSSWBBYBBWSSW','WWWWBBOBBWWWW',
 '...BOOOOOOB..','...BBBBBBBB..']
    palette={'B':'#14171c','O':'#ef7b23','Y':'#ffc267','K':'#232b37','W':'#242832','S':'#535d70'}
    rects=[]; size=1.4
    for y,row in enumerate(art):
        for x,c in enumerate(row):
            if c in palette:
                rects.append(f'<rect x="{(x-6.5)*size:.2f}" y="{(y-11)*size:.2f}" width="{size+.02}" height="{size+.02}" fill="{palette[c]}"/>')
    return '<g transform="rotate(90)" shape-rendering="crispEdges">'+''.join(rects)+'</g>'

def render(login: str, days: list[tuple[date,int]], theme: str, demo: bool) -> str:
    if len(days) != 365:
        raise ValueError('Exactly 365 chronological days required')
    if any(b[0] != a[0]+timedelta(days=1) for a,b in zip(days, days[1:])):
        raise ValueError('Calendar days must be contiguous, chronological dates')
    p = PALETTES[theme]
    login = escape(login)
    points = circuit()
    lengths = arc_lengths(points)
    perimeter = lengths[-1]
    track = poly_path(points, close=True)
    layers = pixel_layers(points)
    total = sum(n for _,n in days)
    active = sum(n>0 for _,n in days)
    recent = sum(n for _,n in days[-7:])
    start, end = days[0][0].isoformat(), days[-1][0].isoformat()
    sx,sy,tx,ty = point_at(points,lengths,0)
    angle = math.degrees(math.atan2(ty,tx))
    relpath = poly_path([(x-sx,y-sy) for x,y in points], close=True)
    step = perimeter/365
    out = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 450" width="900" height="450" role="img" aria-labelledby="title desc">
      <title id="title">{'Sample' if demo else login} contribution circuit</title>
      <desc id="desc">{'DEMO DATA, not real activity. ' if demo else ''}365 chronological daily contribution markers. {total} contributions, {active} active days, {recent} contributions in the last seven days. An orange top-down pixel race car loops around the schematic Marina Bay circuit.</desc>
      <style>.motion{{display:inline}}.still{{display:none}}@media(prefers-reduced-motion:reduce){{.motion{{display:none}}.still{{display:inline}}}}</style>
      <rect x=".5" y=".5" width="899" height="449" rx="12" fill="{p['bg']}" stroke="{p['border']}"/>
      <g font-family="ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace">
      <text x="22" y="29" fill="{p['text']}" font-size="17" font-weight="700" letter-spacing="1.15">SINGAPORE GRAND PRIX</text>
      <text x="22" y="45" fill="{p['muted']}" font-size="10">MARINA BAY · 19-TURN LAYOUT · 365 DAILY ACTIVITY MARKERS</text>
      <g shape-rendering="crispEdges">
        {pixel_runs(layers[0],p['shadow'])}
        {pixel_runs(layers[1],p['edge'])}
        {pixel_runs(layers[2],p['road'])}
      </g>
      <g id="daily-markers">''']
    # One marker per day, evenly spaced by arc length. Its colour is the count bucket.
    for i,(when,n) in enumerate(days):
        x,y,dx,dy = point_at(points,lengths,(i+.5)*step)
        # place the markers alongside the road, not over the car's line
        ox,oy = -dy*7.5, dx*7.5
        color = p['levels'][level(n)]
        # make active days thicker; the day count remains encoded in colour
        radius = 1.2 if n==0 else 1.7
        out.append(f'<rect class="activity-day" x="{x+ox-radius:.2f}" y="{y+oy-radius:.2f}" width="{2*radius:.2f}" height="{2*radius:.2f}" fill="{color}" shape-rendering="crispEdges"><title>{when.isoformat()}: {n} contributions</title></rect>')
    out.append('</g>')
    # Checkerboard start/finish, oriented across the road.
    out.append(f'<g transform="translate({sx:.2f} {sy:.2f}) rotate({angle:.2f})">')
    for row in range(4):
        for col in range(2):
            fill = '#eef0f2' if (row+col)%2==0 else '#292e35'
            out.append(f'<rect x="{-2+col*2}" y="{-4+row*2}" width="2" height="2" fill="{fill}"/>')
    out.append('</g>')
    # Static fallback at the start line plus motion variant (SVG SMIL, no JavaScript).
    out.append(f'<g transform="translate({sx:.2f} {sy:.2f})"><g class="motion"><animateMotion dur="20s" repeatCount="indefinite" rotate="auto" calcMode="paced" path="{relpath}"/>{car()}</g><g class="still" transform="rotate({angle:.2f})">{car()}</g></g>')
    out.append(f'''<path d="M580 70V401" stroke="{p['divider']}" stroke-width="1"/>
      <text x="606" y="74" fill="{p['muted']}" font-size="12" font-weight="700" letter-spacing=".7">{'DEMO TELEMETRY' if demo else 'RACE TELEMETRY'}</text>
      <text x="606" y="109" fill="{p['muted']}" font-size="10" letter-spacing="1">CONTRIBUTIONS</text>
      <text x="606" y="144" fill="{p['text']}" font-size="31" font-weight="700">{total:,}</text>
      <path d="M606 159H870" stroke="{p['divider']}"/>
      <text x="606" y="185" fill="{p['muted']}" font-size="10" letter-spacing="1">ACTIVE DAYS</text>
      <text x="606" y="217" fill="{p['text']}" font-size="26" font-weight="700">{active}<tspan fill="{p['muted']}" font-size="13"> / 365</tspan></text>
      <path d="M606 231H870" stroke="{p['divider']}"/>
      <text x="606" y="258" fill="{p['muted']}" font-size="10" letter-spacing="1">LAST 7 DAYS</text>
      <text x="606" y="290" fill="{p['text']}" font-size="26" font-weight="700">{recent}</text>
      <text x="606" y="323" fill="{p['muted']}" font-size="10">{start} — {end} (UTC)</text>
      <text x="606" y="343" fill="{p['muted']}" font-size="10">{'Illustrative sample — not live data' if demo else '@'+login+' · GitHub calendar'}</text>
      <path d="M22 414H878" stroke="{p['divider']}"/>
      <text x="22" y="436" fill="{p['muted']}" font-size="10">DAILY CONTRIBUTIONS</text>''')
    for i, label in enumerate(['0','1–2','3–5','6–9','10+']):
        x=177+i*53
        out.append(f'<rect x="{x}" y="426" width="10" height="10" rx="2" fill="{p["levels"][i]}"/><text x="{x+15}" y="436" font-size="10" fill="{p["muted"]}">{label}</text>')
    out.append(f'<text x="878" y="436" text-anchor="end" font-size="10" fill="{p["muted"]}">ONE LAP · 20 S</text></g></svg>')
    return '\n'.join(out) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--username', default=os.environ.get('GITHUB_USERNAME', 'sunc11xy'))
    parser.add_argument('--output-dir', default='.')
    parser.add_argument('--demo', action='store_true', help='Generate a labelled sample, never real activity')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    if args.demo:
        days = demo_calendar(now.date())
    else:
        token = os.environ.get('GITHUB_TOKEN')
        if not token:
            parser.error('GITHUB_TOKEN is required for live data; use --demo for an offline test.')
        days = get_calendar(args.username, token, now)
    target = Path(args.output_dir)
    target.mkdir(parents=True, exist_ok=True)
    # Fetch and validate all data first. A failed request cannot overwrite existing images.
    images = {theme: render(args.username,days,theme,args.demo) for theme in PALETTES}
    for theme, markup in images.items():
        path = target/f'racetrack-{theme}.svg'
        temp = path.with_suffix('.tmp')
        temp.write_text(markup, encoding='utf-8')
        temp.replace(path)
        print(f'Wrote {path}')


if __name__ == '__main__':
    main()
