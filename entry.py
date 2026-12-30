"""Linecraft. A population-only sketch of connected passenger rail lines."""
import json
import math
import sys
import os

for thread_env in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[thread_env] = "1"

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from scipy.sparse.csgraph import floyd_warshall

# With 50 m samples along a line, a point slightly inside 1 km is reliably reached.
REACH = 0.9990
D2 = REACH * REACH


def segment_hits(xy, start, end):
    """Indices of the grid cells in the capsule around a single segment."""
    dx, dy = end - start
    r = max(1e-15, dx * dx + dy * dy)
    x = xy[:, 0] - start[0]
    y = xy[:, 1] - start[1]
    u = np.clip((x * dx + y * dy) / r, 0., 1.)
    return np.flatnonzero((x - u * dx)**2 + (y - u * dy)**2 <= D2)


def ring(cost, root):
    """Nearest-neighbour loop with ordinary 2-opt cleanup."""
    n = len(cost)
    left = np.ones(n, dtype=bool)
    tour = [int(root)]
    left[root] = False
    while len(tour) < n:
        p = int(np.argmin(np.where(left, cost[tour[-1]], np.inf)))
        left[p] = False
        tour.append(p)
    i, j = np.triu_indices(n, 2)
    p = np.asarray(tour)
    for _ in range(n * 3):
        q = np.roll(p, -1)
        gain = cost[p[i],q[i]] + cost[p[j],q[j]] - cost[p[i],p[j]] - cost[q[i],q[j]]
        best = np.argmax(gain)
        if gain[best] < 1.e-8:
            break
        a,b = i[best]+1, j[best]+1
        p[a:b] = p[a:b][::-1]
    return sorted((min(int(a),int(b)),max(int(a),int(b))) for a,b in zip(p,np.roll(p,1)))


def directness(c, paths):
    n = len(c)
    i,j = np.triu_indices(n, 1)
    return float(np.mean(paths[i,j]/c[i,j]))


class City:
    def __init__(self, raw):
        self.P = np.array(raw['peaks'],dtype=float)
        people = np.asarray(raw['people'],dtype=float)
        self.X = np.ascontiguousarray(people[:,:2])
        self.mass = float(people[:,2].sum()) / 1e6
        self.W = people[:,2]/people[:,2].sum()
        self.tree = cKDTree(self.X)
        self.D = cdist(self.P,self.P)
        self.n = len(self.P)
        self.nearest = cKDTree(self.P).query(self.X)[0]
        self.radius = np.linalg.norm(self.X,axis=1)
        self.memo = {}

    def covers(self,a,b):
        k = min(a,b),max(a,b)
        if k not in self.memo:
            self.memo[k] = segment_hits(self.X,self.P[a],self.P[b])
        return self.memo[k]

    def loops(self, count):
        unique = {}
        for r in range(self.n):
            edges=ring(self.D,r)
            key=tuple(edges)
            if key in unique:
                continue
            covered=np.unique(np.concatenate([self.covers(a,b) for a,b in edges]))
            length=sum(self.D[a,b] for a,b in edges)
            cost=length*(1-.37*self.W[covered].sum())
            unique[key]=cost
        return sorted(unique,key=unique.get)[:count]

    def main_lines(self, loop, target=1.317):
        """Insert chords which save the most passenger detour per km built."""
        links = list(loop)
        n=len(self.P)
        g=np.zeros((n,n))
        served=self.nearest<=REACH
        for u,v in links:
            g[u,v]=g[v,u]=self.D[u,v]
            served[self.covers(u,v)]=True
        dist=floyd_warshall(g,directed=False)
        a,b=np.triu_indices(n,1)
        pair_weight=1/np.maximum(self.D[a,b],1e-4)
        for _ in range(n):
            detour=float(np.mean(dist[a,b]*pair_weight))
            if detour<=target:
                break
            candidates=np.where(dist[a,b]>self.D[a,b]*1.24)[0]
            if not len(candidates):
                break
            # Rank longer shortcuts and short local connections side by side.
            score=(dist[a,b]-self.D[a,b])/(.6+self.D[a,b]**.84)
            r=candidates[np.argsort(-score[candidates],kind='stable')[:138]]
            u,v=a[r],b[r]
            through=dist[u,:,None]+dist[v,None,:]+self.D[u,v,None,None]
            reduced=np.maximum(0,dist[a,b]-np.minimum(through[:,a,b],through[:,b,a]))
            gain=(reduced*pair_weight).mean(axis=1)
            weights=self.W*(~served)
            added=np.array([weights[self.covers(int(i),int(j))].sum() for i,j in zip(u,v)])
            merit=(gain+.73*added)/(self.D[u,v]+.75)
            i=int(np.argmax(merit))
            h,k=int(u[i]),int(v[i])
            links.append((h,k))
            dist=np.minimum(dist,np.minimum(through[i],through[i].T))
            served[self.covers(h,k)]=True
        return links


def encode(nodes,links,n):
    return {'nodes':[[float(x),float(y)] for x,y in nodes],
            'links':[[int(a),int(b)] for a,b in links], 'peaks':list(range(n))}


def covered_by(A,B,X):
    """One row per candidate line, one column per local population cell."""
    dx=(B[:,0]-A[:,0])[:,None]
    dy=(B[:,1]-A[:,1])[:,None]
    x=X[:,0]-A[:,0,None]
    y=X[:,1]-A[:,1,None]
    u=np.clip((x*dx+y*dy)/np.maximum(1.e-15,dx*dx+dy*dy),0,1)
    return (x-u*dx)**2+(y-u*dy)**2 <= D2


def sample_ends(anchors, targets, radius=.996):
    diff=anchors-targets
    norm=np.maximum(np.linalg.norm(diff,axis=1),1e-10)
    return targets+diff*(radius/norm)[:,None]


