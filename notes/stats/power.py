import math, random
from math import comb

def mcnemar_p(b, c, two_sided=True):
    n = b + c
    if n == 0: return 1.0
    k = min(b, c) if two_sided else c   # one-sided: H1 b>c
    p = sum(comb(n, i) for i in range(0, k + 1)) / 2**n
    return min(1.0, 2 * p) if two_sided else p

# 1) minimum b for each c to reach p<0.05
print("min wins b (advisor) needed vs c (placebo wins), alpha=.05")
for c in range(0, 6):
    b2 = next(b for b in range(c, 60) if mcnemar_p(b, c, True) < 0.05)
    b1 = next(b for b in range(c, 60) if mcnemar_p(b, c, False) < 0.05)
    print(f"  c={c}: two-sided b>={b2}, one-sided b>={b1}")

# 2) calibrate logit-normal heterogeneity from leaderboard Qwen3.6-27B: mean 0.332, pass@5 0.61
import statistics
def moments(mu, s, m=4000):
    rng = random.Random(1)
    ps = [1/(1+math.exp(-(mu + s*rng.gauss(0,1)))) for _ in range(m)]
    return statistics.fmean(ps), statistics.fmean(1-(1-p)**5 for p in ps)
best = None
for s10 in range(5, 61, 1):
    s = s10/10
    for mu10 in range(-40, 21):
        mu = mu10/10
        m1, p5 = moments(mu, s, 3000)
        err = (m1-0.332)**2 + (p5-0.61)**2
        if best is None or err < best[0]: best = (err, mu, s, m1, p5)
_, mu0, sig, m1, p5 = best
print(f"calibrated: mu={mu0}, sigma={sig}, mean={m1:.3f}, pass@5={p5:.3f}")

def sim_power(n=41, base=0.5, delta=0.10, sigma=sig, k=1, reps=4000, two_sided=True, seed=0, frac_trig=1.0):
    rng = random.Random(seed)
    # choose mu so mean success ~ base; beta (logit shift) so mean diff ~ delta
    def mean_p(mu, beta):
        r = random.Random(7); return statistics.fmean(1/(1+math.exp(-(mu+beta+sigma*r.gauss(0,1)))) for _ in range(4000))
    mu = min((abs(mean_p(m/20, 0)-base), m/20) for m in range(-120, 121))[1]
    beta = min((abs(mean_p(mu, b/50)-mean_p(mu,0)-delta), b/50) for b in range(0, 301))[1]
    hits = 0; disc_tot = 0
    for _ in range(reps):
        ds = []
        for i in range(n):
            u = sigma*rng.gauss(0,1)
            if rng.random() > frac_trig:   # trigger never fired: identical outcome
                ds.append(0.0); continue
            pa = 1/(1+math.exp(-(mu+beta+u))); pp = 1/(1+math.exp(-(mu+u)))
            ya = sum(rng.random() < pa for _ in range(k)); yp = sum(rng.random() < pp for _ in range(k))
            ds.append((ya-yp)/k)
        if k == 1:
            b = sum(d > 0 for d in ds); c = sum(d < 0 for d in ds); disc_tot += b+c
            if mcnemar_p(b, c, two_sided) < 0.05: hits += 1
        else:
            # sign-flip permutation test on mean difference (exact if few nonzero, else 2000 flips)
            nz = [d for d in ds if d != 0]; disc_tot += len(nz)
            obs = sum(nz)
            if not nz: continue
            cnt = 0; F = 1000
            for _ in range(F):
                s = sum(d if rng.random() < .5 else -d for d in nz)
                if (abs(s) >= abs(obs) - 1e-12) if two_sided else (s >= obs - 1e-12): cnt += 1
            if (cnt+1)/(F+1) < 0.05: hits += 1
    return hits/reps, disc_tot/reps, mu, beta

print("\npower, n=41, base success 0.5 (placebo arm), logit-normal tasks; independent samples per arm")
for k in (1, 3):
    for delta in (0.05, 0.10, 0.15, 0.20):
        for ts in (True, False):
            pw, disc, mu, beta = sim_power(delta=delta, k=k, reps=1500 if k==1 else 300, two_sided=ts)
            print(f"  k={k} delta={delta:.2f} {'two' if ts else 'one'}-sided: power={pw:.2f}  mean discordant/nonzero tasks={disc:.1f}")
