"""Original ink, bronze and jade animation layers and synthesized foley, 25 fps."""
import math
from pathlib import Path
from math import sin, cos, pi

LAYERS = {1:"bone-lightning",2:"left-palm",3:"scar",4:"bronze-bell",6:"bone",11:"suspended-drop",12:"sword",13:"palm-glow",14:"twin-seal",15:"lightning"}

DEFS = """<defs>
<linearGradient id="bronze"><stop stop-color="#201c19"/><stop offset=".17" stop-color="#997044"/><stop offset=".32" stop-color="#ffd590"/><stop offset=".43" stop-color="#886031"/><stop offset=".72" stop-color="#383029"/><stop offset=".94" stop-color="#17191a"/><stop offset="1" stop-color="#bc9147"/></linearGradient>
<linearGradient id="palm" x2=".8" y2="1"><stop stop-color="#fff2da"/><stop offset=".45" stop-color="#eeb8a3"/><stop offset=".76" stop-color="#b87268"/><stop offset="1" stop-color="#673e44"/></linearGradient>
<linearGradient id="steel" x2="0" y2="1"><stop stop-color="#78b1ce"/><stop offset=".45" stop-color="#f4ffff"/><stop offset=".5" stop-color="#60879c"/><stop offset=".86" stop-color="#173548"/><stop offset="1" stop-color="#dfffff"/></linearGradient>
<radialGradient id="water" cx=".35" cy=".36" r=".67"><stop stop-color="#092b46" stop-opacity=".92"/><stop offset=".58" stop-color="#1c6e88" stop-opacity=".66"/><stop offset=".86" stop-color="#90e7fa"/><stop offset="1" stop-color="#28435c"/></radialGradient>
<radialGradient id="jade"><stop stop-color="#fff0a4"/><stop offset=".34" stop-color="#f14b30"/><stop offset=".8" stop-color="#7b0e1c"/><stop offset="1" stop-color="#ff7950"/></radialGradient>
<radialGradient id="fire"><stop stop-color="#fff7c8"/><stop offset=".22" stop-color="#fe9c42" stop-opacity=".79"/><stop offset="1" stop-color="#ff3213" stop-opacity="0"/></radialGradient>
<radialGradient id="shade"><stop stop-color="#061327" stop-opacity="0"/><stop offset="1" stop-color="#02091c" stop-opacity=".56"/></radialGradient>
</defs>"""

def rect(fill,opacity):
    return f'<rect width="720" height="1280" fill="{fill}" opacity="{opacity}"/>'

def glow(x,y,r):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#fire)"/>'

def bell(t,u):
    angle=10*sin(3*pi*u)*math.exp(-.45*u)
    out=f'<g transform="rotate({angle} 360 180)">'
    out+='''<path d="M360 -100V289" stroke="#16191b" stroke-width="40"/>
    <circle cx="360" cy="282" r="59" fill="none" stroke="url(#bronze)" stroke-width="32"/>
    <path d="M141 806 Q197 702 198 435 Q207 338 360 318 Q513 338 522 435 Q523 702 579 806 Q357 866 141 806Z" fill="url(#bronze)" stroke="#251410" stroke-width="7"/>
    <ellipse cx="360" cy="806" rx="219" ry="46" fill="#100f14" stroke="#ebc783" stroke-width="7"/>
    <path d="M201 430Q360 469 519 430 M194 486Q360 531 526 486 M185 658Q360 698 535 658 M170 714Q360 756 550 714" stroke="#e7c182" stroke-width="7" fill="none"/>
    <circle cx="360" cy="586" r="64" fill="#392713" stroke="#ce954f" stroke-width="9"/>
    <path d="M360 529L378 569 417 586 378 603 360 643 342 603 303 586 342 569Z" fill="#f5bd69"/>'''
    for x in [234,275,445,486]:
        for y in [535,584,633]:
            out+=f'<circle cx="{x}" cy="{y}" r="10" fill="url(#bronze)" stroke="#4b3625" stroke-width="3"/>'
    out+=f'<g transform="rotate({-angle*2} 360 700)"><path d="M360 777V877" stroke="#725439" stroke-width="20"/><circle cx="360" cy="876" r="29" fill="url(#bronze)"/></g></g>'
    phase=(u*3)%1
    return out+f'<ellipse cx="360" cy="795" rx="{220+350*phase}" ry="{46+80*phase}" fill="none" stroke="#ffdb95" stroke-width="5" opacity="{.75*(1-phase)}"/>'

