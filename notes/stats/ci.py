import math
def wilson(x, n, z=1.96):
    p = x/n; d = 1 + z*z/n
    c = (p + z*z/(2*n))/d; h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return c-h, c+h
def newcombe_paired(a, b, c, d, z=1.96):
    n = a+b+c+d; p1 = (a+b)/n; p2 = (a+c)/n
    l1,u1 = wilson(a+b,n,z); l2,u2 = wilson(a+c,n,z)
    den = math.sqrt((a+b)*(c+d)*(a+c)*(b+d))
    phi = (a*d - b*c)/den if den else 0.0
    delta = p1-p2
    lo = delta - math.sqrt(max(0,(p1-l1)**2 - 2*phi*(p1-l1)*(u2-p2) + (u2-p2)**2))
    hi = delta + math.sqrt(max(0,(u1-p1)**2 - 2*phi*(u1-p1)*(p2-l2) + (p2-l2)**2))
    return delta, lo, hi
from math import comb
def mcnemar(b,c):
    n=b+c; k=min(b,c); return min(1,2*sum(comb(n,i) for i in range(k+1))/2**n)
for (b,c,plac) in [(4,0,20),(6,2,20),(8,2,20),(10,2,20),(3,1,20)]:
    a = plac - c; d = 41 - a - b - c
    dl, lo, hi = newcombe_paired(a,b,c,d)
    print(f"b={b} c={c} placebo={plac}/41 advisor={a+b}/41: delta={dl*100:+.1f}pp  95% CI [{lo*100:+.1f}, {hi*100:+.1f}]  exact McNemar p={mcnemar(b,c):.3f}")
for x,n in [(14,41),(20,41),(25,41),(12,20)]:
    l,u=wilson(x,n); print(f"Wilson {x}/{n}={x/n*100:.1f}%: [{l*100:.1f}, {u*100:.1f}]")
