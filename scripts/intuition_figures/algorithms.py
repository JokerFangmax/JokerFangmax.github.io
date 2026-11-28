from .drawing import *

def node(s,x,y,label,c=BLUE):
 s.circle(x,y,23,'#fbfcfe',c);s.text(x,y+7,label,20,c,'middle')
def tree(s,points,edges,labels,highlight=()):
 for a,b in edges:s.line(*points[a],*points[b],TEAL if (a,b) in highlight else MUTED,3)
 for k,xy in points.items():node(s,*xy,labels[k])
def generate():
 s=SVG('array-capacity','动态数组：扩容时复制，平时只写一个槽','容量从四变成八时复制四个旧元素；额外空间允许接下来的插入不再复制。',430)
 s.text(40,105,'size=4，capacity=4',21);cells(s,[2,5,7,9],260,80,65)
 s.text(40,235,'追加 11：容量变为 8',21);cells(s,[2,5,7,9,11,'·','·','·'],260,210,65,{4:'#d5f2ee',5:'#f4f5f7',6:'#f4f5f7',7:'#f4f5f7'})
 for i in range(4):s.line(290+65*i,150,290+65*i,200,BLUE,2,arrow=True)
 s.text(270,330,'蓝色：搬迁已有元素；绿色：本次新写入',20)
 s.note('倍增策略下，昂贵搬迁发生得越来越稀疏；单次 O(n) 与均摊 O(1) 并不冲突。');s.save()
 s=SVG('binary-boundary','二分查找是在夹住真假分界','有序数组中寻找第一个大于等于 7 的位置，谓词由 false 变成 true，半开区间不断缩小。')
 vals=[1,3,4,7,7,9,12,15]
 for j,(l,r,m) in enumerate([(0,8,4),(0,4,2),(3,4,3)]):
  y=115+j*115;s.text(30,y+30,f'第 {j+1} 轮',20);cells(s,vals,180,y,82,{i:('#fff0df' if i==m else '#dbeafe') for i in range(l,r)})
  s.text(180+82*l,y-12,'l',19,BLUE);s.text(180+82*r,y-12,'r',19,TEAL);s.text(845,y+28,f'm={m}',18,ORANGE)
 s.note('目标 lower_bound(7)=3；检查中点后排除不可能区间，最终 l=r=3。');s.save()
 s=SVG('linked-reversal','反转链表：改方向前，先保存后继','链表反转的一个局部快照：已经反转的前缀 2指向1，当前节点3，后继4；改变3的next后仍保留通往4的引用。')
 for row in range(2):
  y=175+row*190
  for i in range(4):node(s,240+i*180,y,i+1)
  s.line(396,y,264,y,BLUE,3,arrow=True)
  if row==0:s.line(624,y,756,y,TEAL,3,arrow=True)
  else:s.line(576,y,444,y,ORANGE,3,arrow=True)
  s.text(40,y+8,'修改前' if row==0 else '修改后',24)
 s.text(420,118,'prev',20,BLUE,'middle');s.text(600,118,'cur',20,ORANGE,'middle');s.text(780,118,'nxt',20,TEAL,'middle')
 s.text(600,420,'cur.next = prev',22,ORANGE,'middle');s.text(780,420,'nxt 仍保留',20,TEAL,'middle')
 s.note('这是一轮指针修改的快照；随后 prev=cur、cur=nxt，继续处理未反转后缀。');s.save()
 s=SVG('stack-matching','括号匹配：栈保存尚未闭合的左括号','读取字符串 ([]) 时，栈依次为左圆括号、左圆加左方括号、左圆括号、空；最后加入的先消去。')
 for j,(token,stack) in enumerate([('(',['(']),('[',['(','[']),(']',['(']),(')',[])]):
  x=70+j*225;s.text(x+75,125,f'读入 {token}',24,BLUE,'middle');s.poly([(x,180),(x,410),(x+150,410),(x+150,180)],MUTED,3)
  for i,v in enumerate(stack):s.rect(x+12,350-i*65,126,55,'#dbeafe',BLUE);s.text(x+75,389-i*65,v,28,BLUE,'middle')
  if not stack:s.text(x+75,305,'空',24,TEAL,'middle')
 s.note('右括号只能匹配栈顶；不能跳过尚未闭合的内层括号。');s.save()
 s=SVG('histogram-rectangle','柱状图矩形：高度由最矮柱限制','柱高为 2,1,5,6,2,3；跨第2和3号柱的矩形高5宽2，面积10。')
 p=Plot(s,70,125,820,300,(0,6),(0,7),'示例 heights=[2,1,5,6,2,3]',False)
 for i,h in enumerate([2,1,5,6,2,3]):p.path([(i+.08,0),(i+.92,0),(i+.92,h),(i+.08,h)],BLUE,2,'#dbeafe',True);p.label(i+.3,h+.2,str(h))
 p.path([(2,0),(4,0),(4,5),(2,5)],ORANGE,3,'#fbe0c580',True);p.label(2.15,2.8,'5 × 2 = 10',ORANGE)
 s.note('单调栈在遇到更矮柱时结算：当前柱给右边界，出栈后的栈顶给左边界。');s.save()
 s=SVG('monotonic-window','窗口最大值：较小且更早的候选可以淘汰','窗口 [1,3,-1] 中，1被更晚且更大的3淘汰；队列保留3与-1，队首是最大值。')
 cells(s,[1,3,-1,-3,5,3,6,7],150,130,84,{0:'#dbeafe',1:'#d5f2ee',2:'#dbeafe'})
 s.rect(145,120,252,60,'none',BLUE,8);s.text(150,110,'当前窗口 [0,3)',21,BLUE)
 s.line(190,250,270,250,ORANGE,3,arrow=True);s.text(165,285,'1 被后来的 3 淘汰',20,ORANGE)
 cells(s,[3,-1],550,310,95,{0:'#d5f2ee'});s.text(550,290,'候选队列（按索引排序）',21);s.text(550,415,'队首 3 = 当前最大值',22,TEAL)
 s.note('淘汰依据同时包含数值与时间：更大的新元素活得更久，旧的小元素不再可能胜出。');s.save()
 s=SVG('tree-traversal','同一棵树，三种访问顺序','树根4，左子树2含1和3，右子树6含5和7；前中后序对根的访问时机不同。')
 pts={4:(300,125),2:(160,240),6:(440,240),1:(90,350),3:(230,350),5:(370,350),7:(510,350)}
 tree(s,pts,[(4,2),(4,6),(2,1),(2,3),(6,5),(6,7)],{i:str(i) for i in pts})
 for y,t in [(175,'前序  4 2 1 3 6 5 7'),(265,'中序  1 2 3 4 5 6 7'),(355,'后序  1 3 2 5 7 6 4')]:s.text(585,y,t,21)
 s.note('树的边与节点不变；变化的是把“访问根”放在左右子树之前、之间或之后。');s.save()
 s=SVG('bst-rotation','旋转改变树高，不改变中序顺序','右旋前根3左孩子2左孙1，右旋后根2左右孩子1和3，中序始终为1,2,3。')
 tree(s,{3:(340,140),2:(230,260),1:(120,380)},[(3,2),(2,1)],{i:str(i) for i in [1,2,3]})
 tree(s,{2:(720,140),1:(610,300),3:(830,300)},[(2,1),(2,3)],{i:str(i) for i in [1,2,3]})
 s.line(405,265,535,265,ORANGE,3,arrow=True);s.text(470,235,'右旋',23,ORANGE,'middle')
 s.text(80,465,'中序：1 → 2 → 3',21);s.text(590,465,'中序：1 → 2 → 3',21)
 s.note('这是最小三节点实例；一般旋转还要把中间子树挂回，保持 BST 的大小关系。');s.save()
 s=SVG('heap-order','堆只约束父子，不保证同层有序','最小堆根为1，孩子3和2，叶子8,5,7,4；每个父节点不大于孩子，但同一层不排序。')
 pts={0:(480,130),1:(250,250),2:(710,250),3:(140,370),4:(360,370),5:(600,370),6:(820,370)}
 tree(s,pts,[(0,1),(0,2),(1,3),(1,4),(2,5),(2,6)],dict(enumerate([1,3,2,8,5,7,4])))
 s.text(480,470,'数组存储：[1, 3, 2, 8, 5, 7, 4]',23,INK,'middle')
 s.note('零基索引 i 的孩子为 2i+1、2i+2；能快速取最小值，不意味着能二分查找。');s.save()
 s=SVG('union-compression','路径压缩：同一集合，通往根的路变短','查找节点a时，原父链a到b到c到r被压缩为a,b,c都直接指向根r；集合成员关系不变。')
 for j in range(2):
  x=70+j*475;s.text(x,110,'查找前' if not j else 'find(a) 后',23)
  pts=[(x+50,370),(x+140,280),(x+230,190),(x+320,130)]
  for i in range(3):s.line(*pts[i],*pts[3 if j else i+1],BLUE,2,arrow=True)
  for xy,t in zip(pts,['a','b','c','r']):node(s,*xy,t)
 s.note('压缩修改的是父指针；不会改变集合划分，根仍是 r。');s.save()
 s=SVG('graph-layers','BFS 按最少边数一圈圈扩散','无权图从s开始，距离1的两个节点先被发现，随后是距离2和3的节点；颜色对应层数。')
 pts={0:(110,270),1:(320,160),2:(320,380),3:(550,160),4:(550,380),5:(790,270)}
 edges=[(0,1),(0,2),(1,3),(2,4),(3,4),(3,5),(4,5)]
 for a,b in edges:s.line(*pts[a],*pts[b],GRID,3)
 for i,xy in pts.items():node(s,*xy,'s' if i==0 else str(i),[BLUE,TEAL,TEAL,ORANGE,ORANGE,PURPLE][i])
 for x,d in [(110,0),(320,1),(550,2),(790,3)]:s.text(x,105,f'距离 {d}',21,[BLUE,TEAL,ORANGE,PURPLE][d],'middle')
 s.note('距离按边数计算；有权图不能直接用首次发现层数代替最短路。');s.save()
 s=SVG('weighted-path','最少边数与最小权重，不一定是同一条路','s直接到t只有一条边但代价10，经过a的两条边代价2加3等于5，更短。')
 pts={'s':(170,330),'a':(480,140),'t':(790,330)}
 for a,b,w,c in [('s','t',10,MUTED),('s','a',2,TEAL),('a','t',3,TEAL)]:
  s.line(*pts[a],*pts[b],c,4);s.text((pts[a][0]+pts[b][0])/2,(pts[a][1]+pts[b][1])/2-20,w,25,c,'middle')
 for k,xy in pts.items():node(s,*xy,k)
 s.text(480,430,'2 + 3 < 10',28,TEAL,'middle');s.note('此例边权非负，适合 Dijkstra；BFS 只会把直接相邻的 t 记为一跳。');s.save()
 s=SVG('graph-bridge','桥与割点：删除一条边或一个点，会断开什么','两个三角形通过一条桥相连，桥的两个端点都是割点；三角形内部的边不是桥。')
 pts={0:(120,300),1:(260,140),2:(360,340),3:(600,340),4:(700,140),5:(840,300)}
 for a,b in [(0,1),(1,2),(2,0),(3,4),(4,5),(5,3),(2,3)]:s.line(*pts[a],*pts[b],ORANGE if (a,b)==(2,3) else MUTED,5 if (a,b)==(2,3) else 3)
 for i,xy in pts.items():node(s,*xy,i,ORANGE if i in [2,3] else BLUE)
 s.text(480,305,'桥',25,ORANGE,'middle');s.text(480,430,'删除橙色边：连通分量由 1 变成 2',23,ORANGE,'middle')
 s.note('割点针对顶点删除，桥针对边删除；两个概念相关但不等价。');s.save()
 s=SVG('segment-cover','区间树：把查询拆成互不重叠的完整块','对零基半开区间 [1,7) 查询，可拆成 [1,2)、[2,4)、[4,6)、[6,7)，无重复无遗漏。')
 cells(s,list(range(8)),110,125,92)
 for j,(l,r,c) in enumerate([(1,2,BLUE),(2,4,TEAL),(4,6,ORANGE),(6,7,PURPLE)]):
  s.rect(110+92*l,260,92*(r-l)-4,85,['#dbeafe','#d5f2ee','#fff0df','#eee3f9'][j],c);s.text(110+92*(l+r)/2,310,f'[{l},{r})',22,c,'middle')
 s.line(202,230,754,230,MUTED,2);s.text(480,410,'[1,7) = [1,2) ∪ [2,4) ∪ [4,6) ∪ [6,7)',23,INK,'middle')
 s.note('图示静态覆盖；lazy 标记表示整块待传播的操作，不能漏掉下推与重新汇总。');s.save()
 s=SVG('kd-partition','kd-tree：交替沿坐标轴切开空间','二维点集先沿竖线划分，再在左右区域分别沿横线划分，形成轴对齐矩形。')
 p=Plot(s,80,120,800,320,(0,10),(0,6),'二维示意：先按 x 切，再按 y 切',False)
 p.path([(5,0),(5,6)],BLUE,4);p.path([(0,3),(5,3)],TEAL,3);p.path([(5,2),(10,2)],TEAL,3)
 for x,y in [(1,1),(2,4),(3,5),(4,2),(6,1),(7,3),(8,5),(9,4)]:p.dot(x,y,c=ORANGE)
 s.note('最近邻搜索用点到矩形的距离下界剪枝；落在另一侧不意味着一定可以忽略。');s.save()
 s=SVG('hash-collision','哈希冲突：不同键可能落到同一个桶','哈希函数 k mod 4 将1,5,9映射到桶1；链式处理保留所有键，哈希值相同不代表键相等。')
 for i in range(4):
  y=115+i*85;s.rect(120,y,110,58,'#eef3f8',GRID);s.text(175,y+38,i,24,INK,'middle')
  vals={0:[8],1:[1,5,9],2:[6],3:[3]}[i]
  for j,v in enumerate(vals):
   x=350+j*180;s.line(235 if j==0 else x-145,y+29,x-25,y+29,BLUE,2,arrow=True);node(s,x,y+29,v)
 s.note('h(k)=k mod 4 仅用于教学；查找必须在桶内继续比较真实键。');s.save()
 s=SVG('prefix-interval','前缀和：两个前缀相减，留下中间一段','数组2,1,3,4,2的前缀和为0,2,3,6,10,12；区间[1,4)和为P4-P1等于8。')
 cells(s,[2,1,3,4,2],220,135,115,{1:'#d5f2ee',2:'#d5f2ee',3:'#d5f2ee'})
 cells(s,[0,2,3,6,10,12],160,310,115,{1:'#fff0df',4:'#fff0df'})
 s.text(40,165,'数组 a',23);s.text(40,340,'前缀 P',23)
 s.text(480,445,'sum(a[1:4]) = P[4] − P[1] = 10 − 2 = 8',23,TEAL,'middle')
 s.note('P 有 n+1 项，P[0]=0；半开区间 [l,r) 对应 P[r]−P[l]。');s.save()
 s=SVG('sliding-window','滑动窗口：只保留当前有效的连续片段','字符串 abcabcbb 中的无重复窗口依次为 abc、bca、cab；左边界越过重复字符的旧位置。')
 vals=list('abcabcbb')
 for j,(l,r) in enumerate([(0,3),(1,4),(2,5)]):
  y=120+120*j;cells(s,vals,160,y,82,{i:'#dbeafe' for i in range(l,r)});s.rect(155+82*l,y-5,82*(r-l)+6,56,'none',TEAL);s.text(840,y+30,f'[{l},{r})',20,TEAL)
 s.note('新字符重复时，左边界只向右移动；是否能这样维护，取决于问题的单调性。');s.save()
 s=SVG('kmp-overlap','KMP：把已匹配的后缀，重新当作前缀','模式 ababac 中，已匹配 ababa 后遇到不匹配；最长真前后缀 aba 允许保留三个字符继续比较。')
 cells(s,list('ababaX'),200,135,88,{0:'#dbeafe',1:'#dbeafe',2:'#d5f2ee',3:'#d5f2ee',4:'#d5f2ee',5:'#fff0df'},False)
 s.text(35,165,'已读文本',22);cells(s,list('ababac'),200,245,88,{5:'#fff0df'},False);s.text(35,275,'原模式',22)
 cells(s,list('ababac'),376,355,88,{0:'#d5f2ee',1:'#d5f2ee',2:'#d5f2ee'},False);s.text(35,385,'回退后对齐',22)
 s.note('这里 X 表示与 c 不同的字符；先回退 j=3，再继续比较，不预设回退后一定匹配。');s.save()
 s=SVG('trie-prefix','Trie：共享的是前缀路径，终点另做标记','单词 car、cat、dog 共用前缀 ca 或独立分支 do；词尾用双圈标记。')
 pts={0:(480,110),1:(270,205),2:(690,205),3:(270,300),4:(690,300),5:(170,405),6:(370,405),7:(690,405)}
 tree(s,pts,[(0,1),(0,2),(1,3),(2,4),(3,5),(3,6),(4,7)],dict(enumerate(['根','c','d','a','o','r','t','g'])))
 for i in [5,6,7]:s.circle(*pts[i],29,'none',TEAL)
 s.note('car 与 cat 共享 c→a；只有节点存在不代表一个完整单词存在，还要检查词尾标记。');s.save()
 s=SVG('rain-water','接雨水：水位由左右较矮的挡板决定','柱高3,0,2,0,4之间的水位为3，各空隙蓄水3,1,3，总量7。')
 p=Plot(s,75,125,810,300,(0,5),(0,5),'示例 heights=[3,0,2,0,4]',False)
 for i,h in enumerate([3,0,2,0,4]):
  if i in [1,2,3]:p.path([(i,h),(i+1,h),(i+1,3),(i,3)],'#93c5fd',0,'#bfdbfe',True)
  p.path([(i,0),(i+1,0),(i+1,h),(i,h)],INK,2,'#71879b',True);p.label(i+.3,h+.15,str(h))
 p.path([(0,3),(5,3)],BLUE,2,dash='6 5');p.label(1.2,4,'蓄水量 = 3 + 1 + 3 = 7',BLUE)
 s.note('单列水深=max(0,min(leftMax,rightMax)−height)；宽度按每柱 1 计算。');s.save()
 s=SVG('edit-grid','编辑距离：一条路径就是一串编辑操作','将 cat 改为 cut 的编辑距离为1；动态规划网格突出从相同c、替换a为u、相同t的对角路径。')
 a='cat';b='cut';d=[[0]*4 for _ in range(4)]
 for i in range(4):d[i][0]=i;d[0][i]=i
 for i in range(1,4):
  for j in range(1,4):d[i][j]=min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+(a[i-1]!=b[j-1]))
 for i,c in enumerate('∅'+a):
  s.text(160,170+i*70,c,23,INK,'middle');s.text(230+i*70,100,('∅'+b)[i],23,INK,'middle')
  for j,v in enumerate(d[i]):s.rect(200+j*70,130+i*70,60,60,'#d5f2ee' if i==j else '#eef3f8',GRID,4);s.text(230+j*70,170+i*70,v,23,INK,'middle')
 s.text(560,175,'↘ 匹配 / 替换',23,TEAL);s.text(560,250,'↓ 删除源串字符',23);s.text(560,325,'→ 插入目标字符',23);s.text(560,410,'cat → cut：只替换 a 为 u',22,ORANGE)
 s.note('每个格子比较两个前缀；边界行与列代表空串和非空前缀之间的编辑。');s.save()
 s=SVG('matrix-rotation','矩阵旋转：观察元素如何换位置','三乘三矩阵顺时针旋转九十度，左上角1移动到右上角；映射为(i,j)到(j,n-1-i)。')
 a=[[1,2,3],[4,5,6],[7,8,9]];b=[list(r) for r in zip(*a[::-1])]
 for offset,m in [(110,a),(590,b)]:
  for i,row in enumerate(m):
   for j,v in enumerate(row):s.rect(offset+j*80,155+i*80,70,70,'#fff0df' if v==1 else '#dbeafe',GRID);s.text(offset+j*80+35,200+i*80,v,26,ORANGE if v==1 else BLUE,'middle')
 s.line(390,270,535,270,ORANGE,3,arrow=True);s.text(460,235,'顺时针 90°',20,ORANGE,'middle')
 s.note('零基索引：(i,j) → (j,n−1−i)。原地实现可拆成转置，再反转每一行。');s.save()
 s=SVG('interval-merging','合并区间：重叠的是数轴上的覆盖范围','区间[1,3]与[2,6]合并成[1,6]，与[8,10]分开；排序后维护右端点。')
 p=Plot(s,80,125,800,300,(0,12),(0,4),'输入区间与合并结果',False)
 for y,l,r,c in [(3,1,3,BLUE),(2.4,2,6,TEAL),(3,8,10,ORANGE),(1,1,6,TEAL),(1,8,10,ORANGE)]:
  p.path([(l,y),(r,y)],c,12);p.dot(l,y,c=c);p.dot(r,y,c=c);p.label(l,y+.25,f'[{l},{r}]',c)
 s.note('先按左端点排序；闭区间在端点相接时也可合并，半开区间语义需另行约定。');s.save()
 s=SVG('flood-grid','连通区域：上下左右可达，斜对角不算','二值网格中三块陆地用不同颜色标记，四邻接定义下斜对角接触仍是两个区域。')
 grid=[[1,1,0,0,1],[0,1,0,0,1],[0,0,1,0,0],[0,0,1,1,0]]
 for i,row in enumerate(grid):
  for j,v in enumerate(row):
   c=('#dbeafe' if j<2 else '#fff0df' if j==4 else '#d5f2ee') if v else '#eef3f8';s.rect(100+j*75,120+i*75,65,65,c,GRID);s.text(132+j*75,162+i*75,v,22)
 s.text(550,190,'蓝、绿、橙：3 个岛屿',24);s.text(550,270,'邻接规则：上 / 下 / 左 / 右',22);s.text(550,350,'对角接触，不产生连通',22,ORANGE)
 s.note('网格只是图的一种存储方式；DFS、BFS 或并查集都必须使用同一邻接规则。');s.save()
