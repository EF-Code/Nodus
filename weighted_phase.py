"""Cost-weighted segment traversal (experimental).

An integer edge cost is observable before the transition. Setting every cost
to one recovers the published phase. Positive integer costs can be viewed as
contracted unary work, but checkpoint boundaries here remain at real states.
"""
def phase(sim,budget,slots):
    if budget<1 or slots<0:raise ValueError('invalid budget')
    def visit(level,entry_inverse):
        prefix=width=0
        while True:
            sim.restart(level)
            inverse=entry_inverse;length=used=0;tape=prefix
            while True:
                if sim.accepted():return True
                arity=sim.arity()
                if not arity:break
                cost=sim.cost()
                if type(cost)!=int or cost<1:raise ValueError('positive integer edge cost required')
                child_inverse=arity*inverse
                if (length+cost)*child_inverse>budget:
                    if level<slots and cost*child_inverse<=budget:
                        sim.save(level);found=visit(level+1,inverse);sim.drop(level)
                        if found:return True
                    break
                direction=0
                if arity==2:
                    if used>=width:tape<<=1;width+=1
                    used+=1
                    direction=(tape>>(width-used))&1
                sim.step(direction);length+=cost;inverse=child_inverse
            while width and tape&1:tape>>=1;width-=1
            if not width:return False
            prefix=tape+1
    return visit(0,1)


def path_budget(profile,slots):
    """Optimal maximum segment cost times inverse mass on fixed path."""
    weighted=[];inv=1
    for a,c in profile:
        if a not in (1,2) or c<1:raise ValueError('invalid profile')
        inv*=a;weighted.append((inv,c))
    if not weighted:return 0
    def fits(B):
        used=length=0
        for w,c in weighted:
            if c*w>B:return False
            if (length+c)*w>B:used+=1;length=0
            length+=c
        return used<=slots
    lo=max(w*c for w,c in weighted)-1
    hi=inv*sum(c for _,c in weighted)
    while lo+1<hi:
        m=(lo+hi)//2
        if fits(m):hi=m
        else:lo=m
    return hi
