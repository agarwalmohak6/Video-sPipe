"""An original speculative mystery. One visual beat per spoken cue."""
from math import sin, cos, pi, atan2
from art import INK, Canvas, gradient, portrait, smooth

TITLE = 'What if your reflection moved first?'
SLUG = 'mirror'
GENRE = 'Sci-fi mystery'
SOURCES = []
PREMISE = 'Fiction. A mirror lets two people trade places through an answering tap.'
VOICE = 'am_michael'
BEATS = [
    ('What if your reflection moved before you did?', 'An unprompted wave breaks the symmetry of the mirror.'),
    ('At midnight, the boy in my mirror waved.', 'A second hand reaches twelve. The reflected boy raises his palm.'),
    ('Both my hands were in my pockets.', 'Pull back to reveal the still observer and the waving reflection.'),
    ('He leaned closer and tapped the glass twice.', 'The other boy leans in. Two rings travel from his fingertips.'),
    ('So I tapped back.', 'The observer reaches up and answers with one tap.'),
    ('For one second, the whole room turned inside out.', 'Light bends across the mirror as the two rooms switch sides.'),
    ('Everything looked normal, except for one thing.', 'The camera settles in a flipped room and searches for the change.'),
    ('The clock was running backwards.', 'A close view reveals the second hand moving in reverse.'),
    ('I reached for the door. My hand hit glass.', 'His hand stops against an invisible sheet in front of the door.'),
    ('On the other side, he opened my door and walked away.', 'The other boy walks through the opening door, leaving the mirror empty.'),
    ('Now I know why he waved.', 'The observer comes into view inside the frame.'),
    ('He just needed someone to take his place.', 'His palm rises in the glass, repeating the opening gesture.'),
]
BEATS = [dict(speech=s, action=a, roi=[96,435,990,1320], speed=.92) for s,a in BEATS]
BEATS[4]['hold'] = .47
BEATS[7]['hold'] = .5
BEATS[10]['hold'] = .5
BEATS[1]['cuts'] = [2]
BEATS[3]['cuts'] = [3]
BEATS[3]['hold'] = .51
BEATS[5]['hold'] = .41
BEATS[8]['hold'] = .5
BEATS[9]['hold'] = .55
BEATS[10]['hold'] = .73

# Glass taps, reversed clock ticks, the impact and the latch.
ACCENTS = [(2,.85,523,.52),(4,1.57,988,.13),(4,2.44,988,.13),(5,1.11,659,.28),
           (8,.21,1180,.04),(8,.92,1180,.04),(8,1.63,1180,.04),(8,2.34,1180,.04),
           (9,2.26,196,.22),(9,2.26,784,.13),(10,3.91,131,.105)]

ICE, GOLD = '8ffcff', 'ffe698'
BRASS = '985738'


def palm(d, tap):
    p = d.path
    if tap:
        p('M-14 -21 L20 -43 C35 -58 61 -56 75 -51 L123 -47 C140 -45 140 -26 123 -25 L76 -25 C88 -16 86 -4 80 1 C85 12 77 22 70 24 C67 37 53 39 45 38 L-14 23Z',
          'ffc897', INK, 5)
        p('M-7 11 L42 8 65 23 76 20 58 36 -6 23Z', 'd87859')
        p('M74 -26 L57 -29 M81 0 L58 -4 M71 22 L54 14 M16 -28 C66 -52 82 -12 44 -16 L35 -16 24 1',
          None, '8d413e', 4)
        p('M60 -47 L123 -43', None, 'fff3c8', 4)
    else:
        p('M-31 12 L-42 -46 -79 -91 C-90 -106 -73 -117 -60 -104 L-36 -83 -46 -149 C-48 -169 -27 -170 -24 -153 L-12 -98 -13 -175 C-12 -193 10 -192 11 -175 L14 -101 24 -159 C28 -177 48 -169 46 -152 L38 -88 54 -129 C60 -144 78 -134 72 -118 L57 -64 C52 -34 42 -17 28 -4 L28 12Z',
          gradient(-26,-20,25,-120,'de785a','ffbc89','ffdfa4'), INK, 5)
        p('M-53 -86 C-37 -67 -14 -75 -9 -40 M-20 -82 C-11 -72 20 -86 37 -74 M13 -36 L37 -53',
          None, 'bc5f47', 3)
        p('M-9 -173 L-7 -121 M27 -146 L19 -106 M56 -119 L46 -94',None,'fff2c7',4)


