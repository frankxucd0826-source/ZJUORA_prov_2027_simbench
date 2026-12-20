"""Association exercise. Standard library only. Units are SI, body axes FRD.
Image buffer is immutable 320 x 180 BGR8. Clients implement one Pilot.
The service handles arming and retrieving, and never accepts raw PWM.
"""
from __future__ import annotations
from dataclasses import dataclass,fields
from math import isfinite
from typing import Optional
import json,socket,struct,time

VERSION="auv27-1"
PIXELS=320*180*3
HEADER=struct.Struct("!II")

@dataclass(frozen=True)
class Fix:
    epoch:float
    n:float
    e:float
    quality:int
    satellites:int
    sigma:float
    differential_age:float
    hdop:float
    cn0:float

@dataclass(frozen=True)
class Reading:
    t:float
    roll:float
    pitch:float
    yaw:float
    p:float
    q:float
    r:float
    head:float
    depth:float
    vz:float
    pressure_age:float
    speed:float
    v:float
    current_est:float
    trip:int
    fix:Optional[Fix]
    attitude_fresh:bool
    pwm:tuple
    servo:int
    magnet:bool
    opt:tuple
    opt_saturation:int
    specific:Optional[tuple]

@dataclass(frozen=True)
class Command:
    surge:float
    heading:float
    depth:float
    pitch:float=0.
    turn:float=0.
    grip:int=0
    magnet:bool=False
    enabled:bool=True
    sway:float=0.   # FRD right, same normalized side stick as ROV. A5 has no lateral thruster.
    @classmethod
    def end(cls):return cls(0.,0.,0.,enabled=False)

@dataclass(frozen=True)
class Reply:
    command:Optional[Command]=None
    image:bool=False
    dock:bool=False
    done:bool=False
    task:int=0
    phase:str='play'
    estimate:Optional[tuple]=None
    loaded:bool=False
    need_s:float=0.

READ=tuple(f.name for f in fields(Reading))
FIX=tuple(f.name for f in fields(Fix))
CMD=tuple(f.name for f in fields(Command))
META=tuple(f.name for f in fields(Reply))
def values(x,names):return [getattr(x,n) for n in names]
def observed(m):
    d=dict(zip(READ,values(m,READ)))
    d['fix']=dict(zip(FIX,values(m.fix,FIX)))if m.fix is not None else None
    return d
def from_wire(raw):
    d=raw.copy()
    if d['fix']is not None:d['fix']=Fix(**d['fix'])
    for k in ('pwm','opt','specific'):
        if d[k] is not None:d[k]=tuple(d[k])
    return Reading(**d)
def demonstration(course):
    """Yield the same Reading objects as live step(), in course-relative time.
    Epoch is relative to the same origin as t, also outside the motion interval.
    Earlier recordings without the supplemental instrument stream yield none."""
    source=course.get('readings')
    if not source:return
    for values0 in source['samples']:
        row=dict(zip(source['columns'],values0,strict=True))
        if row['fix'] is not None:
            row['fix']=dict(zip(source['fix_columns'],row['fix'],strict=True))
        yield from_wire(row)

def checkpoints(course):
    """Iterate all marked windows in time order, including unresolved ones."""
    for point in sorted(course['points'],key=lambda p:p['t']):
        ends=point['t']+(point['span'] if point['role']=='end'else 0.)
        yield dict(point,open_s=point.get('open_s',ends-point['span']),
                   close_s=point.get('close_s',ends))

def response(d):
    if type(d)!=Reply:raise TypeError('expected Reply')
    meta=dict(zip(META,values(d,META)))
    if d.command is not None:meta['command']=dict(zip(CMD,values(d.command,CMD)))
    return meta

def checked(pairs):
    row=dict(pairs)
    if len(row)!=len(pairs):raise ValueError('duplicate key')
    return row
def invalid(s):raise ValueError('nonfinite')
def exact(sock,length,until=None):
    if not length:return b''
    a=bytearray(length);view=memoryview(a)
    while view:
        if until is not None:
            span=until-time.monotonic()
            if span<=0.:raise TimeoutError('packet deadline')
            sock.settimeout(span)
        n=sock.recv_into(view)
        if n==0:raise EOFError('peer left')
        view=view[n:]
    return bytes(a)
def send(sock,data,frame=b''):
    s=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf8')
    sock.sendall(HEADER.pack(len(s),len(frame))+s+frame)
def receive(sock,*,candidate=False,until=None):
    header,image=HEADER.unpack(exact(sock,8,until))
    # A start message can hold five complete 30 min recordings, each
    # including the instrument stream. Policy replies stay small.
    if not 2<=header<=(2048 if candidate else 200*1024**2):raise ValueError('header length')
    if image and (candidate or image!=PIXELS):raise ValueError('frame length')
    data=json.loads(exact(sock,header,until).decode('utf8'),object_pairs_hook=checked,parse_constant=invalid)
    if type(data)!=dict:raise ValueError('packet')
    return data,exact(sock,image,until)

class Pilot:
    """Use plan['courses'] and plan['chart'] as approximate observations."""
    def __init__(self,plan,t0,vehicle):
        self.plan=plan;self.t0=t0;self.vehicle=vehicle
    def ready(self):return Reply()
    def enter(self,m):return Reply()
    def step(self,m,bgr):raise NotImplementedError
    def unloaded(self,m):return Reply()
    def close(self):pass

def interact(sock,factory):
    # One connection, one attempt, including all subsequent immersions.
    sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    pilot=None;index=0
    try:
        while True:
            d,frame=receive(sock)
            if d.get('v')!=VERSION or d.get('n')!=index:raise ValueError('protocol version or order')
            event=d['event']
            if event=='start'and pilot is None:
                pilot=factory(d['plan'],d['t0'],d['vehicle'])
                out=pilot.ready()
            elif event=='end':return
            elif not pilot:raise ValueError('start missing')
            else:
                m=from_wire(d['reading'])
                if event=='enter':out=pilot.enter(m)
                elif event=='unloaded':out=pilot.unloaded(m)
                elif event=='step':out=pilot.step(m,frame or None)
                else:raise ValueError('unknown event')
            send(sock,dict(n=index,reply=response(out)))
            index+=1
    finally:
        if pilot is not None:pilot.close()

def run(factory,host='127.0.0.1',port=27027):
    with socket.create_connection((host,port),timeout=30)as s:
        s.settimeout(None)
        interact(s,factory)