class Layout:
    def __init__(self,m,edges):
        self.m=m
        self.nodes=list(m.P)
        self.edges=set(edges)
        self.counts=np.zeros(len(m.X),dtype=int)
        self.segments={}
        self.parent={}
        self.room={}
        for ab in edges:
            a,b=ab
            self.parent[ab]=ab
            self.room[ab]=.107*m.D[a,b]
            ids=m.covers(a,b)
            self.segments[ab]=ids
            self.counts[ids]+=1
        self.reach=m.W[self.counts>0].sum()

    def length(self):
        return sum(math.dist(self.nodes[a],self.nodes[b]) for a,b in sorted(self.edges))

    def as_net(self):
        return encode(self.nodes,sorted(self.edges),self.m.n)

    def add(self,a,b,parent=None):
        n=(a,b)
        self.edges.add(n)
        self.parent[n]=parent
        x,y=self.nodes[a],self.nodes[b]
        ids=segment_hits(self.m.X,x,y)
        self.segments[n]=ids
        self.reach+=self.m.W[ids[self.counts[ids]==0]].sum()
        self.counts[ids]+=1

    def break_line(self,k,pt):
        a,b=k
        self.edges.remove(k)
        p=self.parent.pop(k)
        subset=self.segments.pop(k)
        self.counts[subset]-=1
        self.reach-=self.m.W[subset[self.counts[subset]==0]].sum()
        t=len(self.nodes)
        self.nodes.append(pt)
        self.add(a,t,p)
        self.add(t,b,p)
        return t

    def curve(self,k,threshold):
        A,B=(self.nodes[i] for i in k)
        length=math.dist(A,B)
        par=self.parent[k]
        max_add=self.room.get(par,1.75)
        if length<.27 or max_add<.0006:
            return
        near=np.array(self.m.tree.query_ball_point((A+B)*.5,length*.5+2.65,return_sorted=True),int)
        m=self.m
        X=m.X[near]
        t=np.clip(((X-A)@(B-A))/(length*length),0,1)
        anchor=A+t[:,None]*(B-A)
        dist=np.linalg.norm(anchor-X,axis=1)
        idx=np.flatnonzero((self.counts[near]==0)&(dist>REACH)&(dist<2.62))
        if not len(idx):
            return
        unit=(anchor[idx]-X[idx])/dist[idx,None]
        normal=np.column_stack((-unit[:,1],unit[:,0]))
        q=X[idx]
        # Pull a line just far enough toward clusters at the edge of the catchment.
        points=np.vstack([q+r*unit+h*normal for r,h in
                          ((.997,0),(.924,0),(.69,0),(.32,0),(.989,.13),(.989,-.13),(.947,.31),(.947,-.31))])
        extra=np.linalg.norm(points-A,axis=1)+np.linalg.norm(points-B,axis=1)-length
        allow=(extra<max_add)&(extra<length*.5)&(extra>1.e-7)&(np.max(abs(points),axis=1)<30.49)
        if not np.any(allow):
            return
        points=points[allow]
        extra=extra[allow]
        original=(dist<=REACH)
        marginal=m.W[near]*(self.counts[near]<=original.astype(int))
        hits=covered_by(A[None,:],points,X)|covered_by(points,B[None,:],X)
        gain=hits@marginal-original@marginal
        merit=gain/(extra+.009)
        best=int(merit.argmax())
        if merit[best]>threshold:
            self.break_line(k,points[best])
            if par is not None:
                self.room[par]-=extra[best]

    def densify(self,goal,thresholds):
        for threshold in thresholds:
            if self.reach>=goal:return
            # Long spans have more freedom to bend at little cost.
            for k in sorted(self.edges,key=lambda z:(-math.dist(self.nodes[z[0]],self.nodes[z[1]]),z)):
                self.curve(k,threshold)
                if self.reach>=goal:return


    def spurs(self,goal):
        """Add feeders to the most people per km of new track."""
        m=self.m
        if self.reach>=goal:return
        if not hasattr(m,"contacts"):m.contacts=catchment_pairs(m)
        a,b,first,second=m.contacts
        order=np.argsort(m.X[:,1],kind='stable')
        sy=m.X[order,1]
        for iteration in range(95):
            if self.reach>=goal:break
            lines=sorted(self.edges)
            service,ids,U,dif,length=index_lines(self.nodes,lines)
            available=np.flatnonzero(self.counts==0)
            if not len(available):break
            dist,hit=service.query(m.X[available])
            value=m.W[available]/np.maximum(.20,dist-.95)
            top=np.argsort(-value,kind='stable')[:450]
            target=m.X[available[top]]
            span=ids[hit[top]]
            v=dif[span]
            frac=np.clip(((target-U[span])*v).sum(axis=1)/np.maximum(1e-12,length[span]**2),0.,1.)
            closest=U[span]+frac[:,None]*v
            single=sample_ends(closest,target,.998)
            chosen=np.zeros(len(m.W),bool)
            chosen[available[top]]=True
            use=(chosen[a]|chosen[b])&((self.counts[a]+self.counts[b])==0)
            end=np.vstack([single,first[use],second[use]])
            dist,hit=service.query(end)
            edge=ids[hit]
            along=np.clip(((end-U[edge])*dif[edge]).sum(1)/np.maximum(length[edge]**2,1.e-12),0,1)
            along=np.where(along*length[edge]<.025,0,np.where((1-along)*length[edge]<.025,1,along))
            anchors=U[edge]+along[:,None]*dif[edge]
            distance=np.linalg.norm(end-anchors,axis=1)
            good=(distance>.032)&(np.max(abs(end),axis=1)<30.49)
            ix=np.flatnonzero(good)
            if not len(ix):break
            gain=batch_gain(m.X,m.W,self.counts,anchors[ix],end[ix],sy,order)
            rank=gain/(distance[ix]+.017)
            best=rank.max()
            if best<=0:break
            k=0
            for idx in np.argsort(-rank,kind='stable'):
                if self.reach>=goal or k>=9:break
                if rank[idx]<best*.58:break
                t=ix[idx]
                line=lines[edge[t]]
                if line not in self.edges:continue
                impact=segment_hits(m.X,anchors[t],end[t])
                actual=m.W[impact[self.counts[impact]==0]].sum()
                if actual<=0 or actual<.965*gain[idx]:continue
                if along[t]==0:base=line[0]
                elif along[t]==1:base=line[1]
                else:base=self.break_line(line,anchors[t])
                at=len(self.nodes)
                self.nodes.append(end[t])
                self.add(base,at)
                k+=1
            if not k:break


# Regular loops, relinks and small changes to remove excess trunk length.
import random
from numba import njit
from scipy.sparse.csgraph import minimum_spanning_tree


