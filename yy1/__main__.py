import argparse
import os
import secrets
from pathlib import Path

import uvicorn

from .api import create_app
from .config import load
from .link import SerialLink
from .loading import Loading
from .machine import Machine
from .sim import SimBoard, SimCamera, SimWorld


def get_token(name="token", variable="YY1_TOKEN"):
    if os.environ.get(variable):
        return os.environ[variable], variable
    path = Path.home() / ".config" / "yy1" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secrets.token_urlsafe(24))
    return path.read_text().strip(), str(path)


def main():
    parser = argparse.ArgumentParser(prog="yy1")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--sim", action="store_true", help="simulated machine")
    target.add_argument("--serial", metavar="PORT", help="main board serial port")
    parser.add_argument("--config", help="TOML file with measured geometry")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to allow the network")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--sim-speed", type=float, default=1.0)
    parser.add_argument("--sim-camera", choices=("ideal", "stock"), default="ideal",
                        help="stock: the real up-camera's protocol, but no pictures or board marks")
    parser.add_argument("--sim-armed", action="store_true", help="start armed; simulator only")
    args = parser.parse_args()
    if args.sim_armed and not args.sim:
        parser.error("--sim-armed only works with --sim")

    cfg = load(args.config)
    camera = None
    if args.sim and cfg.holder is None:
        cfg.holder = (20.0, 6.0)          # placeholder, like the other simulated positions
    if args.sim:
        link = SimBoard(SimWorld(cfg, speed=args.sim_speed), ("stop", "watchdog", "upcam", "holder"))
        camera = SimCamera(link)
    else:
        link = SerialLink(args.serial)
    if args.sim and args.sim_camera == "stock":
        camera = None                     # Machine then measures as on the real YY1
    machine = Machine(cfg, link, camera,
                      show_code=lambda code: print("ARMING CODE: " + code, flush=True),
                      rack_file=None if args.sim else Path.home() / ".config" / "yy1" / "nozzles.json")
    machine.armed = args.sim_armed
    token, where = get_token()
    agent_token, agent_where = get_token("agent-token", "YY1_AGENT_TOKEN")
    print("Your token: %s\nToken for agents, which cannot arm: %s" % (where, agent_where), flush=True)
    loading = Loading(cfg, None if args.sim else Path.home() / ".config" / "yy1" / "loaded.json")
    uvicorn.run(create_app(machine, token, agent_token, loading), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
