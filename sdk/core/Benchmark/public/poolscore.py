"""Scoring procedure for association trials. Pure Python, no simulator inputs.
A candidate's copy is only a calculator. The official judge uses its own copy.
"""
from collections import defaultdict
import math
from statistics import fmean

WEIGHTS=dict(task=65,robustness=15,handling=8,complexity=4,manual=4,resources=4)
VERSION='2027.2'
def nonnegative(x,integer=False):
    if type(x) not in (int,float) or not math.isfinite(x) or x<0 or (integer and type(x)!=int):
        raise ValueError('invalid metric')
    return x

def exposure_cost(n):
    nonnegative(n,True)
    return max(0,min(10,n)-3)+2*max(0,n-10)

def recompute(record):
    """Reconstruct the score using the independent observer's events.
    Never use the program's grip flag or return estimate for credit.
    """
    visits=record['reached'];returns=record['returned']
    if not (set(returns)<=set(visits)<={'A','B'} and
            len(returns)==len(set(returns)) and len(visits)==len(set(visits)) and type(record['orbit'])is bool):
        raise ValueError('invalid arrivals')
    a,c=[nonnegative(record[k],True) for k in ('lifted_A','lifted_C')]
    gross=10*(len(visits)+len(returns))+20*int(record['orbit'])+30*min(1,a)+80*c
    for f in ('gross','deduction','surfacings'):nonnegative(record[f],True)
    if type(record['water'])is not int:raise ValueError('net must be integral')
    for f in ('taxed','exempt_home','exempt_a','exposed'):nonnegative(record[f])
    n=raw=0;end=-1.;time=0.;until=0.
    visual='strict_surfacings'in record
    if visual:
        nonnegative(record['strict_surfacings'],True)
        nonnegative(record['strict_deduction'],True)
    for q in record['intervals']:
        start=nonnegative(q['start']);secs=nonnegative(q['duration'])
        nonnegative(q['end']);nonnegative(q['count'],True);nonnegative(q['penalty'],True)
        if start<end-.00001 or not secs or abs(q['end']-start-secs)>.00001:raise ValueError('exposure timing')
        end=q['end'];times=math.ceil(secs/5.)
        raw+=times
        if visual:
            # The observer measures actual submergence and exemption entry.
            # Rebuild the calls independently, without summing the time hidden.
            carry=nonnegative(q['carry_s'])
            if nonnegative(q['strict_count'],True)!=times:raise ValueError('raw exposure grouping')
            if carry and (carry>5. or abs(until-start-carry)>.00001):
                raise ValueError('invalid exposure carry')
            times=math.ceil(round(max(0.,secs-carry)/5.,9))
            until=start+carry+5.*times
        if q['count']!=times or exposure_cost(n+times)-exposure_cost(n)!=q['penalty']:raise ValueError('exposure grouping')
        time+=secs;n+=times
    if visual:
        calls=[x['episode']for x in record['events']if x['key']=='surface']
        if (raw!=record['strict_surfacings'] or exposure_cost(raw)!=record['strict_deduction'] or
            calls!=list(range(1,n+1))):raise ValueError('inconsistent exposure ledger')
    if (n!=record['surfacings'] or abs(time-record['taxed'])>.001 or
        abs(record['exempt_home']+record['exempt_a']+time-record['exposed'])>.001):
        raise ValueError('inconsistent exemptions')
    deduction=exposure_cost(n)
    if (record['gross'],record['deduction'],record['water'])!=(gross,deduction,gross-deduction):
        raise ValueError('mismatched referee')
    return gross-deduction

def observed_termination(record,*,judge,stuck,voluntary_stop,stop_time):
    """Separate on-site supplement. Automatic leaderboard entries never obtain
    this adjustment from a pilot flag. The last interval must cover the stop;
    the human official decides whether the robot is stuck at the surface.
    """
    net=recompute(record)
    if not (type(judge)is str and judge.strip() and stuck is True and voluntary_stop is True):
        raise ValueError('an explicit referee decision is required')
    end=nonnegative(stop_time)
    if not record['intervals']:raise ValueError('missing final exposure')
    last=record['intervals'][-1]
    if (abs(end-last['end'])>.00001 or abs(end-nonnegative(record['seconds']))>.00001 or
            last['count']<2):
        raise ValueError('stop outside final sustained exposure')
    prior=record['surfacings']-last['count']
    new_cost=exposure_cost(prior+2)
    return dict(judge=judge,stuck=True,voluntary_stop=True,stop_time=end,
        previous_intervals=len(record['intervals'])-1,prior_count=prior,raw_count=last['count'],
        revised_count=2,surfacings=prior+2,gross=record['gross'],deduction=new_cost,
        original_net=net,adjudicated_net=record['gross']-new_cost)

def utility(net):
    # 170 = A, B, both returns, orbit, one float and one beacon.
    # More beacons still matter, but sustainable performance over cases
    # matters more than exploiting a high-yield outlier. Preserve negatives.
    if net<=170:return net/200.
    return .85+.15*(net-170.)/(net-90.)