@njit
def route_stats(edges,D,loss,starts,cells,pop,flow):
    """Standard bridge accounting and passenger trip lengths on the trunk graph."""
    n=len(D)
    adj=np.empty((n,n),np.int64)
    degree=np.zeros(n,np.int64)
    length=0.
    for edge in edges:
        a=edge//n
        b=edge%n
        adj[a,degree[a]]=b
        adj[b,degree[b]]=a
        degree[a]+=1
        degree[b]+=1
        length+=D[a,b]
    if degree.min()==0:
        return (1.e6,0.,0.,0.,0.,0.)
    prev=np.full(n,-1,np.int64)
    enter=np.zeros(n,np.int64)
    low=np.zeros(n,np.int64)
    cut=0.
    p=0
    num=1
    enter[0]=1
    low[0]=1
    while p!=-1:
        if degree[p]==0:
            t=prev[p]
            if t>=0:
                if low[p]>enter[t]:
                    cut+=D[p,t]
                low[t]=min(low[p],low[t])
            p=t
            continue
        degree[p]-=1
        q=adj[p,degree[p]]
        if q==prev[p]:
            continue
        if enter[q]:
            low[p]=min(low[p],enter[q])
        else:
            prev[q]=p
            p=q
            num+=1
            enter[p]=num
            low[p]=num
    if num!=n:
        return (1.e6,0.,0.,0.,0.,0.)
    walk=np.full((n,n),1.e6)
    for i in range(n):
        walk[i,i]=0.
    reached=np.zeros(len(pop),np.uint8)
    coverage=0.
    for edge in edges:
        a=edge//n
        b=edge%n
        walk[a,b]=D[a,b]
        walk[b,a]=D[a,b]
        for it in range(starts[edge],starts[edge+1]):
            j=cells[it]
            if not reached[j]:
                reached[j]=1
                coverage+=pop[j]
    for k in range(n):
        for i in range(n):
            reach=walk[i,k]
            if reach<1.e6:
                for j in range(n):
                    walk[i,j]=min(walk[i,j],reach+walk[k,j])
    average,centre,slow=0.,0.,0.
    for i in range(n):
        for j in range(i):
            ratio=walk[i,j]*loss[i,j]
            average+=ratio
            centre+=ratio*flow[i,j]
            slow+=max(0.,ratio-2.1)**2
    pairs=n*(n-1)*.5
    return length,coverage,average/pairs,centre,cut,slow/pairs


def trunk_data(m):
    n=m.n
    d=m.D
    loss=1./(d+np.eye(n))
    p=np.arange(n)
    radial=np.linalg.norm(m.P,axis=1)
    central=(.45+.55*np.exp(-radial/15.))*(1-.45*p/n)
    flow=central[:,None]*central[None,:]
    flow=flow/np.tril(flow,-1).sum()
    lookup=[0]
    combined=[]
    for a in range(n):
        for b in range(n):
            if a<b:
                combined.extend(m.covers(a,b))
            lookup.append(len(combined))
    return (d,loss,np.array(lookup,dtype=np.int64),np.array(combined,dtype=np.int64),m.W.copy(),flow)


def improve(m,base,data,allow=0.,direct=1.33,cover_price=240.,steps=13000,seed=14071):
    """Anneal small neighbourhood changes while every peak stays connected."""
    rng=random.Random(seed)
    n=m.n
    D=m.D
    def code(a,b):
        return a*n+b if a<b else b*n+a
    near=np.argsort(D,axis=1,kind='stable')[:,1:min(n,12)].tolist()
    proposals=[code(i,j) for i in range(n) for j in near[i]]
    scale=max(1.,sum(D[a,b] for a,b in base))
    def evaluate(s):
        res=route_stats(np.asarray(s,np.int64),*data)
        length,cover,allpairs,centre,cut,slow=res
        if length>1.e5:return 1.e9,res
        bypass=max(allpairs,.7*centre+.3*allpairs)
        value=(length-cover_price*cover+scale*(.23*(bypass-direct)+
               5.*max(0.,bypass-direct)+.14*slow)+
               .06*cut+1.33*max(0.,cut-allow))
        return value,res

    current=sorted(set(code(a,b) for a,b in base))
    energy,vals=evaluate(current)
    best=current
    best_value=energy
    best_item=vals
    for step in range(steps):
        t=step/steps
        temp=scale*(.012*(.003**t))
        size=len(current)
        x=rng.randrange(size)
        a,b=divmod(current[x],n)
        proposal=current.copy()
        typ=rng.random()
        if typ<.14:
            proposal[x]=proposal[-1]
            proposal.pop()
        elif typ<.28:
            addition=rng.choice(proposals)
            if addition in current:continue
            proposal.append(addition)
        elif typ<.7:
            if rng.random()<.5:a,b=b,a
            k=rng.randrange(3 if n>3 else n-1) if rng.random()<.5 else rng.randrange(len(near[a]))
            z=near[a][k]
            if z==b:continue
            link=code(z,b) if rng.random()<.77 else code(a,z)
            if link in current:continue
            proposal[x]=link
        elif typ<.84:
            link=rng.choice(proposals)
            if link in current:continue
            proposal[x]=link
        else:
            y=rng.randrange(size)
            c,d=divmod(current[y],n)
            if a==c or a==d or b==c or b==d:continue
            if rng.random()<.5:c,d=d,c
            p,q=code(a,c),code(b,d)
            if p in current or q in current:continue
            proposal[x]=p
            proposal[y]=q
        value,info=evaluate(proposal)
        if value<energy or (value<1.e8 and rng.random()<math.exp((energy-value)/temp)):
            energy=value
            current=proposal
            if value<best_value:
                best_value=value
                best=proposal
                best_item=info
    return [divmod(z,n) for z in sorted(best)],best_item


def catchment_pairs(m):
    """Meeting points of the walking circles of two neighbouring grid cells."""
    radius=.9984
    pairs=m.tree.query_pairs(2.*radius,output_type="ndarray")
    pairs=pairs[np.lexsort((pairs[:,1],pairs[:,0]))]
    a,b=pairs.T
    mid=.5*(m.X[a]+m.X[b])
    v=m.X[a]-m.X[b]
    width=(v*v).sum(axis=1)
    tilt=np.column_stack((-v[:,1],v[:,0]))
    factor=np.sqrt(np.maximum(0.,radius**2/np.maximum(1e-10,width)-.25))
    return a,b,mid+factor[:,None]*tilt,mid-factor[:,None]*tilt


@njit
def batch_gain(xy,w,served,A,B,sy,order):
    """Exact catchment gained by a feeder, using a horizontal range index."""
    out=np.zeros(len(A))
    for i in range(len(A)):
        x,y=A[i]
        dx,dy=B[i,0]-x,B[i,1]-y
        size=dx*dx+dy*dy
        if size<1.e-10:
            continue
        lo=x+min(0.,dx)-1.
        hi=x+max(0.,dx)+1.
        beg=np.searchsorted(sy,y+min(0.,dy)-1.)
        end=np.searchsorted(sy,y+max(0.,dy)+1.,side='right')
        score=0.
        for z in range(beg,end):
            k=order[z]
            if served[k] or xy[k,0]<lo or xy[k,0]>hi:
                continue
            ex=xy[k,0]-x
            ey=xy[k,1]-y
            t=max(0.,min(1.,(ex*dx+ey*dy)/size))
            if (ex-t*dx)**2+(ey-t*dy)**2<=D2:
                score+=w[k]
        out[i]=score
    return out


def index_lines(nodes,edges,step=.24):
    points=np.asarray(nodes)
    links=np.asarray(edges)
    start,end=points[links[:,0]],points[links[:,1]]
    diff=end-start
    length=np.linalg.norm(diff,axis=1)
    parts=np.maximum(1,np.ceil(length/step).astype(int))
    ids=np.repeat(np.arange(len(start)),parts)
    frac=(np.arange(len(ids))-np.repeat(np.cumsum(parts)-parts,parts)+.5)/parts[ids]
    samples=start[ids]+diff[ids]*frac[:,None]
    return cKDTree(samples),ids,start,diff,length


