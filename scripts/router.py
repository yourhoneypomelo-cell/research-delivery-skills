"""Port-aware orthogonal routing on a sparse grid. Coordinates in SVG user units."""
import heapq
import itertools
import math
from bisect import bisect_left

from paperio import require

DIR = {"R": (1,0), "B": (0,1), "L": (-1,0), "T": (0,-1)}
LEAD = 18
CLEAR = 9


def xy(pair):
    require(len(pair) == 2 and all(type(v) in (int,float) and math.isfinite(v) for v in pair),
            "坐标应为两个有限数字")
    return tuple(round(v, 3) for v in pair)


def grow(box, r):
    l,t,x,b = box
    return (l-r,t-r,x+r,b+r)


def overlap(a,b,margin=0):
    return min(a[2],b[2])+margin > max(a[0],b[0]) and min(a[3],b[3])+margin > max(a[1],b[1])


def contains(outer, inner):
    return all(i <= j for i,j in zip(outer[:2],inner[:2])) and all(
        i >= j for i,j in zip(outer[2:],inner[2:]))


def center(box):
    return ((box[0]+box[2])/2, (box[1]+box[3])/2)


def bounds(boxes):
    return tuple(f(z) for f,z in zip((min,min,max,max),zip(*boxes)))


def axis(a,b):
    if a[1] == b[1] and a[0] != b[0]:
        return 0
    if a[0] == b[0] and a[1] != b[1]:
        return 1
    raise ValueError(f"需要非零、正交线段 {a} 到 {b}，改 ports 和 via 或删除 via 自动布线")


def cuts(a,b,box):
    """Open obstacle test for a rectilinear segment."""
    d = axis(a,b)
    return (box[1-d] < a[1-d] < box[3-d] and
            min(max(a[d],b[d]),box[d+2]) > max(min(a[d],b[d]),box[d]))


def segments(p):
    return zip(p,p[1:])


def conflict(a,b,c,d):
    """Return crossing, shared run or close parallel run, including T touches."""
    i,j = axis(a,b),axis(c,d)
    if i != j:
        if (min(a[i],b[i]) <= c[i] <= max(a[i],b[i]) and
                min(c[j],d[j]) <= a[j] <= max(c[j],d[j])):
            return "cross"
    elif min(max(a[i],b[i]),max(c[i],d[i])) > max(min(a[i],b[i]),min(c[i],d[i])):
        gap = abs(a[1-i]-c[1-i])
        if gap < .01:
            return "shared"
        if gap < 7:
            return "close"
    return ""


def shifted(p,side,dist):
    return xy([v+dist*d for v,d in zip(p, DIR[side])])


def port(box,shape,side,offset):
    cx,cy = center(box)
    rx,ry = box[2]-cx, box[3]-cy
    dx,dy = DIR[side]
    u = abs(offset)/(ry if dx else rx)
    f = (1-u*u)**.5 if shape in ("ellipse","circle") else 1-u if shape=="diamond" else 1
    if shape == "pill" and dx:
        return xy([cx+dx*(rx-ry+math.sqrt(ry**2-offset**2)),cy+offset])
    return xy([cx+dx*rx*f+abs(dy)*offset, cy+dy*ry*f+abs(dx)*offset])


def squeeze(points):
    out = []
    for p in points:
        if out and out[-1] == p:
            continue
        if len(out) >= 2:
            u,v = out[-2:]
            if axis(u,v) == axis(v,p):
                require(sum((y-x)*(z-y) for x,y,z in zip(u,v,p)) > 0, "路径回折，请调整端口或间距")
                out.pop()
        out.append(p)
    for a,b in segments(out):
        axis(a,b)
    return out


