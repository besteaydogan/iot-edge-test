"""Deney yurutucu (docs/02_MIMARI.md 3.6, docs/01 4).

python -m edgebuf.runner --profile quick [--only-strategy ram] [--only-scenario crash] [--reps N]
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .common import BROKER_PORT, HOST, META_KEYS, PROXY_PORT, RESULTS_DIR, ROOT, load_profile

RAW_DIR = RESULTS_DIR / "raw"


def _env() -> dict:
    env = dict(os.environ)
    src = str(ROOT / "src")
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else src
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _spawn(mod: str, args: list, log: Path) -> subprocess.Popen:
    fh = open(log, "ab")
    p = subprocess.Popen([sys.executable, "-m", f"edgebuf.{mod}", *map(str, args)],
                         cwd=str(ROOT), env=_env(), stdout=fh, stderr=subprocess.STDOUT)
    p._logfh = fh  # type: ignore[attr-defined]
    return p


def _kill(p) -> None:
    if p is None:
        return
    try:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
    except Exception:
        pass
    try:
        p._logfh.close()
    except Exception:
        pass


def _sleep_until(t: float) -> None:
    d = t - time.time()
    if d > 0:
        time.sleep(d)


def run_id_for(scenario, strategy, rate, outage, rep) -> str:
    return f"{scenario}_{strategy}_r{rate}_o{outage}_rep{rep}"


def run_one(prof: dict, scenario: str, strategy: str, rate: int, outage: float, rep: int,
            external_broker: bool = False) -> dict:
    run_id = run_id_for(scenario, strategy, rate, outage, rep)
    run_dir = RAW_DIR / run_id
    if run_dir.exists():
        shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True, exist_ok=True)

    warmup, recovery = float(prof["warmup_s"]), float(prof["recovery_s"])
    cooldown, drain_to = float(prof["cooldown_s"]), float(prof["drain_timeout_s"])
    duration = warmup + outage + recovery
    max_messages = int(prof["capacity_ratio"] * rate * outage) if scenario == "capacity" else 0

    meta = {k: None for k in META_KEYS}
    meta.update(run_id=run_id, scenario=scenario, strategy=strategy, rate=rate, outage_s=outage,
                rep=rep, sensors=prof["sensors"], payload=prof["payload"], max_messages=max_messages)

    broker = netem = coll = gw = None
    recv = run_dir / "received.csv"
    stop_file = Path(str(recv) + ".stop")

    def gw_args(instance: int, dur: float) -> list:
        return ["--strategy", strategy, "--rate", rate, "--sensors", prof["sensors"],
                "--payload", prof["payload"], "--broker-port", PROXY_PORT,
                "--run-dir", run_dir, "--instance", instance, "--max-messages", max_messages,
                "--sqlite-sync", prof["sqlite_sync"], "--duration", f"{dur:.3f}",
                "--drain-timeout", drain_to]

    try:
        from .netem import NetEm
        if not external_broker:
            from .broker import Broker
            broker = Broker(HOST, BROKER_PORT)
            broker.start()
        netem = NetEm(PROXY_PORT, BROKER_PORT, HOST)
        netem.start()

        coll = _spawn("collector", ["--broker-port", BROKER_PORT, "--out", recv], run_dir / "collector.log")
        time.sleep(1.0)

        t0 = time.time()
        meta["t_start"] = t0
        gw = _spawn("gateway", gw_args(0, duration), run_dir / "gateway0.log")
        t_prod_end = t0 + duration
        meta["t_prod_end"] = t_prod_end

        _sleep_until(t0 + warmup)
        netem.down()
        t_down = time.time()
        meta["t_down"] = t_down

        if scenario == "crash":
            _sleep_until(t_down + outage / 2)
            gw.kill()
            meta["t_kill"] = time.time()
            gw.wait(timeout=10)
            gw._logfh.close()
            remaining = max(1.0, t_prod_end - time.time())
            gw = _spawn("gateway", gw_args(1, remaining), run_dir / "gateway1.log")
            meta["t_restart"] = time.time()

        _sleep_until(t_down + outage)
        netem.up()
        meta["t_up"] = time.time()

        _sleep_until(t_prod_end)
        try:
            gw.wait(timeout=drain_to + 30)
        except subprocess.TimeoutExpired:
            print(f"  [uyari] {run_id}: gateway zaman asimi, oldurulüyor")
            _kill(gw)
        time.sleep(cooldown)
        stop_file.touch()
        try:
            coll.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _kill(coll)
        meta["t_end"] = time.time()
    finally:
        _kill(gw)
        _kill(coll)
        for obj in (netem, broker):
            try:
                if obj is not None:
                    obj.stop()
            except Exception:
                pass
        if meta["t_end"] is None:
            meta["t_end"] = time.time()
        (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        time.sleep(0.3)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Deney yurutucu")
    ap.add_argument("--profile", default="quick")
    ap.add_argument("--only-strategy")
    ap.add_argument("--only-scenario")
    ap.add_argument("--reps", type=int)
    ap.add_argument("--external-broker", action="store_true",
                    help="Broker baslatma (harici Mosquitto 127.0.0.1:18830)")
    ap.add_argument("--no-analysis", action="store_true")
    ap.add_argument("--out", help="Cikti klasoru (varsayilan: results/<profil>)")
    args = ap.parse_args(argv)

    global RAW_DIR
    out_dir = Path(args.out) if args.out else RESULTS_DIR / args.profile
    RAW_DIR = out_dir / "raw"

    prof = load_profile(args.profile)
    strategies = [args.only_strategy] if args.only_strategy else prof["strategies"]
    scenarios = [args.only_scenario] if args.only_scenario else prof["scenarios"]
    reps = args.reps or prof["repetitions"]

    combos = [c for c in itertools.product(range(1, reps + 1), scenarios, prof["rates"],
                                           prof["outages_s"], strategies)
              if not (c[1] == "capacity" and c[4] == "direct")]  # direct'in tamponu yok
    total = len(combos)
    t_all = time.time()
    for i, (rep, sc, rate, outage, st) in enumerate(combos, 1):
        t = time.time()
        rid = run_id_for(sc, st, rate, outage, rep)
        try:
            run_one(prof, sc, st, rate, outage, rep, args.external_broker)
            status = "ok"
        except Exception as e:  # kosu hatasi digerlerini durdurmasin
            status = f"HATA {e!r}"
        print(f"[{i}/{total}] {rid} {status} ({time.time() - t:.1f}s)", flush=True)
    print(f"Toplam sure: {time.time() - t_all:.0f}s")

    if not args.no_analysis:
        from . import analysis
        analysis.main(["--raw", str(RAW_DIR), "--out", str(out_dir)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
