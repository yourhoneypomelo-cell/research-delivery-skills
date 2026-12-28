"""Reverse a single open SVG subpath, preserving its geometry and reversing curve tangents."""
import re
from chart import require, NUM, number


def pair(s):
    vals = numbers(s)
    require(len(vals)%2==0 and len(vals)>=4,"points 坐标应成对")
    return list(zip(vals[::2],vals[1::2]))


def numbers(s):
    require(not re.sub(NUM,"",s).strip(", \t\r\n"), "需要无单位的 SVG 局部坐标")
    return [number(x,"path") for x in re.findall(NUM,s)]


def string(pt):
    return " ".join(format(q,".14g") for q in pt)


def curve(d):
    # Normalize relative, repeated and smooth commands, then reverse segments.
    cmd = r"[MmLlHhVvCcSsQqTtAa]"
    require(not re.sub(cmd+"|"+NUM,"",d).strip(", \t\r\n"), "只反转单条开放路径，请拆开多段或闭合路径")
    seq = re.findall(cmd+"|"+NUM,d)
    require(seq and seq[0] in ("M","m"), "path 缺少起点 M")
    i,pt,first,prev,ctrl = 0,(0.,0.),None,None,None
    lines = []
    while i<len(seq):
        if re.fullmatch(cmd,seq[i]):
            k = seq[i]
            i+=1
        K = k.upper()
        length = dict(M=2,L=2,H=1,V=1,C=6,S=4,Q=4,T=2,A=7)[K]
        vals = [number(u,"path") for u in seq[i:i+length]]
        require(len(vals)==length,"path 参数不完整")
        i+=length
        x,y = pt
        bx,by = pt if k.islower() else (0,0)
        def point(j):
            return vals[j]+bx,vals[j+1]+by
        def reflect(mode):
            return (2*x-ctrl[0],2*y-ctrl[1]) if prev==mode else pt
        if K=="M":
            require(first is None,"不反转多子路径")
            pt = first = point(0)
            k = "l" if k=="m" else "L"
            continue
        if K=="H":
            end = vals[0]+bx,y
        elif K=="V":
            end = x,vals[0]+by
        else:
            end = point(-2)
        if K in ("C","S"):
            c1 = point(0) if K=="C" else reflect("C")
            ctrl = point(-4)
            inverse = "C "+string(ctrl)+" "+string(c1)
            prev = "C"
        elif K in ("Q","T"):
            ctrl = point(0) if K=="Q" else reflect("Q")
            inverse = "Q "+string(ctrl)
            prev = "Q"
        elif K=="A":
            rx,ry,theta,large,sweep = vals[:5]
            require(rx>=0 and ry>=0 and large in (0,1) and sweep in (0,1),"请展开 A 的弧参数")
            inverse = "A "+string([rx,ry,theta,large,1-sweep])
            prev = "A"
        else:
            inverse = "L"
            prev = "L"
        lines.append(inverse+" "+string(pt))
        pt = end
    require(lines and pt!=first,"路径无长度或首尾相同")
    return "M "+string(pt)+" "+" ".join(reversed(lines)), first,pt


def reverse(node):
    attr,tag = node["attrs"],node["tag"]
    require(tag in ("line","path","polyline"),"reverse 只适用于开放的 line/path/polyline")
    if tag=="line":
        old = [tuple(number(attr.get(k+v,0),"line") for k in ("x","y")) for v in "12"]
        require(old[0]!=old[1],"退化直线")
        return {key+str(i+1):format(pt[j],".14g") for i,pt in enumerate(old[::-1])
                for j,key in enumerate("xy")}, old
    if tag=="polyline":
        p = pair(attr["points"])
        require(p[0]!=p[-1],"闭合 polyline 请人工指定方向")
        return {"points":" ".join(map(string,reversed(p)))},[p[0],p[-1]]
    changed,a,b = curve(attr["d"])
    return {"d":changed},[a,b]