class Router:
    def __init__(self, boxes, shapes, headers, frames):
        self.box, self.shapes = boxes, shapes
        self.reserved, self.runs, self.caps = {}, [], []
        self.solid = [grow(b,CLEAR) for b in list(boxes.values())+list(headers.values())]
        self.frames = list(frames.values())
        self.rails = [set(),set()]
        for i in (0,1):
            for box in self.solid:
                self.rails[i].update((box[i]-4,box[i+2]+4))
            for box in self.frames:
                self.rails[i].update([box[i]-12, box[i+2]+12])
            lo, hi = min(self.rails[i]), max(self.rails[i])
            self.rails[i].update((lo-18, hi+18))

    def choices(self, key, sides, other, manual):
        box = self.box[key]
        cx,cy = center(box)
        shape = self.shapes[key]
        choices = []
        for side in sides:
            dx,dy = DIR[side]
            room = (box[3]-cy if dx else box[2]-cx)-13
            if shape == "pill" and dy:
                room = min(room,box[2]-cx-(box[3]-cy))
            if shape in ("diamond","circle","ellipse"):
                room = min(room, 21 if shape != "diamond" else 0)
            used = self.reserved.get((key,side),[])
            for offset in (0,18,-18,36,-36,54,-54,72,-72):
                if abs(offset)>room or any(abs(offset-u)<16 for u in used):
                    continue
                p = port(box,shape,side,offset)
                q = shifted(p,side,LEAD)
                if any(cuts(p,q,b) for b in self.solid if b != grow(box,CLEAR)):
                    continue
                if any(b[0]<q[0]<b[2] and b[1]<q[1]<b[3] for b in self.solid):
                    continue
                score = abs(offset)*.36 + len(used)*5
                if (other[0]-cx)*dx+(other[1]-cy)*dy < 0:
                    score += 26
                score += self.penalty(p,q)
                choices.append((key,side,offset,p,q,score))
                if manual or (not used and not offset):
                    break
        require(choices, f"{key} 端口 {sides} 已占用或太近，增大节点或间距，放开 ports")
        return choices

    def penalty(self,a,b):
        cost = 0
        i = axis(a,b)
        lo,hi = sorted((a[i],b[i]))
        other = a[1-i]
        for c,d in self.runs:
            if c[i]==d[i]:
                if lo<=c[i]<=hi and min(c[1-i],d[1-i])<=other<=max(c[1-i],d[1-i]):
                    cost+=540
            elif lo<max(c[i],d[i]) and hi>min(c[i],d[i]):
                gap = abs(other-c[1-i])
                if gap<7:
                    cost += 3000 if gap<.01 else 280
        for box in self.frames:
            inside = lambda p: box[0]<=p[0]<=box[2] and box[1]<=p[1]<=box[3]
            if inside(a)!=inside(b):
                cost += 42
            elif not inside(a) and cuts(a,b,box):
                cost += 84
        return cost

    def find(self, starts, ends):
        rails = []
        for i in (0,1):
            r = self.rails[i].union(c[4][i] for c in starts+ends)
            for a,b in self.runs:
                if a[i] == b[i]:
                    r.update((a[i]-12,a[i]+12))
            for box in self.caps:
                r.update((box[i]-1,box[i+2]+1))
            mid = [(a+b)/2 for a,b in segments(sorted(r)) if b-a > 46]
            rails.append(sorted(r.union(mid)))
        obstacles = self.solid+self.caps
        goal = {c[4]:c for c in ends}
        heap, prev, dist, weights = [], {}, {}, {}
        seq = itertools.count()
        def offer(state,g,parent):
            if g >= dist.get(state, math.inf):
                return
            p = state[0]
            h = min(abs(p[0]-t[0])+abs(p[1]-t[1])+c[5] for t,c in goal.items())
            dist[state] = g
            prev[state] = parent
            heapq.heappush(heap,(g+h,next(seq),g,state))
        for first in starts:
            offer((first[4],first[1]),first[5],first)
        best, winner = math.inf,None
        while heap:
            total,_,g,state = heapq.heappop(heap)
            if total >= best:
                break
            if dist[state] < g:
                continue
            p,last = state
            if p in goal:
                end = goal[p]
                if end[1]!=last:
                    val = g+end[5]+(0 if axis(end[3],end[4]) == int(last in "TB") else 32)
                    if val < best:
                        best,winner = val,state
            for k, (dx,dy) in DIR.items():
                if (dx+DIR[last][0],dy+DIR[last][1]) == (0,0):
                    continue
                i = int(bool(dy))
                a = rails[i]
                j = bisect_left(a,p[i])+dx+dy
                if j < 0 or j >= len(a):
                    continue
                q = (p[0],a[j]) if i else (a[j],p[1])
                key = (min(p,q),max(p,q))
                if key not in weights:
                    weights[key] = math.inf if any(cuts(p,q,o) for o in obstacles) else abs(p[i]-q[i])+self.penalty(p,q)
                offer((q,k),g+weights[key]+(0 if k==last else 32),state)
        require(winner, "找不到安全通道，请拉开节点、分区或调整 ports")
        end = goal[winner[0]]
        path = [end[3]]
        while len(winner) == 2:
            path.append(winner[0])
            winner = prev[winner]
        return winner,end,squeeze([winner[3]]+path[::-1])

    def route(self, edge):
        a,b = edge["from"],edge["to"]
        sides = edge.get("ports","**" if a!=b else "RT")
        require(len(sides)==2 and set(sides)<=set("RLBT*"),"ports 使用 R L B T 或 *")
        if a==b:
            require("*" not in sides and sides[0]!=sides[1],"自环请指定两个不同端口")
        manual = bool(edge.get("via"))
        opts = [self.choices(k, s if s!="*" else "RBLT", center(self.box[other]), manual)
                for k,s,other in ((a,sides[0],b),(b,sides[1],a))]
        if manual:
            require("*" not in sides, "via 还需明确 ports")
            start,end = [v[0] for v in opts]
            path = squeeze([start[3],*[xy(p) for p in edge["via"]],end[3]])
        else:
            start,end,path = self.find(*opts)
        for item,other in ((start,path[1]),(end,path[-2])):
            k,s,off,p,q,_ = item
            require(math.dist(p,other)>=LEAD and shifted(p,s,math.dist(p,other))==other,
                    f"{edge['id']} 在 {k} 引线过短或指向内部，调整端口或增加间距")
            self.reserved.setdefault((k,s),[]).append(off)
            tip = shifted(p,s,7)
            self.caps.append(grow((*tip,*tip),10))
        for u,v in segments(path):
            self.runs.append((u,v))
        return dict(points=path, ports=start[1]+end[1], offsets=[start[2],end[2]])


def place_label(route, size, boxes, runs, override=None):
    w,h = size
    def rect(x,y):
        return xy([x-w/2,y-h/2])+xy([x+w/2,y+h/2])
    if override is not None:
        return rect(*xy(override))
    candidates = []
    for a,b in segments(route):
        dx = axis(a,b) == 0
        for f in (.5,.32,.68,.2,.8):
            x,y = tuple(u+(v-u)*f for u,v in zip(a,b))
            for sign in ((-1,1) if dx else (1,-1)):
                for delta in (7,15,24):
                    box = rect(x if dx else x+sign*(w/2+delta),y+sign*(h/2+delta) if dx else y)
                    bad = sum(overlap(box,r,3) for r in boxes)+sum(cuts(p,q,grow(box,3)) for p,q in runs)
                    score = bad*10000+delta+abs(.5-f)*18+max(0,(w if dx else h)+16-math.dist(a,b))*.3
                    candidates.append((score,box))
    return min(candidates,key=lambda c:c[0])[1]