def kid(d, x, y, t, direction=1, scale=.93, *, raise_by=0, tap=False, wave=0, lean=0,
        sly=False, shock=.6, walk=0, waver=0, look=0):
    c,p,e = d.c,d.path,d.oval
    c.save()
    c.translate(x, y+4*sin(t*3.8)+walk*9*cos(t*16))
    c.scale(scale*direction,scale)
    for leg in (-1,1):
        c.save()
        c.translate(leg*46,480)
        c.rotate(.07*leg+walk*leg*.54*sin(8*t))
        p('M-66 -39 L63 -20 42 126 55 156 37 338 -39 336 -57 148 -49 132Z',
          '283655' if leg<0 else '1a2241',INK,8)
        p('M-53 312 L51 306 68 341 115 357 C139 373 128 399 117 403 L-58 403Z','a53d34',INK,6)
        p('M-55 381 L125 376 119 400 -57 401Z','ffeac1',INK,5)
        p('M44 345 L64 331 M63 358 L83 347',None,'fff0bc',6)
        c.restore()
    # The torso leans from the hips. The reaching wrist stays in mirror coordinates.
    c.save()
    c.translate(0,456)
    c.rotate(.126*lean)
    c.translate(0,-456)
    p('M95 143 C178 176 211 325 202 378 L127 459 83 356Z','ad3730',INK,8)
    p('M-119 99 C-201 164 -160 328 -181 459 L-161 504 148 507 169 458 C153 354 188 178 75 95Z',
      gradient(-150,350,166,220,'af3528','fc631a','ffae26'),INK,9)
    p('M-160 460 L163 460 148 506 -169 506Z','c43d24',INK,6)
    p('M-129 343 L124 424 145 455 -148 442Z','bb3822')
    p('M26 324 L139 321 161 453 0 453 -27 409Z','ef5c1f',INK,6)
    p('M-17 420 L35 325 44 328 12 419Z','822836')
    p('M-44 33 L-37 -44 56 -26 56 83 82 132 14 165 -111 96Z','a5443b',INK,7)
    p('M-175 164 C-285 75 -199 -44 -93 -1 L119 138 131 228 22 168 -80 149 -154 200Z',
      gradient(-96,9,-124,167,'ffb536','ff741a','d5401e'),INK,8)
    p('M-199 77 L-151 104 -163 77 -91 117 -42 113 98 185 -42 154 -143 188Z','ad3427')
    p('M-206 44 C-180 -22 -108 6 -89 14 L65 113 -123 38Z','ffcf70')
    p('M111 136 L128 105 152 164 124 232Z','ffbd45',INK,6)
    p('M107 198 L122 291 M126 210 L150 281',None, INK,10)
    p('M107 198 L122 291 M126 210 L150 281',None,'ffe6b0',5)
    portrait(d,t%3.1,0,shock,.35*sin(t*5)+waver*sin(t*15),
             tilt=look+.022*sin(t*3)+.06*lean,smile=sly)
    c.restore()
    # Bent sleeve and cuff follow the palm or index finger.
    a = raise_by
    wx = (1-a)*13 + a*((540-x)*direction/scale-(135 if tap else 70) + waver*12) - 128*walk*sin(8*t)
    wy = 380 + a*((65 if tap else 59)-380) + walk*47
    ex,ey = -139+258*a+25*lean-85*walk*sin(8*t),344-99*a-24*walk
    shoulder=(-91+36*lean,202)
    for pts,width in [([shoulder,(ex,ey)],140), ([(ex,ey),(wx,wy)],104)]:
        for k,color in [(width+13,INK),(width,'b33728'),(width*.84,'f76b1a')]:
            p(pts,None,color,k)
        p([(u+12,v-width*.28) for u,v in pts],None,'ffab2b',width*.16)
    if walk and a==0:
        e(wx+8,wy+20,37,41,'ffbb81',INK,5)
    if a>.04:
        c.save()
        c.translate(wx,wy)
        c.rotate((1-a)*1.9+wave)
        c.scale(min(1,a*2),min(1,a*2))
        palm(d,tap)
        c.restore()
    c.save()
    c.translate(wx,wy)
    c.rotate(atan2(wy-ey,wx-ex))
    p('M-48 -51 L6 -44 6 44 -48 51Z','a52b23',INK,6)
    for k in range(-2,3):
        p([(-42,k*15),(1,k*14)],None,'ff7020',4)
    c.restore()
    c.restore()


