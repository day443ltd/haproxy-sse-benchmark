#!/usr/bin/env python3
"""Loopback-only SSE measurements. Run after building all three versions."""
import argparse, datetime, hashlib, json, os, platform, random, re, socket
import subprocess as sp
from contextlib import ExitStack
from pathlib import Path
import sys, time

BASE = Path(__file__).resolve().parent
HOST = '127.0.0.1'
SOURCE = 18765
SYNTH = 18766
ROUTES = {
    "direct": (None, False, 0),
    "3.4.6": ("3.4.6", False, 18801),
    "3.4.6-flag": ("3.4.6", True, 18802),
    "3.4.11": ("3.4.11", False, 18803),
    "3.4.11-flag": ("3.4.11", True, 18804),
    "3.5.2": ("3.5.2", False, 18805),
}
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(3)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()
def ready(proc, port):
    for _ in range(150):
        if proc.poll() is not None:
            raise RuntimeError(f'Process exited: {proc.args}')
        try:
            with socket.create_connection((HOST,port),0.2): return
        except OSError:
            time.sleep(.03)
    raise TimeoutError(port)
def bench(args):
    binaries = args.build.resolve()
    target = args.output.resolve()
    target.mkdir(exist_ok=False)
    for name in ['python','native','proxy','config']:
        (target/name).mkdir()
    tool=binaries/'haproxy-3.5.2/dev/sse-latency/sse-latency'
    py=BASE/'sse_probe.py'
    assert digest(py)=='f9ae060cae117142a8ecee6601dcb9c50a450133438cbabad16dc5e958eca268'
    seed=304035
    rng=random.Random(seed)
    with ExitStack() as s:
        log=s.enter_context((target/'commands.jsonl').open('w'))
        def record(**d):
            print(json.dumps({'utc':now(), **d}),file=log,flush=True)
        def launch(cmd, path, daemon=False):
            command=list(map(str,cmd))
            record(cmd=command,output=str(path.relative_to(target)))
            with path.open('w') as f:
                p=sp.Popen(command,stdout=f,stderr=sp.STDOUT)
            if daemon: s.callback(stop,p)
            return p
        record(seed=seed,system=platform.platform(),python=platform.python_version(),
               tool_hash=digest(tool),probe_hash=digest(py),rounds=args.rounds)
        for port in [SOURCE,SYNTH]+[v[2] for v in ROUTES.values() if v[2]]:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind((HOST,port))
        origin=launch([sys.executable,'-u',py,'serve','--port',SOURCE],target/'python'/'source.log',True)
        ready(origin,SOURCE)
        proxies=[]
        for label,(version,flag,port) in ROUTES.items():
            if not version: continue
            cfg=target/'config'/(label+'.cfg')
            cfg.write_text(f"""global
    nbthread 1
    log stdout format raw local0

defaults
    mode http
    log global
    option httplog
    option dontlognull
    timeout connect 2s
    timeout client 15s
    timeout server 15s
"""+("    option http-no-delay\n" if flag else "")+f"""
frontend local_sse
    bind {HOST}:{port}
    use_backend chat if {{ path /v1/chat/completions }}
    default_backend numbers

backend numbers
    server numbered {HOST}:{SOURCE}

backend chat
    server native {HOST}:{SYNTH}
""")
            exe=binaries/f'haproxy-{version}'/'haproxy'
            version_line=sp.check_output([exe,'-v'],text=True,stderr=sp.STDOUT).splitlines()[0]
            assert version in version_line
            record(arm=label,version=version_line,sha256=digest(exe),config_sha256=digest(cfg))
            check=launch([exe,'-c','-f',cfg],target/'proxy'/(label+'.check.log'))
            assert check.wait(10)==0, label
            proc=launch([exe,'-db','-f',cfg],target/'proxy'/(label+'.log'),True)
            ready(proc,port)
            proxies.append(proc)
        time.sleep(.3)
        order=list(ROUTES)
        for i in range(1,args.rounds+1):
            rng.shuffle(order)
            record(trial=i,phase='numbered',order=order)
            group=[]
            for label in order:
                port=ROUTES[label][2] or SOURCE
                file=target/'python'/f'{i:02}_{label}.txt'
                group.append(launch([sys.executable,py,'watch',f'http://{HOST}:{port}/events'],file))
                time.sleep(.015)
            for p in group:
                assert p.wait(10)==0,p.args
            print(now(), 'numbered', i, 'complete',flush=True)
        for i in range(1,args.rounds+1):
            rng.shuffle(order)
            record(trial=i,phase='native',order=order)
            for label in order:
                port=ROUTES[label][2] or SYNTH
                file=target/'native'/f'{i:02}_{label}.txt'
                p=launch([tool,'-L',f'{HOST}:{SYNTH}','-t',f'{HOST}:{port}','-l','-r',5,'-c',5,'-n',200,'-d',5,'-T',0,'-w',10000],file)
                assert p.wait(15)==0, p.args
                assert '5 requests, 5 ok, 0 failed, 1000 tokens' in file.read_text(),file
            print(now(),'native',i,'complete',flush=True)
        time.sleep(.5)
        assert all(p.poll() is None for p in [origin]+proxies)
        record(complete=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('build',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--rounds',type=int,default=10)
    bench(parser.parse_args())