def plan(u):
    # Combine three different service requirements. Dense cores reward
    # walkable coverage. In a group of large towns, residents near
    # secondary centres may need similar access despite a weaker core.
    # At the urban fringe allow more transfers before laying extra track.
    def ramp(x, lo, hi):
        return max(0.0, min(1.0, (float(x) - lo) / (hi - lo)))

    m = u.mass
    pop = u.W
    radius = u.radius
    inner = float(pop[radius < 17].sum())
    core = ramp(pop[radius < 10].sum(), .34, .58)
    density = ramp(pop @ pop * 1000.0, .79, 1.27)
    size = ramp(m, 2.75, 6.25)
    town = float(pop[u.nearest <= 2.].sum())
    hubs = ramp(town, .29, .395)
    centre = min(.751, .575 + .165 * size + .024 * core + .158 * density)
    centre = min(centre, .755 - .069 * size * ramp(density, .55, 1.0))
    ordinary = .519 + .090 * size
    central = ramp(inner, .45, .685)
    coverage = (1.0 - central) * ordinary + central * centre
    suburbs = ramp(m, 5.5, 11.5) * hubs * ramp(inner, .405, .49)
    coverage = max(coverage, .53 + .210 * suburbs)
    coverage *= .74 + .26 * ramp(town, .29, .36)
    coverage = max(coverage, .486)
    heavy = max(central, suburbs)
    limit = max(1.359 + .106 * ramp(6.0-m, 0., 3.1), 1.466 - .085 * heavy)
    limit = min(limit, 1.446 - .088 * ramp(m, 8., 15.))
    cut = max(.208 * ramp(4.6-m, 0., 1.75), .092 * (1.0-heavy))
    # In big conurbations surrounded by several nearby centres, take
    # the extra time to reach residents between and beyond those centres.
    # Bring the average journey closer to a straight line as well.
    metro = ramp(m, 6., 10.) * ramp(inner, .515, .615) * ramp(town, .39, .456)
    metro *= 1.-ramp(density, .8, 1.4)
    coverage = max(coverage, .526 + .293 * metro)
    limit = min(limit, 1.48 - .14*metro)
    # Small town systems with widely spaced peaks benefit from
    # cross-links. A single expensive break could isolate many towns.
    local = ramp(3.9-m, .45, 1.32) * ramp(.57-town, .035, .125)
    coverage = max(coverage, .50 + .17 * local)
    cut = min(cut, .23 * (1.-local))
    # Short catchments built around a compact centre, or a continuous
    # built-up region with many millions of residents outside the core,
    # both call for an additional budget for feeder links.
    hub = ramp(inner,.60,.745) * ramp(pop[radius < 10].sum(),.36,.525)
    hub *= ramp(.605-town,.047,.096)
    belt = ramp(m,16.,24.)
    coverage = max(coverage,.54 + .166*hub,.52 + .292*belt)
    cut *= 1.-belt
    # When almost all residents in a smaller system are clustered
    # around a common centre, save track by allowing transfers there.
    spokes = ramp(4.-m,.12,1.2) * ramp(town,.415,.54) * ramp(inner,.485,.72)
    coverage = max(.5,coverage-.034*spokes*ramp(.67-coverage,.04,.10))
    cut = cut + .036*spokes
    # A broad spread of low-density neighbourhoods makes a single
    # broken radial costly. Share trunks and preserve a second exit.
    dispersed = ramp(.81-pop@pop*1000., .071, .17)*ramp(5.2-m, .68, 1.78)
    cut *= 1. - dispersed
    coverage = max(coverage, .501 + .163*dispersed)
    coverage += .022 * ramp(.52-town,.032,.11) * ramp(m,1.8,3.5) * (1.-size)
    # Extra feeder service is cheap in a very compact inner region.
    concentration = ramp(pop@pop*1000., 1.18, 1.54)*ramp(inner,.56,.68)
    coverage = max(coverage, .56+.231*concentration)
    return coverage, cut, limit-.018+.049*spokes

@njit
def serves(a,b,p):
    x,y=p[0]-a[0],p[1]-a[1]
    dx,dy=b[0]-a[0],b[1]-a[1]
    r=min(1.,max(0.,(x*dx+y*dy)/max(dx*dx+dy*dy,1e-15)))
    return (x-r*dx)**2+(y-r*dy)**2<=D2