def hand(t,u,close):
    size=1.4+.23*u if close else .82+.17*u
    y=640+(0 if close else 160*(1-u)**3)+sin(13*t)*4
    return f'''<g transform="translate({360+4*sin(t*16)} {y}) scale({size}) rotate(-12) translate(-360 -650)">
    <path d="M211 1400L246 835 Q188 740 193 586 L155 415 Q150 377 189 386 L242 535 L226 284 Q233 245 272 267 L305 504 L319 206 Q351 168 375 212 L372 503 L425 263 Q449 230 478 268 L442 530 Q448 623 472 645 L560 545 C605 506 644 557 610 591 L517 735 Q489 829 426 861 L448 1400Z" fill="url(#palm)" stroke="#3c242e" stroke-width="8" stroke-linejoin="round"/>
    <path d="M247 835Q340 877 426 861L448 1400H211Z M440 532Q442 627 472 645Q389 691 399 790Q365 688 428 629Z" fill="#792f47" opacity=".32"/>
    <path d="M207 592Q306 543 406 602 M462 646Q388 674 402 790 M253 818Q330 847 407 822 M256 391l31 -4 M330 344h33 M420 400l27 6 M179 467l25 -6" stroke="#7c463e" stroke-width="5" fill="none" opacity=".65"/>
    <path d="M284 606 Q259 732 385 711 Q245 771 284 606Z" fill="#882432" stroke="#ffd0af" stroke-width="3"/>
    <path d="M142 1450L167 874L502 901L580 1450Z" fill="#142744" stroke="#081632" stroke-width="8"/>
    <path d="M164 907L509 936M162 932L510 962" stroke="#dbb679" stroke-width="6"/></g>'''

def seal(t,u):
    out=glow(360,580,324+60*sin(t*5))
    out+=f'<g transform="translate(360 {570+18*sin(t*3)}) scale({.65+.35*u}) rotate({8*sin(t*2)})">'
    out+='<circle r="206" fill="url(#jade)" stroke="#ffdd86" stroke-width="9"/><circle r="183" fill="none" stroke="#ffb155" stroke-width="3"/>'
    for n in range(2):
        pts=[]
        for k in range(120):
            a=k*.123+1.6*t
            pts.append(f'{k*.69*cos(a):.1f},{k*.69*sin(a):.1f}')
        out+=f'<polyline transform="translate({n*174-87} 0)" points="{" ".join(pts)}" stroke="#fff4af" fill="none" stroke-width="9" stroke-linecap="round"/>'
    return out+'</g>'

def foreground(ep,i,t,u,shadow=False):
    s=rect('url(#shade)',.88)
    if shadow:
        s+=visitor(t,i==9)
    if ep==1 and i in (0,5):
        x=350+85*sin(t*2)
        s+=glow(x,568,336+35*sin(t*6))
        s+=f'''<g transform="translate({x} {565+25*cos(4*t)}) rotate({-32+24*u})">
        <path d="M-124 -30 Q-198 -112 -209 -32 Q-241 28 -201 43 Q-178 93 -122 25 Q-8 11 122 25 Q189 94 210 36 Q245 -13 203 -40 Q193 -97 124 -30Q10 -10 -124 -30Z" fill="#fff1bd" stroke="#d28136" stroke-width="5"/>
        <path d="M-135 6L-26 4L14 -12L53 2L148 -7" fill="none" stroke="#ec9b38" stroke-width="5"/></g>'''
    if ep==1 and i in (1,2,12):
        s+=hand(t,u,i==2)
    if ep==1 and i==3:
        s+=bell(t,u)
    if ep==1 and i==10:
        s+=f'''<g transform="translate(360 {541+16*sin(t*4)})"><circle r="124" fill="url(#water)" stroke="#f2ffff" stroke-width="4"/>
        <ellipse cx="-57" cy="-64" rx="33" ry="14" transform="rotate(-28 -57 -64)" fill="#fff" opacity=".9"/>
        <path d="M-84 58Q-17 127 74 65" stroke="#c6f6ff" stroke-width="7" fill="none"/></g>'''
    if ep==1 and i==11:
        s+=f'<g transform="rotate(-42 360 640) translate({-395+460*(1-(1-u)**4)} 0)"><path d="M-200 593H790L958 640L790 687H-200Z" fill="url(#steel)" stroke="#adf3ff" stroke-width="4"/></g>'
    if ep==1 and i==12:
        s+=glow(341,615,120+210*u)
    if ep==1 and i==13:
        s+=seal(t,u)
    if i==0 or (ep==1 and i in (5,14)):
        phase=t-.16
        if 0<=phase<.23:
            s+=rect('#cdeeff',.37*(1-phase/.23))
            s+='<path d="M510 0L379 151L415 175L277 352L301 354L227 504" stroke="#ecffff" fill="none" stroke-width="6"/>'
    if ep==1 and i in (0,5,12,13):
        for j in range(34):
            x=(j*353+22*sin(j+t*2))%720
            y=(j*451-180*t)%1280
            s+=f'<circle cx="{x}" cy="{y}" r="{1+j%4}" fill="#ffe8ac" opacity="{.55+.35*sin(t*4+j)}"/>'
    else:
        for depth in range(3):
            strokes=[]
            for j in range(31):
                clock=0 if ep==1 and i in (10,11) else t
                y=(j*181+depth*73+clock*(730+depth*408))%1360-50
                x=(j*497+depth*217-y*.18)%790-20
                strokes.append(f'M{x:.1f} {y:.1f}l{-3-depth*2} {16+depth*10}')
            s+=f'<path stroke="#c4eaff" stroke-width="{depth+1}" fill="none" opacity="{.27-depth*.04}" d="{" ".join(strokes)}"/>'
    return s