def dial(d,x,y,r,sec,reverse=False):
    c,p,e = d.c,d.path,d.oval
    c.save()
    c.translate(x,y)
    c.scale(r/320,r/320)
    e(0,24,330,330,INK,alpha=.52)
    for radius,color in [(320,INK),(310,'db8946'),(302,'fbdea1'),(296,'552a34'),(277,'bd7548'),(270,'101935')]:
        e(0,0,radius,radius,color)
    e(0,0,258,258,gradient(0,-225,0,250,'122044','285373','0e1433'),GOLD,3)
    e(0,0,202,202,None,ICE,2,.55)
    for j in range(60):
        c.rotate(pi/30)
        major=j%5==0
        p([(0,-243),(0,-213 if major else -235)],None,GOLD if major else ICE,10 if major else 4)
        if major:
            e(0,-189,5,5,GOLD)
    for angle,length,width in [(0,138,20),(-.01,185,12)]:
        c.save()
        c.rotate(angle)
        p([(0,26),(0,-length)],None,INK,width+7)
        p([(0,26),(0,-length)],None,'fff2bc',width)
        c.restore()
    # Second hand snaps into each detent.
    c.save()
    tick = int(sec)+smooth(sec%1,.75,.95)
    c.rotate(pi/30*((-tick-6) if reverse else tick-1))
    p([(0,68),(0,-221)],None,INK,13)
    p([(0,68),(0,-221)],None,'ff6e39',7)
    e(0,58,16,16,'ff6635',INK,4)
    p('M-10 -202 L0 -236 10 -202Z','ffbe55')
    d.glow(0,-210,74,'ff7939',.77)
    c.restore()
    e(0,0,22,22,'eb994d',INK,6)
    e(-3,-4,11,11,'fff8bc')
    c.restore()


def room(d,t,cold,backwards=False):
    c,p,e,r = d.c,d.path,d.oval,d.rect
    shade = ('091733','21476c','111936') if cold else ('181637','6f3845','311f31')
    r(-1400,-1300,3300,4000,gradient(0,0,0,1700,*shade))
    for x in range(-1200,1800,64):
        r(x,0,3,1434,'fff4be',alpha=.04)
    # Rain on leaded glass. Near and distant lit windows move at different depths.
    r(-223,282,496,992,'13152d',BRASS,16)
    c.save()
    c.rectangle(-200,302,460,950)
    c.clip()
    r(-200,302,460,950,gradient(0,302,0,1053,'101635','2f6198','79c6e9'))
    d.glow(110,751,425,'69faff',.86)
    for layer in (0,1):
        for k in range(-4,7):
            x = 79*k+28*layer+4*sin(t*.9+layer)
            top = 735+79*sin(k*3.81)+layer*193
            r(x,top,84,650,('244475','171e3b')[layer])
            for j in range(10):
                if (k+j)%3:
                    r(x+(j%3)*21+12,top+30*j+15,10,15,ICE if k%2 else GOLD,alpha=.66)
    for k in range(57):
        x,y = (k*93.47)%487-204,304+(155.3*k+t*(215+81*(k%4)))%946
        p([(x,y),(x-8,y+32+k%3*16)],None,'b7f9ff',2,.47)
    c.restore()
    for x in (-200,29,253):
        r(x,287,16,971,INK)
    for y in [540,837,1123,1230]:
        r(-200,y,464,17,INK)
    r(-235,1241,536,35,INK,'c58457',5)
    r(-1200,1338,3000,167,INK)
    for y in (1338,1379,1498):
        r(-1200,y,3000,8,'c5824e')
    r(-1300,1508,2850,1440,gradient(0,1508,0,2100,'563147','12112d','0a0f27'))
    for x in range(-1200,1700,130):
        p([(x,1508),(3*x-1080,2450)],None,'120e25',7)
    for y in (1555,1632,1759,1946,2232):
        r(-1000,y,2600,6,INK)
    # Overhead pendant.
    light = '74f8ff' if cold else 'ffae47'
    p([(68,-250),(68,180)],None,INK,9)
    e(68,263,44,54,'fff3b8',INK,6)
    p('M-35 257 L9 188 45 173 48 141 88 141 92 173 130 188 175 257Z',INK,BRASS,8)
    e(70,258,103,13,'ffe7a8')
    d.glow(68,278,357,light,.91+.05*sin(7*t))
    dial(d,396,334,110,t,backwards)