@njit
def relax(X,pos,links,n,rosette,slack,W,goal,exchange,exposed):
    """Shorten bends and branches with a population budget. Keep all the peaks fixed."""
    N=len(pos)
    E=len(links)
    P=len(X)
    degree=np.zeros(N,np.int64)
    for a,b in links:
        degree[a]+=1
        degree[b]+=1
    edges=np.full((N,degree.max()),-1,np.int64)
    ns=np.empty_like(edges)
    count=np.zeros(P,np.int64)
    hit=np.zeros((E,P),np.uint8)
    degree[:]=0
    for i in range(E):
        a,b=links[i]
        for g,h in ((a,b),(b,a)):
            edges[g,degree[g]]=i
            ns[g,degree[g]]=h
            degree[g]+=1
        for j in range(P):
            if serves(pos[a],pos[b],X[j]):
                hit[i,j]=1
                count[j]+=1
    # Trace the peak-free twigs, so moving them can never slow a peak-to-peak trip.
    left=degree.copy()
    spine=np.ones(E,np.uint8)
    for i in range(n,N):
        g=i
        while g>=n and left[g]==1:
            for t in range(degree[g]):
                e=edges[g,t]
                if spine[e]:
                    h=ns[g,t]
                    spine[e]=0
                    left[g]-=1
                    left[h]-=1
                    g=h
                    break
    must=np.empty(P,np.int64)
    options=np.empty((len(rosette)+3,2))
    limit=np.zeros(N)
    for i in range(n,N):
        for t in range(degree[i]):
            if spine[edges[i,t]]:
                a,b=pos[i],pos[ns[i,t]]
                limit[i]+=math.hypot(a[0]-b[0],a[1]-b[1])
        limit[i]*=1.+slack
    # Each curved line can trade cells at the margin. Use population
    # weights, with a hard floor on the total share served. Before
    # testing exchanges, remove gratuitous bends at no cost to riders.
    nearby=np.empty(P,np.int64)
    # To swap service between corridors, let a bend make a small
    # investment in new coverage. The least efficient existing legs
    # can then be shortened while keeping the same network-wide floor.
    lowest=0.
    at_risk=0.
    for e in range(E):
        a,b=links[e]
        r=math.hypot(pos[a,0]-pos[b,0],pos[a,1]-pos[b,1])
        lowest+=r
        if exposed[e]:at_risk+=r
    ceiling=at_risk/max(.001,lowest)+.0025
    prices=(.21,.30,.50,.78,1.2,1.6,1.85,.95,.64,.33,.21,.12,.045,0.,0.)
    price_scale=lowest/max(.34,goal)
    winning=pos.copy()
    for step in range(3 if exchange else 0,3+len(prices) if exchange else 10):
        price=prices[step-3]*price_scale if exchange else 0.
        mass=0.
        for j in range(P):
            if count[j]>0:mass+=W[j]
        floor=min(mass,goal+.000012)

        for ii in range(n,N):
            i=ii if step%2==0 else N+n-1-ii
            d=degree[i]
            if d==0:continue
            w=0
            # Remove the incident segments temporarily and list the new gaps.
            for t in range(d):
                e=edges[i,t]
                for j in range(P):
                    if hit[e,j]:
                        count[j]-=1
                        if count[j]==0:
                            must[w]=j
                            w+=1
            x,y=pos[i]
            near=0
            if step>=3:
                # A trial within one kilometre of the old junction can
                # add new cells at most two kilometres from its old arms.
                for j in range(P):
                    if count[j]!=0:continue
                    dx,dy=X[j,0]-x,X[j,1]-y
                    for t in range(d):
                        a,b=pos[ns[i,t]]
                        ex,ey=a-x,b-y
                        u=min(1.,max(0.,(dx*ex+dy*ey)/max(1.e-12,ex*ex+ey*ey)))
                        if (dx-u*ex)**2+(dy-u*ey)**2<4.00001:
                            nearby[near]=j
                            near+=1
                            break
            now=0.
            for j in range(w):now+=W[must[j]]
            slack_mass=max(mass-floor,0.) if step>=3 else 0.
            record=0.
            backbone=0.
            exposed_here=0.
            mx=my=scale=0.
            for t in range(d):
                u,v=pos[ns[i,t]]
                r=math.hypot(x-u,y-v)
                record+=r
                if spine[edges[i,t]]:backbone+=r
                if exposed[edges[i,t]]:exposed_here+=r
                a=1./max(.001,r)
                scale+=a
                mx+=a*u
                my+=a*v
            options[0,0]=mx/scale
            options[0,1]=my/scale
            if d==2:
                a,b=pos[ns[i,0]],pos[ns[i,1]]
                dx,dy=b[0]-a[0],b[1]-a[1]
                h=min(.99,max(.01,((x-a[0])*dx+(y-a[1])*dy)/max(dx*dx+dy*dy,1e-12)))
                options[0,0]=a[0]+h*dx
                options[0,1]=a[1]+h*dy
            for h in range(2):
                options[1,h]=.5*(pos[i,h]+options[0,h])
                options[2,h]=.85*pos[i,h]+.15*options[0,h]
            for k in range(len(rosette)):
                options[k+3,0]=x+rosette[k,0]
                options[k+3,1]=y+rosette[k,1]
            best=-1
            objective=record
            for k in range(len(options)):
                px,py=options[k]
                if max(abs(px),abs(py))>=30.49:continue
                length=0.
                along=0.
                affected=0.
                for t in range(d):
                    u,v=pos[ns[i,t]]
                    rr=math.hypot(px-u,py-v)
                    if rr<.004:
                        length=1e9
                        break
                    length+=rr
                    if spine[edges[i,t]]:along+=rr
                    if exposed[edges[i,t]]:affected+=rr
                # Spend the available track budget locally. A branch can
                # grow by a little, but cannot consume the full tolerance.
                if exchange and affected>exposed_here+ceiling*(length-record)+.018:continue
                if along>max(backbone,limit[i])+1e-9:continue
                if length>=record-1.e-7 and (price<=0. or length>record+.28):continue
                if step<3:
                    for j in range(w):
                        for t in range(d):
                            if serves(options[k],pos[ns[i,t]],X[must[j]]):break
                        else:break
                    else:
                        best=k
                        record=length
                        objective=length
                    continue
                new=0.
                if (x-px)**2+(y-py)**2<=1.0000001:
                    for j in range(near):
                        cell=nearby[j]
                        for t in range(d):
                            if serves(options[k],pos[ns[i,t]],X[cell]):
                                new+=W[cell]
                                break
                else:
                    for j in range(w):
                        for t in range(d):
                            if serves(options[k],pos[ns[i,t]],X[must[j]]):
                                new+=W[must[j]]
                                break
                if now-new>slack_mass+1.e-14:continue
                if exchange:
                    value=length+(now-new)*price
                else:
                    value=length+max(now-new,0.)*max(0.,8.-step)*45.
                if value<objective-1.e-7:
                    objective=value
                    best=k
            if best>=0:
                pos[i,:]=options[best,:]
            for t in range(d):
                e=edges[i,t]
                b=pos[ns[i,t]]
                for j in range(P):
                    if best>=0:hit[e,j]=serves(pos[i],b,X[j])
                    if hit[e,j] and count[j]==0:mass+=W[j]
                    count[j]+=hit[e,j]
            mass-=now
        if exchange:
            km=0.
            hazard=0.
            for e in range(E):
                a,b=links[e]
                r=math.hypot(pos[a,0]-pos[b,0],pos[a,1]-pos[b,1])
                km+=r
                if exposed[e]:hazard+=r
            if km<lowest and hazard<=km*ceiling:
                lowest=km
                winning[:,:]=pos
    if exchange:
        pos[:,:]=winning


def finish(m,graph,slack=.008,exchange=False):
    angles=np.arange(24)*math.pi/12.
    directions=np.column_stack((np.cos(angles),np.sin(angles)))
    rosette=np.vstack([r*directions for r in (.84,.46,.28,.17,.095,.052,.029,.014,.006,.002,.0006)])
    pos=np.asarray(graph["nodes"],dtype=float)
    links=np.asarray(graph["links"],dtype=np.int64)
    exposed=np.zeros(len(links),dtype=np.uint8)
    if exchange:
        import networkx as nx
        from scipy.sparse.csgraph import dijkstra
        from scipy.sparse import coo_matrix

        # Only a bridge between peak-bearing regions can strand a peak.
        g=nx.Graph()
        g.add_edges_from(links)
        peaks=set(range(m.n))
        index={tuple(sorted(x)):k for k,x in enumerate(links)}
        for a,b in list(nx.bridges(g)):
            g.remove_edge(a,b)
            side=nx.node_connected_component(g,a)
            if 0<len(peaks & side)<m.n:
                exposed[index[tuple(sorted((a,b)))]]=1
            g.add_edge(a,b)

        def trips():
            a,b=links.T
            w=np.linalg.norm(pos[a]-pos[b],axis=1)
            mat=coo_matrix((w,(a,b)),shape=(len(pos),len(pos))).tocsr()
            d=dijkstra(mat,indices=np.arange(m.n),directed=False)[:,:m.n]
            pairs=np.triu_indices(m.n,1)
            return np.mean(d[pairs]/np.maximum(.001,m.D[pairs]))
        before=trips()
    relax(m.X,pos,links,m.n,rosette,slack,m.W,plan(m)[0],exchange,exposed)
    if exchange and trips()>before+.0025:
        return graph
    return encode(pos,links,m.n)