def contact_quality(row):
    n=nonnegative(row['episodes'],True)
    secs=nonnegative(row['seconds'])
    peak=nonnegative(row['peak_normal_mps'])
    if n>nonnegative(row['raw'],True) or bool(n)!=bool(secs):raise ValueError('contact events')
    if not n and peak:raise ValueError('contact speed')
    if nonnegative(row['longest_s'])>secs+.00001 or not n and nonnegative(row['raw']):
        raise ValueError('contact duration')
    if nonnegative(row['impulse_Ns']) and not n:raise ValueError('missing contact')
    # One event at 0.3 m/s and one full second costs about a quarter
    # of the relevant handling subscore. The water score is unaffected.
    return math.exp(-n/8.-secs/18.-(peak/.85)**2)

def handling(ledger):
    bank=contact_quality(ledger['bank'])
    # Keep the pickup strip separate. A gentle landing is expected.
    pickup=ledger['recovery']
    contact_quality(pickup)
    excess=max(0.,pickup['peak_normal_mps']-.15)
    dock=math.exp(-(excess/.42)**2)
    # Early practice versions only reported the four rigid obstacles.
    # Final exam completeness for the two soft-contact channels is also
    # checked by the observer join. Keep old records reproducible here.
    clutter=math.prod(contact_quality(ledger[k])for k in ('jar','pipe','intake','bottom'))
    if 'plants'in ledger or 'line'in ledger:
        if not {'plants','line'}<=set(ledger):raise ValueError('incomplete contact records')
        clutter*=contact_quality(ledger['plants'])*contact_quality(ledger['line'])
    return .60*bank+.30*clutter+.10*dock

def simpler(metrics):
    decisions=nonnegative(metrics['branches'],True)
    instructions=nonnegative(metrics['statements'],True)
    tokens=nonnegative(metrics['tokens'],True)
    hand=nonnegative(metrics['manual'],True)
    if not tokens or not instructions:raise ValueError('missing submission metrics')
    # Independent of whitespace and comment style. Use a graded curve so
    # a one-line change never crosses an arbitrary full-mark boundary.
    c=.50/(1.+decisions/400.)+.30/(1.+instructions/1500.)+.20/(1.+tokens/24000.)
    return c,1./(1.+hand/8.)

def efficiency(metrics):
    elapsed=nonnegative(metrics['simulated_s'])
    if not elapsed:raise ValueError('no simulated time')
    cores=nonnegative(metrics['cpu_s'])/elapsed
    memory=nonnegative(metrics['peak_MiB'])
    p95=nonnegative(metrics['p95_ms'])
    miss=nonnegative(metrics['miss_fraction'])
    if not memory or not p95 or not cores or not nonnegative(metrics['ticks'],True) or miss>1:raise ValueError('missing resource sample')
    return .40/(1.+cores)+.20/(1.+memory/512.)+.25/(1.+p95/50.)+.15*(1.-miss)

def score(cases,profile,*,expected):
    """One row per scheduled case. Each stratum has equal influence.
    Include failures; a missing row invalidates the complete score. Do not
    compare two scores measured on different hardware or case schedules.
    """
    if (not expected or any(not s or not k for k,s in expected.items()) or
        {c['id']:c['stratum']for c in cases}!=expected or len(cases)!=len(expected)):
        raise ValueError('missing/duplicated challenge')
    rows=[];groups=defaultdict(list)
    for sample in cases:
        reason=sample['status']
        if reason=='completed':
            r=sample['referee']
            net=recompute(r)
            if type(r['actual_home'])is not bool or type(r['on_deck'])is not bool:
                raise ValueError('missing recovery observation')
            u=utility(net);actual=r['actual_home']or r['on_deck']
            drive=handling(r['impacts'])
            resource=efficiency(sample['resources'])
            gross=r['gross'];deduction=r['deduction']
        elif reason in ('crash','invalid-command','disconnected','timeout','no-departure'):
            # The referee keeps points up to a failed run in the audit. For
            # ranking a deliberate crash cannot erase a negative net score.
            gross=deduction=0
            if sample.get('referee'):
                r=sample['referee'];recompute(r);gross=r['gross'];deduction=r['deduction']
            net=min(0,gross-deduction)
            u=utility(net);drive=resource=0.;actual=False
        else:raise ValueError('unexpected run status')
        gate=min(1.,max(0.,net/90.))
        row=dict(id=sample['id'],stratum=sample['stratum'],status=reason,
                 gross=gross,deduction=deduction,net=net,actual_home=actual,
                 task=u,handling=drive*gate,resources=resource*gate,gate=gate)
        rows.append(row);groups[row['stratum']].append(row)
    def mean(g,k):return fmean(r[k]for r in g)
    def equal(k):return fmean(mean(g,k)for g in groups.values())
    def low(g):return fmean(sorted(r['task']for r in g)[:math.ceil(len(g)/4)])
    ratios=dict(task=equal('task'),robustness=fmean(low(g)for g in groups.values()),
                handling=equal('handling'),resources=equal('resources'))
    complexity,manual=simpler(profile)
    ratios.update(complexity=complexity*equal('gate'),manual=manual*equal('gate'))
    parts={k:round(ratios[k]*w,6)for k,w in WEIGHTS.items()}
    return dict(version=VERSION,total=round(sum(parts.values()),4),components=parts,weights=WEIGHTS,
                equal_stratum_net=round(equal('net'),4),n=len(rows),return_fraction=equal('actual_home'),
                conditions={s:dict(n=len(g),net=mean(g,'net'),gross=mean(g,'gross'),deduction=mean(g,'deduction'),
                     low_quartile_utility=low(g),return_fraction=mean(g,'actual_home'))for s,g in groups.items()},
                rows=rows)