def door(d,opened):
    p,r=d.path,d.rect
    r(662,426,398,1088,'1a1932',BRASS,23)
    r(696,454,336,1052,gradient(710,460,1050,1420,'fffac0','ffcd60','ff7754'),INK,9)
    if opened:
        p([(711,1505),(720+290*opened,1505),(1388,2110),(230,2110)],'ffb34c',alpha=opened*.52)
        d.glow(772,871,646,'ffdb68',opened*.9)
    x = 694 + 320*opened
    offset = 164*opened
    c = d.c
    c.save()
    c.translate(x,454-offset)
    c.scale((339-320*opened)/339,1+offset/526)
    p([(0,0),(339,offset),(339,1052-offset),(0,1052)],gradient(0,0,339,1020,'553147','311e34'),INK,12)
    for y,h in [(128,336),(588,305)]:
        r(54,y,225,h,'462337','ad6741',9)
        r(73,y+22,194,h-49,None,INK,8)
    r(36,476,53,88,'b77838',INK,6)
    d.oval(62,509,34,34,'ffbf55',INK,6)
    d.oval(55,497,12,9,'fff7b5')
    c.restore()


def seam(d,t):
    p,r=d.path,d.rect
    r(528,-200,24,2440,gradient(527,0,551,0,'4b2c45','ffde75','935233','281d36'))
    r(537,-200,4,2440,'c0fbff')
    for y in (207,1424,1781):
        p([(540,y-140),(552,y-44),(574,y),(552,y+44),(540,y+140),
           (528,y+44),(506,y),(528,y-44)],BRASS,INK,6)
        p([(540,y-57),(560,y),(540,y+57),(520,y)],ICE,'ffda74',5)
        d.glow(540,y,103,'59fff9',.62+.2*sin(t*5))


def flare(d,x,y,age,col=ICE):
    if 0<=age<=1.24:
        a=1-age/1.24
        d.glow(x,y,375,col,a)
        for k in [1,.75,.48]:
            rad=9+(1-a*a)*322*k
            d.oval(x,y,rad*.47,rad,None,col,2+6*a,a)
        for j in range(18):
            ang=j*pi/9+.41
            u,v=cos(ang),sin(ang)
            r=age*(188+40*(j%7))
            d.path([(x+r*u,y+r*v),(x+(r+54*a)*u,y+(r+54*a)*v)],None,'fffde1',4,a)


def dust(d,t):
    for k in range(49):
        x=68+((k*135.1+41*sin(t*.7+k))%1001)
        y=(k*280.85-t*(19+k%7*6))%2010
        glow=.5+.4*sin(2*t+k)
        d.oval(x,y,1+k%4,1+k%4,'ffefbf',alpha=glow)
        if k%3==0:
            d.glow(x,y,21,ICE if k%2 else GOLD,.53*glow)