def summary(m,net,data):
    """Measure trip time and bridge length after all track bending and subdivisions."""
    D=m.D.copy()
    edges=sorted(net.room)
    total=0.
    for u,v in edges:D[u,v]=D[v,u]=0.
    for u,v in sorted(net.edges):
        root=net.parent[u,v]
        length=math.dist(net.nodes[u],net.nodes[v])
        total+=length
        if root is not None:
            a,b=root
            D[a,b]+=length
            D[b,a]+=length
    encoded=np.array([i*m.n+j for i,j in edges],dtype=np.int64)
    stats=route_stats(encoded,D,*data[1:])
    return total,net.reach,stats[2],stats[3],stats[4]/total,stats[5]


def short_forks(m, graph):
    """Try a shared stretch for two lines leaving a station at an acute angle."""
    from itertools import combinations
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra

    pos = list(np.asarray(graph['nodes'],dtype=float))
    links = {tuple(sorted(edge)) for edge in graph['links']}
    original = sorted(links)
    lookup = [[] for _ in pos]
    count = np.zeros(len(m.X), np.int64)
    ids = {}
    for pair in original:
        i,j = pair
        ids[pair] = segment_hits(m.X,pos[i],pos[j])
        count[ids[pair]] += 1
        lookup[i].append(j)
        lookup[j].append(i)

    # Leaf pruning identifies branches carrying no through passengers.
    degree = [len(adj) for adj in lookup]
    side = set()
    for i in range(m.n,len(pos)):
        while i >= m.n and degree[i] == 1:
            j = next(j for j in lookup[i] if degree[j])
            side.add(tuple(sorted((i,j))))
            degree[i] = 0
            degree[j] -= 1
            i = j
    def paths(lines, points):
        a,b = np.asarray(sorted(lines)).T
        p = np.asarray(points)
        w = np.linalg.norm(p[a]-p[b],axis=1)
        g = coo_matrix((w,(a,b)),shape=(len(p),len(p))).tocsr()
        return dijkstra(g,indices=np.arange(m.n),directed=False)[:,:m.n]

    before = paths(links,pos)
    # Check the most nearly parallel departures first. Newly formed
    # junctions will have their turn on a later design pass.
    options = []
    for i,neighbours in enumerate(lookup):
        for j,k in combinations(neighbours,2):
            a,b = pos[j]-pos[i],pos[k]-pos[i]
            x,y = np.linalg.norm(a),np.linalg.norm(b)
            if min(x,y)<.035:continue
            cosine = (a @ b)/(x*y)
            if cosine>-.442:options.append((-cosine,i,j,k))
    goal = min(float(m.W[count>0].sum()),plan(m)[0]+.000008)
    for _,i,j,k in sorted(options):
        a,b = tuple(sorted((i,j))),tuple(sorted((i,k)))
        if a not in links or b not in links:continue
        o = pos[i]
        u,v = pos[j]-o,pos[k]-o
        l,r = np.linalg.norm(u),np.linalg.norm(v)
        # A local frame at the junction. Search a short distance along
        # each outgoing arm and several intermediate directions.
        t = np.array([0.,.2,.38,.5,.62,.8,1.])[:,None]
        dirs = (1.-t)*u/l+t*v/r
        dirs /= np.linalg.norm(dirs,axis=1)[:,None]
        step = np.array([.68,.46,.31,.21,.14,.09,.055,.033,.018,.009,.004,.002])
        shifts = (min(l,r)*step[:,None,None]*dirs[None,:,:]).reshape(-1,2)
        tail = np.linalg.norm(shifts,axis=1)
        leg1 = np.linalg.norm(shifts-u,axis=1)
        leg2 = np.linalg.norm(shifts-v,axis=1)
        saved = l+r-tail-leg1-leg2
        # Require small detours on both existing through paths.
        good = saved>.00045
        if a not in side:good &= tail+leg1 <= l*1.021+.0001
        if b not in side:good &= tail+leg2 <= r*1.021+.0001
        trial = np.flatnonzero(good)
        if not len(trial):continue
        trial = trial[np.argsort(-saved[trial],kind='stable')]
        count[ids[a]] -= 1
        count[ids[b]] -= 1
        near = m.tree.query_ball_point(o,max(l,r)+1.001,return_sorted=True)
        loose = np.array(near, dtype=int)
        loose = loose[count[loose]==0]
        must = goal-float(m.W[count>0].sum())
        chosen = -1
        if must<=0:
            chosen = trial[0]
        else:
            xx = m.X[loose]
            points = shifts[trial]+o
            reached = np.zeros((len(points),len(loose)),np.bool_)
            for end in (i,j,k):
                reached |= covered_by(points,np.broadcast_to(pos[end],points.shape),xx)
            hits = np.flatnonzero((reached @ m.W[loose])>=must-1.e-13)
            if len(hits):chosen=trial[hits[0]]
        if chosen<0:
            count[ids[a]] += 1
            count[ids[b]] += 1
            continue
        links.remove(a)
        links.remove(b)
        h = len(pos)
        pos.append(o+shifts[chosen])
        for end in (i,j,k):
            links.add((end,h))
            count[segment_hits(m.X,pos[end],pos[h])] += 1
    after = paths(links,pos)
    ends = np.triu_indices(m.n,1)
    extra = (after[ends]-before[ends])/np.maximum(.001,m.D[ends])
    if not np.all(np.isfinite(extra)) or np.mean(extra)>.006:
        return graph
    return encode(pos,sorted(links),m.n)


def costs(m,g):
    from scipy.sparse.csgraph import dijkstra
    from scipy.sparse import coo_matrix
    import networkx as nx
    P=np.asarray(g["nodes"])
    edges=np.asarray(g["links"],dtype=np.int64)
    a,b=edges.T
    w=np.linalg.norm(P[a]-P[b],axis=1)
    n=len(P)
    d=dijkstra(coo_matrix((w,(a,b)),shape=(n,n)).tocsr(),indices=np.arange(m.n),directed=False)[:,:m.n]
    pairs=np.triu_indices(m.n,1)
    hops=d[pairs]/m.D[pairs]
    graph=nx.Graph();graph.add_edges_from(edges)
    peaks=set(range(m.n))
    exposed=0.
    for i,j in list(nx.bridges(graph)):
        graph.remove_edge(i,j)
        s=nx.node_connected_component(graph,i)
        if 0<len(peaks & s)<m.n:
            exposed+=math.dist(P[i],P[j])
        graph.add_edge(i,j)
    return w.sum(),hops,exposed/max(.001,w.sum())


