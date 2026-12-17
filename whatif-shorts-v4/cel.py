"""Optional Cairo tools for warm illustrated backgrounds, silhouettes and headlines.
Call camera(surface) at the start of each frame. Install Barlow Condensed Bold for title().
"""
import random, cairo as C
from math import sin,cos,pi,tau,atan2,sqrt
from functools import lru_cache
from contextlib import contextmanager

W,H=540,960
K=2
def sat(x):return min(1,max(0,x))
def sm(x):x=sat(x);return x*x*(3-2*x)
def prog(t,a,b):return sm((t-a)/(b-a))
def lerp(a,b,t):return a+(b-a)*t
def smooth(x):return .5-.5*cos(pi*sat(x))
@lru_cache(None)
def rgb(s):return tuple(int(s[i:i+2],16)/255 for i in (0,2,4))
def mix(a,b,u):return tuple(lerp(x,y,u) for x,y in zip(rgb(a),rgb(b)))
def color(v):return rgb(v) if type(v)==str else v
def src(f,a=1):
 if isinstance(f,C.Pattern):c.set_source(f)
 else:c.set_source_rgba(*color(f),a)
def stops(g,colors):
 for i,x in enumerate(colors):
  if type(x)==list:
   p,v,a=x
  else:p,v,a=i/(len(colors)-1),x,1
  g.add_color_stop_rgba(p,*color(v),a)
 return g
def lin(y,h,*cols):return stops(C.LinearGradient(0,y,0,h),cols)
def radial(x,y,r,*cols):return stops(C.RadialGradient(x,y,0,x,y,r),cols)
def finish(f=None,s=None,w=1,a=1):
 if f is not None:
  src(f,a)
  if s:c.fill_preserve()
  else:c.fill()
 if s:
  c.set_line_width(w);src(s,a);c.stroke()
def rect(x,y,w,h,f,a=1):c.rectangle(x,y,w,h);finish(f,a=a)
def oval(x,y,r,b,f,s=None,w=1,a=1):
 if r<.001 or b<.001:return
 c.save();c.translate(x,y);c.scale(r,b);c.arc(0,0,1,0,tau);c.restore();finish(f,s,w,a)
def circ(x,y,r,f,s=None,w=1,a=1):oval(x,y,r,r,f,s,w,a)
def trace(q,close=False):
 c.move_to(*q[0])
 for p in q[1:]:
  if len(p)==2:c.line_to(*p)
  elif len(p)==6:c.curve_to(*p)
  else:
   x,y=c.get_current_point();u,v,X,Y=p;c.curve_to((x+2*u)/3,(y+2*v)/3,(X+2*u)/3,(Y+2*v)/3,X,Y)
 if close:c.close_path()
def path(q,f,s=None,w=1,a=1):trace(q,True);finish(f,s,w,a)
def line(q,s,w=1,a=1):trace(q);finish(None,s,w,a)
@contextmanager
def tr(x=0,y=0,sc=1,rot=0,sy=None):
 c.save();c.translate(x,y);c.rotate(rot);c.scale(sc,sc if sy is None else sy)
 try:yield
 finally:c.restore()
def setc(s):
 global c
 c=C.Context(s);c.set_line_cap(C.LINE_CAP_ROUND);c.set_line_join(C.LINE_JOIN_ROUND)
def title(msg,y,sz,col,appear,t,shrink=455):
 q=sat((t-appear)/.27)
 if q<=0:return
 with tr(270,y+20*(1-q)**3,1-.06*(1-q)**3):
  c.select_font_face('Barlow Condensed',0,C.FONT_WEIGHT_BOLD)
  c.set_font_size(sz)
  opt=C.FontOptions();opt.set_hint_style(C.HINT_STYLE_NONE);opt.set_hint_metrics(C.HINT_METRICS_OFF);c.set_font_options(opt)
  ww=c.text_extents(msg)[2]
  if ww>shrink:c.scale(shrink/ww,1)
  e=c.text_extents(msg);c.move_to(-e[0]-e[2]/2,-e[1]-e[3]/2);src(col,sm(q));c.show_text(msg)
ink='261d20';iv='fff1ce';red='ad301d'
def sun(x,y,r):
 circ(x,y,3.4*r,radial(x,y,3.4*r,[0,'fffbc9',.55],[.54,'ffe99d',.29],[1,'ffd279',0]))
 circ(x,y,r,lin(y-r,y+r,'fffee0','ffedaa','ffd777'))
def sky(t,mode=0):
 rect(-500,-540,1600,1900,lin(-20,960,*[['ffcb76','ff9d56','e65f40','893a3f'],['9fcbbe','ffe5a2','ffb75d','ac5540'],['eed7a1','ffbf6b','f97343','813f46']][mode]))
 rnd=random.Random(45)
 for i in range(62):
  x=(rnd.uniform(-250,1050)+t*rnd.uniform(1.4,6))%1300-350;y=rnd.uniform(20,685)
  oval(x,y,rnd.uniform(24,260),rnd.uniform(1,7),'fff8c2',a=rnd.uniform(.018,.088))
def hatch(pts,f,gap=5,a=.18,stroke=None,width=1):
 trace(pts,True);c.save();x,y,X,Y=c.path_extents();src(f);c.fill_preserve();c.clip()
 p=x-(Y-y)
 while p<X+gap:
  c.move_to(p,y-1);c.line_to(p+(Y-y)*.58,Y+1);p+=gap
 src('ffedb3',a);c.set_line_width(.65);c.stroke();c.restore()
 if stroke:line(pts+[pts[0]],stroke,width)
def motes(t,amount=32):
 r=random.Random(14)
 for i in range(amount):
  p=r.uniform(0,21);y=(r.uniform(0,1100)-t*r.uniform(3,22))%1060-35
  x=r.uniform(0,540)+17*sin(t+p)
  circ(x,y,r.uniform(.65,2.48),'fff1b2',a=.36+.27*sin(t*1.6+p))


def camera(surface):
    """Set up one logical 540 × 960 camera per renderer process."""
    setc(surface)
    c.scale(2,2)
    return c