def split_room(d,i,t,q):
    c=d.c
    switched=i>=6 or (i==5 and t>1.79)
    for side in (1,-1):
        left=side==1
        blue=left==switched
        c.save()
        c.translate(540,0)
        c.scale(side,1)
        c.translate(-540,0)
        c.rectangle(-1700,-1500,2240,4500)
        c.clip()
        room(d,t,blue,switched)
        if not left and i in (8,9):
            c.save()
            c.translate(1080,0)
            c.scale(-1,1)
            door(d,smooth(t,1.16,2.32)*(1-smooth(t,3.43,4.05)) if i==9 else 0)
            c.restore()
        # Both characters share the same pose until the reflection acts.
        reach=lean=wave=waver=look=0
        tap=False
        shock=.28 if i==1 else .76
        if left:
            if i==0:
                look=-.09*smooth(t,.65,1.22)
            if i in (3,4):
                look=.14*smooth(t,.1,.82)
            if i==4:
                tap=True
                reach=smooth(t,.17,1.13)
                waver=-min(1,abs(t-1.11)*5)
                lean=.68*reach
            if i==5:
                tap=True
                reach=1-smooth(t,1.48,2.49)
                lean=.68*reach
            if i==6:
                look=-.33*smooth(t,1.1,2.58)
            if i in (8,9):
                reach=smooth(t,.39,2.29) if i==8 else 1-smooth(t,1.32,3.44)
                shock=.32+.64*smooth(t,1.88,2.48) if i==8 else .96
                lean=.85*reach
                if i==8:
                    waver=2.3*reach*smooth(t,1.89,2.27)
                    wave=.15*reach
        else:
            if i in (0,1,2):
                reach=smooth(t,.10,.68) if i==0 else smooth(t,1.20,1.90) if i==1 else 1
                wave=(.28*sin(8*t)-.10)*reach
            if i==3:
                tap=True
                reach=smooth(t,.28,1.32)
                waver=-2.4*min(1,min(abs(t-1.57),abs(t-2.44))/.21)
                lean=reach
            if i==4:
                tap=True
                reach=1-smooth(t,.08,.71)
                lean=reach
            if i==6:
                look=-.07*sin(t*2)
        if i==9 and not left:
            # The open door masks the character as he crosses the threshold.
            step=smooth(t,.78,3.64)
            c.save()
            c.translate(1080,0)
            c.scale(-1,1)
            c.rectangle(540,0,497,1700)
            c.clip()
            z=.93-.39*step
            kid(d,810-54*sin(step*pi)+382*step**3,1593-865*z-100*step,t,1,z,
                walk=sin(pi*step)**.5, shock=.06,sly=True)
            c.restore()
        elif left or i!=8:
            kid(d,233,796,t if left else t+.35,raise_by=reach,tap=tap,
                wave=wave,lean=lean,sly=not left,shock=shock,waver=waver,look=look)
        if blue:
            d.rect(-400,-800,940,3350,'379edd',alpha=.16)
            for k in (0,87,391):
                x=391+37*sin(t*1.45)-k
                d.path([(x,-120),(x+27,-120),(x-452,1800),(x-492,1800)],'c3ffff',alpha=.09)
            d.glow(545,815,480,'52edff',.42+.13*sin(t*4))
        c.restore()
    seam(d,t)
    if i==3:
        for strike in [1.57,2.44]:
            flare(d,540,852,t-strike)
    if i==4:
        flare(d,540,852,t-1.11,GOLD)
    if i==8:
        flare(d,540,779,t-2.26)
    if i==5:
        power=sin(pi*q)**2
        for k in range(12):
            a=k*pi/6+t*2.9
            radial=(k%4+1)*87
            x=540+radial*cos(a)
            y=846+radial*sin(a)
            d.glow(x,y,258,ICE if k%2 else GOLD,power*.85)
            d.oval(540,846,radial+36*sin(6*t+k),radial+32*sin(6*t+k),None,ICE,3,power*.55)
        d.glow(540,841,1240,'eefffe',power)
        d.rect(-1200,-1200,3600,4600,'ebffff',alpha=.83*max(0,1-abs(t-1.79)/.24))