@njit
def thread_path(points,edges,initial,towns,homes,radius,iterations,load,span):
    # Primal-dual shortest network with one constrained visit to each residential disk.
    # The edge incidence matrix normalized by vertex degrees has norm at most sqrt(2).
    n=len(points)
    steps=np.zeros(n)
    flux=np.zeros_like(points)
    y=np.zeros((len(edges),2))
    x=points.copy()
    extra=x.copy()
    for i,j in edges:
        steps[i]+=1.
        steps[j]+=1.
    fork=steps>=3.
    for j in range(n):
        steps[j]=.75/max(1.,steps[j])
    rr=radius*radius
    for it in range(iterations):
        flux[:]=0.
        for e in range(len(edges)):
            i=edges[e,0]
            j=edges[e,1]
            dx=y[e,0]+.64*(extra[j,0]-extra[i,0])
            dy=y[e,1]+.64*(extra[j,1]-extra[i,1])
            mag=dx*dx+dy*dy
            if mag>load[e]*load[e]:
                factor=load[e]/math.sqrt(mag)
                dx*=factor
                dy*=factor
            y[e,0]=dx
            y[e,1]=dy
            flux[i,0]+=dx
            flux[i,1]+=dy
            flux[j,0]-=dx
            flux[j,1]-=dy
        for i in range(towns,n):
            u=x[i,0]+steps[i]*flux[i,0]
            v=x[i,1]+steps[i]*flux[i,1]
            if i<initial and fork[i]:
                dx=u-points[i,0]
                dy=v-points[i,1]
                if dx*dx+dy*dy>span**2:
                    factor=span/math.sqrt(dx*dx+dy*dy)
                    u=points[i,0]+factor*dx
                    v=points[i,1]+factor*dy
            if i>=initial:
                a=homes[i-initial,0]
                b=homes[i-initial,1]
                dx=u-a
                dy=v-b
                mag=dx*dx+dy*dy
                if mag>rr:
                    factor=radius/math.sqrt(mag)
                    u=a+factor*dx
                    v=b+factor*dy
            u=min(30.,max(-30.,u))
            v=min(30.,max(-30.,v))
            extra[i,0]=2*u-x[i,0]
            extra[i,1]=2*v-x[i,1]
            x[i,0]=u
            x[i,1]=v
    return x

@njit
def match_disks(points,edges,homes,radius):
    # Give the nearest segment responsibility for a served cell, and remember the order.
    best=np.full(len(homes),radius**2)
    owner=np.full(len(homes),-1,dtype=np.int64)
    along=np.zeros(len(homes))
    for e in range(len(edges)):
        i=edges[e,0]
        j=edges[e,1]
        ax=points[i,0]
        ay=points[i,1]
        dx=points[j,0]-ax
        dy=points[j,1]-ay
        size=dx*dx+dy*dy
        if size<1.e-20:continue
        for k in range(len(homes)):
            u=homes[k,0]-ax
            v=homes[k,1]-ay
            t=min(1.,max(0.,(u*dx+v*dy)/size))
            dist=(u-t*dx)**2+(v-t*dy)**2
            if dist<=best[k]:
                best[k]=dist
                owner[k]=e
                along[k]=t
    return owner,along

def loads(m,p,edges):
    from scipy.sparse.csgraph import dijkstra as dj
    from scipy.sparse import coo_matrix
    import networkx as nx
    wt=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1)
    s=coo_matrix((wt,(edges[:,0],edges[:,1])),shape=(len(p),len(p))).tocsr()
    ids=np.arange(m.n)
    dist,pr=dj(s,indices=ids,directed=False,return_predecessors=True)
    index={(a,b):i for i,(a,b) in enumerate(edges)}
    cost=np.zeros(len(edges))
    for i in ids:
        for j in range(i):
            last=j
            share=2*wt.sum()/max(1,m.n*(m.n-1))/m.D[i,j]
            while last!=i:
                k=pr[i,last]
                cost[index[min(k,last),max(k,last)]]+=share
                last=k
    graph=nx.Graph()
    graph.add_edges_from(edges)
    income=np.zeros(len(edges))
    for x,y in nx.bridges(graph):
        e=index[min(x,y),max(x,y)]
        if cost[e]>0:income[e]=1.
    return cost,income

def corridor(m,g,distfee,bridgefee,span):
    a=np.asarray(g['nodes'],dtype=np.float64)
    links=np.asarray(sorted(tuple(sorted(pair)) for pair in g['links']),dtype=np.int64)
    owner,along=match_disks(a,links,m.X,.99952)
    taken=np.nonzero(owner>=0)[0]
    taken=taken[np.lexsort((along[taken],owner[taken]))]
    picks=owner[taken]
    pt0,pt1=links[picks].T
    anchors=a[pt0]+(a[pt1]-a[pt0])*along[taken,None]
    points=np.vstack((a,anchors))
    sequence=[]
    flows,bridge=loads(m,a,links)
    price=1.+flows*distfee+bridge*bridgefee
    pos=0
    for e,(u,v) in enumerate(links):
        q=u
        while pos<len(taken) and picks[pos]==e:
            sequence.append((q,len(a)+pos))
            q=len(a)+pos
            pos+=1
        sequence.append((q,v))
    edges=np.asarray(sequence,dtype=np.int64)
    load=np.repeat(price,1+np.bincount(picks,minlength=len(links)))
    x=thread_path(points,edges,len(a),m.n,np.ascontiguousarray(m.X[taken]),.99953,1120,load,span)
    # Contract only bends so close together that no walking distance can grow appreciably.
    keep=[int(i) for i in range(len(x))]
    def root(v):
        while v!=keep[v]:
            keep[v]=keep[keep[v]]
            v=keep[v]
        return v
    for i,j in edges:
        p,q=root(i),root(j)
        if p>q:p,q=q,p
        if q>=m.n and math.dist(x[p],x[q])<=.000025:keep[q]=p
    order=[i for i in range(len(x)) if root(i)==i]
    ix={v:i for i,v in enumerate(order)}
    pairs=sorted({tuple(sorted((ix[root(i)],ix[root(j)])))for i,j in edges if root(i)!=root(j)})
    prop=encode(x[order],pairs,m.n)
    if len(order)>=60000 or len(pairs)>=60000:return g
    return prop


