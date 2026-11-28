"""Small, deterministic SVG primitives for the blog's original explanatory figures.
All numeric curves are analytic/toy examples, never paper measurements.
Run `python3 scripts/generate_intuition_figures.py` from the repository root.
"""
from html import escape
from pathlib import Path
import math

INK='#183247'; MUTED='#52677c'; BLUE='#2563eb'; TEAL='#087f83'; ORANGE='#c65b13'; RED='#c03e55'; PURPLE='#7950b6'; GRID='#dfe7ee'
COLORS=[BLUE,TEAL,ORANGE,PURPLE,RED]
REGISTRY={}
class SVG:
 def __init__(self,key,title,desc,height=540):
  self.key,self.title,self.desc,self.h=key,title,desc,height
  self.s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" role="img" aria-labelledby="title desc">',f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>', '<defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto-start-reverse"><path d="M0,0 L7,3.5 L0,7" fill="context-stroke"/></marker></defs>', '<style>text{font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif}path,line,polyline{stroke-linecap:round;stroke-linejoin:round}</style>']
  self.rect(0,0,960,height,'#fbfcfe',None,0)
  self.text(32,38,title,25,INK,weight='700')
  self.line(32,58,928,58,GRID,1)
 def text(self,x,y,s,size=19,color=INK,anchor='start',weight='400'):
  self.s.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>')
 def line(self,x,y,X,Y,color=INK,width=2,dash=None,arrow=False):
  self.s.append(f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{X:.2f}" y2="{Y:.2f}" stroke="{color}" stroke-width="{width}"'+(f' stroke-dasharray="{dash}"' if dash else '')+(' marker-end="url(#arrow)"' if arrow else '')+'/>')
 def rect(self,x,y,w,h,fill='none',stroke=GRID,r=8):
  self.s.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{r}" fill="{fill}"'+(f' stroke="{stroke}" stroke-width="2"' if stroke else '')+'/>')
 def circle(self,x,y,r=5,fill=BLUE,stroke=None):
  self.s.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill}"'+(f' stroke="{stroke}" stroke-width="2"' if stroke else '')+'/>')
 def poly(self,pts,color=BLUE,width=3,fill='none',closed=False,dash=None):
  points=' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)
  self.s.append(f'<{"polygon" if closed else "polyline"} points="{points}" stroke="{color}" stroke-width="{width}" fill="{fill}"'+(f' stroke-dasharray="{dash}"' if dash else '')+'/>')
 def note(self,s): self.text(32,self.h-22,s,18,MUTED)
 def save(self):
  self.s.append('</svg>'); Path('static/images/intuition',self.key+'.svg').write_text('\n'.join(self.s)+'\n')
  REGISTRY[self.key]={'title':self.title,'description':self.desc,'width':960,'height':self.h}
class Plot:
 def __init__(self,s,x,y,w,h,xlim,ylim,title='',ticks=True):
  self.s,self.x,self.y,self.w,self.h,self.xlim,self.ylim=s,x,y,w,h,xlim,ylim
  if title:s.text(x,y-20,title,20,INK,weight='600')
  for i in range(5):
   xx=x+i*w/4; yy=y+i*h/4
   s.line(xx,y,xx,y+h,GRID,1);s.line(x,yy,x+w,yy,GRID,1)
   if ticks:
    s.text(xx,y+h+23,f'{xlim[0]+i*(xlim[1]-xlim[0])/4:g}',14,MUTED,'middle')
    s.text(x-9,yy+5,f'{ylim[1]-i*(ylim[1]-ylim[0])/4:g}',14,MUTED,'end')
  if ylim[0]<=0<=ylim[1]: self.path([(xlim[0],0),(xlim[1],0)],MUTED,1.5)
  if xlim[0]<=0<=xlim[1]: self.path([(0,ylim[0]),(0,ylim[1])],MUTED,1.5)
 def p(self,x,y): return (self.x+(x-self.xlim[0])/(self.xlim[1]-self.xlim[0])*self.w,self.y+self.h-(y-self.ylim[0])/(self.ylim[1]-self.ylim[0])*self.h)
 def path(self,pts,c=BLUE,width=3,fill='none',closed=False,dash=None):self.s.poly([self.p(x,y) for x,y in pts],c,width,fill,closed,dash)
 def curve(self,f,c=BLUE,lo=None,hi=None,n=200):
  lo=self.xlim[0] if lo is None else lo;hi=self.xlim[1] if hi is None else hi
  self.path([(lo+(hi-lo)*i/n,f(lo+(hi-lo)*i/n)) for i in range(n+1)],c)
 def dot(self,x,y,label='',c=BLUE,dx=10,dy=-10):
  X,Y=self.p(x,y);self.s.circle(X,Y,5,c)
  if label:self.s.text(X+dx,Y+dy,label,18,c)
 def vec(self,x,y,X,Y,c=BLUE):self.s.line(*self.p(x,y),*self.p(X,Y),c,3,arrow=True)
 def label(self,x,y,t,c=INK,size=18):self.s.text(*self.p(x,y),t,size,c)
 def area(self,f,a,b,c='#dbeafe'):
  pts=[(a,0)]+[(a+(b-a)*i/160,f(a+(b-a)*i/160)) for i in range(161)]+[(b,0)]
  self.path(pts,c,0,c,True)
def pair(s,left,right,xlim=(-1.5,1.5),ylim=(-1.5,1.5)):
 return Plot(s,75,125,350,300,xlim,ylim,left),Plot(s,555,125,350,300,xlim,ylim,right)
def unit(n=160):return [(math.cos(2*math.pi*i/n),math.sin(2*math.pi*i/n)) for i in range(n+1)]
def cells(s,vals,x,y,w=58,colors=None,label=True):
 for i,v in enumerate(vals):
  s.rect(x+i*w,y,w-4,46,(colors or {}).get(i,'#eef3f8'),GRID,5)
  s.text(x+i*w+(w-4)/2,y+30,v,20,INK,'middle')
  if label:s.text(x+i*w+(w-4)/2,y+67,i,14,MUTED,'middle')