def trapped(d,t,q):
    c,p=d.c,d.path
    room(d,t,False)
    d.glow(520,906,921,'53bdfb',.74)
    outline='M142 1779 L142 625 C142 107 938 107 938 625 L938 1779Z'
    for color,width in [(INK,108),('9a5032',87),('ffcf67',63),('8b482b',51),('3c2538',23),(ICE,9)]:
        p(outline,None,color,width)
    c.save()
    c.move_to(142,1778)
    c.line_to(142,625)
    c.curve_to(142,107,938,107,938,625)
    c.line_to(938,1778)
    c.clip()
    c.save()
    c.translate(192,0)
    room(d,t,True,True)
    c.restore()
    # Reprise the opening wave in the empty room.
    rise = smooth(t,2.34,4.33)
    c.save()
    c.translate(288,0)
    kid(d,92,930,t,scale=1.18,raise_by=rise,wave=.217*sin(6*t)*rise,shock=.82-.54*rise,
        look=-.12+.154*smooth(t,.42,2.28))
    c.restore()
    d.rect(124,157,900,1700,'008dce',alpha=.15)
    for x,width in [(400,27),(465,101),(1025,48),(1110,19)]:
        x+=93*sin(.6*t)
        p([(x,0),(x+width,0),(x+width-410,1800),(x-410,1800)],'cffaff',alpha=.122)
    d.glow(736,855,380,ICE,rise*.53)
    c.restore()
    for x in [130,950]:
        for y in [615,1295,1675]:
            p([(x,y-94),(x+33,y),(x,y+94),(x-33,y)],GOLD,INK,5)
            p([(x,y-45),(x+13,y),(x,y+45),(x-13,y)],ICE,BRASS,6)
    p('M473 251 L540 144 607 251 540 351Z',BRASS,INK,7)
    p('M502 249 L540 181 578 249 540 321Z',ICE,GOLD,8)
    d.glow(540,251,158,ICE,.84)


def paint(i,t,q,seconds):
    d=Canvas()
    c=d.c
    d.rect(0,0,1080,1920,INK)
    c.save()
    if i==7 or (i==1 and t<1.05):
        rev=i==7
        zoom=1.10+.26*q if rev else 1.38-.52*q
        c.translate(540+24*sin(t*1.4),858-48*q)
        c.scale(zoom,zoom)
        c.translate(-396,-334)
        room(d,t,True,rev)
        d.glow(396,334,631,'3fefff',.82)
        dial(d,396,334,333,(t/.71+.55) if rev else t,rev)
        if rev:
            # Fading previous positions make the direction clear on a phone.
            for k in range(11):
                a=(-6-t/.71-.55+k*.24)*pi/30
                d.oval(396+233*sin(a),334-233*cos(a),6,6,GOLD,alpha=(11-k)/16)
    elif i>=10:
        zoom=1.74-.53*q if i==10 else 1.21-.25*q
        c.translate(540-37*q,919-38*q)
        c.scale(zoom,zoom)
        c.translate(-527,-894)
        trapped(d,t+(2.533 if i==11 else 0),q)
    else:
        zoom=[1.06+.15*q,1.32-.25*q,1.04-.18*q,1.05+.43*q,1.54-.29*q,
              1.25-.28*q,.98+.14*q,1,1.01+.13*q,1.03-.135*q][i]
        c.translate(540+16*sin(3*q+i),886-44*q if i!=2 else 884-139*q)
        if i==5:
            c.rotate(2*pi*smooth(t,.88,2.78))
        c.scale(zoom,zoom)
        c.translate(-540,-822 if i!=2 else -842)
        split_room(d,i,t,q)
    c.restore()
    dust(d,t+2*i)
    for k in range(13):
        d.rect(0,1920-37*(k+1),1080,37,'050c22',alpha=.055*(13-k))
        d.rect(0,21*k,1080,21,'050c22',alpha=.031*(13-k))
    return d.image()