def replenish(m,g,share,extra,loss):
    # Rank bends and branch tips by the km saved per person displaced.
    # Include the straight replacement before pricing any potential loss.
    pos=list(np.asarray(g['nodes'],dtype=float))
    links={tuple(sorted(e)) for e in g['links']}
    adj=[set() for _ in pos]
    tags={}
    hit=np.zeros(len(m.X),dtype=int)
    for a,b in sorted(links):
        adj[a].add(b);adj[b].add(a)
        ids=segment_hits(m.X,pos[a],pos[b])
        tags[a,b]=ids;hit[ids]+=1
    start=m.W[hit>0].sum()
    target=min(start,plan(m)[0]+.00004)
    budget=target-loss
    served=start
    dist=lambda a,b:math.dist(pos[a],pos[b])
    val=sum(dist(a,b) for a,b in sorted(links))
    for _ in range(4):
        candidates=[]
        for i in range(m.n,len(pos)):
            if len(adj[i]) not in (1,2):continue
            a=min(adj[i]);b=max(adj[i])
            if a!=b and (a,b) in links:continue
            saved=dist(a,i)+(dist(i,b)-dist(a,b) if a!=b else 0.)
            if saved<.002:continue
            inc=[(min(i,u),max(i,u)) for u in sorted(adj[i])]
            ids=segment_hits(m.X,pos[a],pos[b]) if a!=b else np.empty(0,dtype=int)
            change=m.W[ids[hit[ids]==0]].sum()
            for e in inc:hit[tags[e]]-=1
            hit[ids]+=1
            for e in inc:
                t=tags[e]
                change-=m.W[t[hit[t]==0]].sum()
                hit[t]+=1
            hit[ids]-=1
            cost=saved+change*share*val
            if cost>1.e-6:candidates.append((-cost,i,a,b,inc,ids))
        ran=False
        for _,i,a,b,inc,ids in sorted(candidates):
            if not all(e in links for e in inc) or (a,b) in links:continue
            saved=dist(a,i)+(dist(i,b)-dist(a,b) if a!=b else 0.)
            change=m.W[ids[hit[ids]==0]].sum()
            for e in inc:hit[tags[e]]-=1
            hit[ids]+=1
            for e in inc:
                t=tags[e]
                change-=m.W[t[hit[t]==0]].sum()
                hit[t]+=1
            hit[ids]-=1
            if saved+change*share*val<=1.e-6 or served+change<budget:continue
            for e in inc:
                links.remove(e);hit[tags[e]]-=1
            adj[a].discard(i);adj[b].discard(i);adj[i].clear()
            if a!=b:
                adj[a].add(b);adj[b].add(a);links.add((a,b));tags[a,b]=ids;hit[ids]+=1
            served+=change;ran=True
        if not ran:break
    # Remove unused vertices and place the spare track back where it helps most.
    order=sorted({i for edge in links for i in edge})
    ix={i:j for j,i in enumerate(order)}
    net=Layout(m,[]);net.nodes=[pos[i] for i in order]
    for a,b in sorted(links):
        u,v=ix[a],ix[b]
        net.add(u,v,(u,v))
        net.room[u,v]=extra*dist(a,b)
    if abs(net.reach-served)>1.e-9:return g
    net.densify(target,[.065,.036,.019,.01,.005,.0025,.0015])
    net.spurs(target)
    if net.reach+1.e-10<target:return g
    return finish(m,net.as_net(),slack=.003,exchange=True)



def surplus(m,g,slack,threshold):
    net=Layout(m,[])
    net.nodes=list(np.asarray(g['nodes'],dtype=float))
    for a,b in sorted(g['links']):
        net.add(a,b,(a,b))
        net.room[a,b]=slack*math.dist(net.nodes[a],net.nodes[b])
    net.densify(net.reach+.042,[threshold*3.8,threshold*2.,threshold])
    return net.as_net()



def sharing(m,g):
    length,t,r=costs(m,g)
    best=g
    top=length
    fork=g
    # Compare the best plan with an alternative that trades long spurs for
    # short changes of alignment. Let easing of the bends pay for any detour.
    for turn in range(2):
        pool=[fork]
        for bend,minimum,value,debt in [(.085,.00120,0.,0.),(.042,.0018,1.5,.014),(.11,.00077,.90,.031)]:
            net=surplus(m,fork,bend,minimum)
            graph=replenish(m,net,value,bend,debt)
            trial=finish(m,short_forks(m,graph),.003,True)
            k,h,cut=costs(m,trial)
            if k<length+.012 and cut<=r+.007 and np.mean(h-t)<.014 and np.quantile(h-t,.90)<.055:
                pool.append(trial)
        prev=fork
        for idx,plan0 in enumerate(pool):
            if idx==0 and turn:continue
            for x,y,span in [(.28,.25,.56),(.55,.21,.45),(.6,.6,.30),(.32,.18,.17),(.45,.16,.053)]:
                alt=corridor(m,plan0,x,y,span)
                trial,u,h=costs(m,alt)
                if trial<top-.01 and np.mean(u-t)<.0035 and np.quantile(u-t,.90)<.021 and h<r+.0039:
                    best=alt
                    top=trial
                    fork=plan0
        if prev is fork:break
    return best


def design(raw):
    m=City(raw)
    if m.n<3:
        return encode(m.P,[(0,1)] if m.n==2 else [],m.n)
    goal,risk,direct=plan(m)
    data=trunk_data(m)
    tree=minimum_spanning_tree(m.D).tocoo()
    trunk=[(int(a),int(b)) for a,b in zip(tree.row,tree.col)]
    scale=float(tree.sum())
    first=m.main_lines(trunk,direct)
    best=math.inf
    winner=None
    # Independent constructive passes. All decisions depend on population and geometry.
    methods=[(255,155.,0.,1.),(1109,145.,.009,1.12),(40427,215.,.001,1.1),(19311,130.,-.006,1.14)]
    for seed,cost,add,guard in methods:
        lines,stats=improve(m,first,data,direct=direct+add,allow=scale*risk*guard,
                            cover_price=cost,steps=70000,seed=seed)
        net=Layout(m,lines)
        net.densify(goal,[.042,.022,.012,.007,.004,.002])
        net.spurs(goal)
        length,reach,ratio,centre,cut,slow=summary(m,net,data)
        detour=max(ratio,.7*centre+.3*ratio)
        value=length+scale*(.17*detour+5.*max(0.,detour-direct-.064)
              +3.*max(0.,cut-.97*risk)+13.*max(0.,goal-reach)+.12*slow)
        if value<best:
            winner=net
            best=value
    layout=finish(m,short_forks(m,finish(m,winner.as_net())),slack=.003,exchange=True)
    return sharing(m,layout)


if __name__=='__main__':
    with open(sys.argv[1],encoding='utf8') as file:
        result=design(json.load(file))
    with open(sys.argv[2],'w',encoding='utf8') as file:
        json.dump(result,file,separators=(',',':'),allow_nan=False)
