import argparse
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

from .config import load
from .link import LinkError, ProbeLink, SerialLink


def get_token(name="token", variable="YY1_TOKEN"):
    if os.environ.get(variable):
        return os.environ[variable], variable
    path = Path.home() / ".config" / "yy1" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secrets.token_urlsafe(24))
    return path.read_text().strip(), str(path)


def connect(host):
    """Wait for the main board, then let it show that the Pi is on: the rest takes a while to load on a small Pi."""
    link, told = ProbeLink(host), False
    while True:
        try:
            link.resync()
            link.capabilities()
            link.command("M851 S1", timeout=2)
            return link
        except LinkError as error:
            if not told:
                print("waiting for the main board (%s). It needs our firmware, not NeoDen's." % error, flush=True)
                told = True
            time.sleep(2)


def network():
    """This computer's address and Wi-Fi name, for its own screen only."""
    try:
        wifi = subprocess.run(["iwgetid", "-r"], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        wifi = ""
    return "http://%s.local" % socket.gethostname().split(".")[0], wifi or "Not connected"


def main():
    parser = argparse.ArgumentParser(prog="yy1")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--sim", action="store_true", help="simulated machine")
    target.add_argument("--serial", metavar="PORT", help="main board serial port")
    target.add_argument("--probe", metavar="HOST", nargs="?", const="127.0.0.1", help="main board through its D C G pads and OpenOCD (tools/pi)")
    parser.add_argument("--config", help="TOML file with measured geometry")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to allow the network")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--data", metavar="FOLDER", help="where jobs, counts and measurements are kept; the simulator forgets them without it")
    parser.add_argument("--sim-speed", type=float, default=1.0)
    parser.add_argument("--sim-camera", choices=("ideal", "stock"), default="ideal",
                        help="stock: the real cameras' protocol, but no pictures")
    parser.add_argument("--sim-armed", action="store_true", help="start armed; simulator only")
    args = parser.parse_args()
    if args.sim_armed and not args.sim:
        parser.error("--sim-armed only works with --sim")

    link = connect(args.probe) if args.probe else None
    import uvicorn                        # slow on a Pi Zero, so only after the screen says the Pi is on

    from .api import create_app
    from .loading import Loading
    from .machine import Machine
    from .sim import SimBoard, SimCamera, SimWorld

    while True:
        try:
            cfg = load(args.config)
            from .setup import Setup
            folder = Path(args.data) if args.data else None if args.sim else Path.home() / ".config" / "yy1"
            setup = Setup(cfg, folder)
            if not args.sim:
                cfg.calibrated = setup.ready
            break
        except (OSError, ValueError) as error:
            if not link:
                raise
            print("settings file: %s" % error, flush=True)
        link.command("M851 S2", timeout=2)            # the start page says so; look again until it is filled in
        time.sleep(10)
    camera = None
    if args.sim and cfg.holder is None:
        cfg.holder = (20.0, 6.0)          # placeholder, like the other simulated positions
    if args.sim:
        link = SimBoard(SimWorld(cfg, speed=args.sim_speed))
        camera = SimCamera(link)
    elif args.serial:
        link = SerialLink(args.serial)
    if args.sim and args.sim_camera == "stock":
        camera = None                     # Machine then measures as on the real YY1
    machine = Machine(cfg, link, camera, setup=setup,
                      show_code=lambda code: print("ARMING CODE: " + code, flush=True),
                      rack_file=None if args.sim else Path.home() / ".config" / "yy1" / "nozzles.json")
    machine.armed = args.sim_armed
    if folder:
        from .store import LateLog
        machine.on_log = LateLog(folder / "log.jsonl").add
    token, where = get_token()
    agent_token, agent_where = get_token("agent-token", "YY1_AGENT_TOKEN")
    print("Your token: %s\nToken for agents, which cannot arm: %s" % (where, agent_where), flush=True)
    loading = Loading(cfg, folder and folder / "loaded.json")
    app = create_app(machine, token, agent_token, loading, folder)
    if args.probe:
        from .display import ScreenService
        from .panel import Panel
        from .touchscreen import Touchscreen
        address, wifi = network()
        panel = Panel(machine, app.state.jobs, loading, Touchscreen(None), address + ("" if args.port == 80 else ":%d" % args.port),
                      wifi, "Our firmware")
        ScreenService(panel, machine, args.probe, link.screen)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
