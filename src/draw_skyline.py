"""Draw a small, original vector cityscape. No image requests at runtime."""
from pathlib import Path
from random import Random
rng=Random(859)
parts=[]
def add(s): parts.append(s)
add("""<svg viewBox="0 0 680 252" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">
<defs>
<linearGradient id="fog"><stop stop-color="#eaf3ff"/><stop offset=".33" stop-color="#eaf3ff" stop-opacity=".94"/><stop offset=".59" stop-color="#eaf3ff" stop-opacity="0"/></linearGradient>
<linearGradient id="glass" x2="0.4" y2="1"><stop stop-color="#335d87"/><stop offset="1" stop-color="#80acc8"/></linearGradient>
<linearGradient id="lights" x2="1" y2=".2"><stop stop-color="#b8d4ef"/><stop offset="1" stop-color="#83b1df"/></linearGradient>
<linearGradient id="walls" x2="1" y2=".15"><stop stop-color="#f4ebdc"/><stop offset="1" stop-color="#fffdf5"/></linearGradient>
</defs>
<circle cx="432" cy="91" r="50" fill="#ffe2a5"/>
<g fill="#fff" opacity=".68">
<path d="M211 99h99q-4-12-21-10-10-25-37-8-17-1-20 12-16-1-21 6"/>
<path d="M560 51h109q-5-8-19-7-15-21-36-7-22-3-26 8-16-1-28 6"/>
<path d="M371 68h66q-18-16-32-8-13-1-18 5z"/></g>
<path fill="#b4cfeb" d="M150 185L227 150l25 5 46-26 35 20 65-44 36 27 27-15 69 18 83-35 34 8 33-20v156H150Z"/>
<path fill="#f4faff" d="M366 127l32-22 36 27-32-16-6 7-8-2-14 8 10-12zM263 150l35-21 21 13-19-6-13 8 5-8zM631 116l49-28v7l-18 6-4 8-7-3z"/>
<path fill="#96b8e0" d="M204 187l81-29 36 4 47-22 19 5 50-23 45 34 57-8 43 13 98-36v114H204Z"/>
<g fill="none" stroke-linecap="round" stroke="#5478a1" stroke-width="1.65"><path d="M283 66q6-3 10 2 3-7 10-7m8-14q4-2 7 2 2-5 7-5m63-11q4-1 7 3 3-5 8-4"/></g>""")
for i in range(20):
    x=184+26*i
    h=rng.randrange(38,99)
    w=rng.randrange(23,45)
    y=246-h
    add(f'<path fill="{rng.choice(["#8eafce","#87a9c9","#bad2e4"])}" d="M{x} 252V{y}h{w}v{h+6}Z"/>')
    for z in range(3):
        add(f'<path fill="#e7f2fc" opacity=".45" d="M{x+3+z*6} {y+3}h3v{h}h-3Z"/>')
# Steel tower echoes Tashkent's skyline.
add("""<g transform="translate(349 30)">
<path d="M-1 1H1l2.8 87h-7.6z" fill="#45668c"/>
<path d="M0 0v47" stroke="#ec8254" stroke-dasharray="6 5" stroke-width="2"/>
<g fill="#e6edf2" stroke="#6586a5" stroke-width="1"><path d="M-5 49H5l-1.5 7h-7zM-8 62H8l-2 5H-6zM-13 80H13l-3 11H-10Z"/></g>
<path d="M-13 83h26M-10 87h20" stroke="#45678a" stroke-width="2.5"/>
<path d="M-4 92h8l1 109H-5z" fill="#7c97b0"/>
<path d="M-3 92h2v109h-3z" fill="#e5f0fc"/>
<path d="M-5 92l-29 103M6 92l27 103" stroke="#6687a5" stroke-width="3"/>
<path d="M-6 102l-11 72 14-40-23 59M6 102l11 72-14-40 23 59" fill="none" stroke="#eef6ff" stroke-width="1.5"/></g>""")
def face(x,y,w,h,slope,levels,bays,front=True):
    add(f'<g transform="matrix(1 {slope} 0 1 {x} {y})">')
    def rect(x,y,w,h,fill):
        add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>')
    base='url(#walls)' if front else '#adc5db'
    bw=w/bays
    bh=h/levels
    rect(0,0,w,h,base)
    rect(0,3,w,3,'#93a7b8')
    for j in range(bays):
        left=j*bw
        terrace=(j%3==0 if front else j%2==1)
        accent=(j%3==1)
        if accent: rect(left+1,5,bw-2,h,'#db8750' if front else '#ac5d40')
        if terrace:rect(left+1,5,bw-2,h,'#bc8968' if front else '#6988aa')
        for i in range(levels):
            top=bh*i+7
            ox=left+bw*.16
            ww=bw*.68
            wh=bh*.68
            rect(ox-.9,top-1,ww+1.8,wh+2,'#325476')
            rect(ox,top,ww,wh,'url(#glass)' if front else '#30547e')
            if rng.random()<.32:
                rect(ox+.4,top+1,ww*.37,wh-1,'#efbe8f' if front else '#6c8baa')
            rect(ox+.48*ww,top,1,wh,'#bdcede')
            if terrace:
                rect(left+1,top+wh-4,bw-2,5,'#7b9fb3')
                rect(left+1,top+wh-5,bw-2,1,'#33506b')
                rect(left,top+wh+1,bw,2.1,'#fffaeb' if front else '#d6e4ed')
                rect(left+1,top+wh+3,bw-2,2,'#466381')
                if rng.random()<.45:
                    add(f'<circle cx="{left+bw-6:.1f}" cy="{top+wh-6:.1f}" r="3" fill="#528668"/>')
    rect(-1,-2,w+2,4,'#fffdf4' if front else '#c6d8e7')
    add('</g>')
def building(x,y,left,right,h,n,a,b):
    add(f'<path d="M{x-left} {y+left*.2}l{left} {-left*.2} {right} {right*.35} -{left} {left*.2}z" fill="#7e9bb8"/>')
    face(x-left,y+left*.2,left,h,-.2,n,a,True)
    face(x,y,right,h,.35,n,b,False)
building(654,81,107,60,182,8,4,3)
building(526,28,99,82,229,9,4,3)
building(454,128,69,52,144,6,3,2)
building(583,101,74,61,174,6,3,2)
add('<path fill="#64878a" d="M220 250l48-21 34 1 15-10 29 7 55-8 44 19 28-12 65 17 142-23v32H220Z"/>')
for x in [273,300,328,366,389,420,480,512,550,600,629,665,680]:
    y=rng.randrange(206,241)
    add(f'<g transform="translate({x} {y})"><path d="M-2 51V-8H2V51" fill="#29506b"/>')
    if x in [366,420,512,629]:
        add('<ellipse rx="9" ry="37" fill="#295f5e"/><ellipse rx="5" ry="29" cx="-3" cy="-6" fill="#43846b"/>')
    else:
        add('<circle cx="3" r="18" fill="#275e60"/><circle cx="-5" cy="-7" r="17" fill="#4d906e"/><circle cy="-13" cx="-10" r="10" fill="#86b575"/>')
    add('</g>')
add("""<path fill="#265b61" d="M244 252q89-17 171-5 62-18 112-1 18-12 45-4 60-13 108-2v12Z"/>
<path fill="url(#fog)" d="M0 0h680v252H0z"/></svg>""")
Path(__file__).with_name("skyline.svg").write_text("".join(parts),encoding="utf-8")