def frames_svg(folder,ep,i,count,w,h,shadow=False):
    for n in range(count):
        body=foreground(ep,i,n/25,n/count,shadow)
        (Path(folder)/f'{n:04}.svg').write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 720 1280">{DEFS}{body}</svg>')

def foley(ep,i,count):
    import numpy as np
    import wave
    t=np.arange(1920*count)/48000
    rng=np.random.default_rng(ep*400+i)
    noise=rng.standard_normal(len(t))
    audio=noise*.002
    def strike(start,hz,level,decay):
        x=np.maximum(0,t-start)
        audio[:] += level*np.sin(x*2*pi*hz)*np.exp(-x*decay)*np.minimum(1,x*200)
    if i==0:
        strike(.16,57,.12,3)
        strike(.16,74,.07,4)
    if ep==1 and i==3:
        for k in range(3):
            for freq,gain in ((191,.073),(383,.031),(526,.017),(886,.013)):
                strike(k*count/75+.04,freq,gain,2.7)
    if ep==1 and i==6:
        for x in [.24,.87]:
            strike(x,89,.085,16)
    if ep==1 and i in (10,11,12,13):
        strike(.08,1180 if i==11 else 610,.036,4)
        strike(.08,1767 if i==11 else 922,.019,4)
    audio*=np.minimum(1,(count/25-t)*10)
    with wave.open('effects.wav','wb') as f:
        f.setparams((1,2,48000,0,'NONE','NONE'))
        f.writeframes((audio*32767).astype('<i2').tobytes())

def visitor(t,close):
    """A backlit visitor in white robes, hair and ties moving independently."""
    swing=19*sin(4*t)+9*sin(7*t)
    scale=1.22 if close else 1
    return f'''<g transform="translate(360 460) scale({scale}) translate(-360 -460)">
    <path d="M350 196Q236 209 269 384Q263 510 {86+swing} 742Q198 708 304 510L495 1005Q641 697 468 431Q475 189 350 196Z" fill="#071424"/>
    <path d="M384 282 Q538 {310+swing} 585 554 T800 {760+swing}" fill="none" stroke="#142539" stroke-width="22"/>
    <path d="M352 214Q482 198 {544+swing} 394T760 {612+swing}" fill="none" stroke="#081729" stroke-width="6"/>
    <path d="M317 406L313 521 371 658 425 510 401 382Z" fill="#0b2032"/>
    <path d="M296 478L114 589 4 801 -80 1470H826L642 698 583 562 414 470 360 631Z" fill="#8dabad" stroke="#12293a" stroke-width="5"/>
    <path d="M154 584L299 485 335 589 176 786 94 1155 94 804Z M420 490L576 572 640 721 583 681 625 967 530 830Z" fill="#d0dbcf"/>
    <path d="M156 617L71 732 178 655 76 1128 248 749 209 1383 100 1402 107 822Z M538 630L665 836 571 730 652 1113 491 784Z" fill="#47667b"/>
    <path d="M276 458L375 646 333 720 187 547Z" fill="#173549" stroke="#e2bd77" stroke-width="6"/>
    <path d="M452 469L195 994 289 955 539 528Z" fill="#112c40" stroke="#d9bb76" stroke-width="6"/>
    <path d="M458 490L246 930M287 518L344 634" stroke="#6b8895" stroke-width="7"/>
    <path d="M180 895L550 930 551 1034 161 989Z" fill="#102438" stroke="#c7ad76" stroke-width="5"/>
    <path d="M355 910L399 964 349 1012 301 953Z" fill="url(#bronze)"/>
    <path d="M294 272L280 370 302 431 342 470 391 427 435 330 394 256Z" fill="#172534" stroke="#a18a6c" stroke-width="4"/>
    <path d="M281 370L304 350 320 369 301 393 339 396 333 418 313 419 348 462 307 436Z" fill="#624f4d"/>
    <path d="M273 382L268 278 Q287 170 382 201Q481 225 455 350L421 510 437 695 384 536 407 355 389 268 346 351 368 255 306 344 322 294Z" fill="#071426"/>
    <path d="M276 350L269 301Q271 215 354 207M379 213Q465 241 455 332" stroke="#91acba" stroke-width="4" fill="none"/>
    <path d="M311 215L297 123 344 162 365 87 392 159 435 130 404 222Z" fill="url(#steel)" stroke="#edcb88" stroke-width="4"/>
    <path d="M344 184L365 155 385 184 364 210Z" fill="#bd583b"/>
    <path d="M309 242Q223 373 {253+swing} 632Q277 510 278 404T346 219Z" fill="#081729"/>
    <path d="M282 354L308 359 302 365Z M338 362L381 350 360 364Z" fill="#ffc291"/>
    <path d="M411 229Q515 {199+swing} 669 {337+swing}T771 322" stroke="#c9a767" stroke-width="6" fill="none"/>
    </g>'''
