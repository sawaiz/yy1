"""HTTP API, agent (MCP) tools and the status page, behind one token."""
import contextlib
import hmac
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from .jobfile import JobFileError
from .jobs import JobRunner
from .machine import MachineError, NotArmed

PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 2_000_000


class Arm(BaseModel):
    code: str = Field(max_length=20)


class Move(BaseModel):
    x: float
    y: float
    speed: float = 50


class Actuate(BaseModel):
    name: str
    on: bool


class Pick(BaseModel):
    feeder: int
    nozzle: int
    height: float = 0.0
    speed: float = 100
    check_vacuum: bool = True


class Inspect(BaseModel):
    nozzle: int
    footprint: str | None = None
    angle: float = 0.0


class Place(BaseModel):
    nozzle: int
    x: float
    y: float
    rotation: float = 0.0
    height: float = 0.0
    speed: float = 100


class NewJob(BaseModel):
    name: str = Field(max_length=200)
    csv: str


INSTRUCTIONS = """Controls a NeoDen YY1 pick-and-place machine.
Check get_status first. If it is not armed, ask a person at the machine to arm it; you cannot.
Home before moving. Prefer jobs over single steps. Call stop at once if anything looks wrong.
After a stop, a person has to arm the machine again and it has to be homed."""


def build_mcp(machine, jobs):
    mcp = MCPServer("yy1", instructions=INSTRUCTIONS)
    tool = mcp.tool()

    @tool
    def get_status() -> dict:
        """Machine state: armed, homed, position, held parts, and all jobs."""
        return {**machine.status(), "jobs": [j.as_dict() for j in list(jobs.jobs.values())]}

    @tool
    def get_events(after: int = 0) -> list[dict]:
        """Recent events newer than the given event id."""
        return [e for e in list(machine.events) if e["id"] > after]

    @tool
    def stop() -> dict:
        """Stop everything now. Always allowed."""
        return machine.stop("stop requested by an agent")

    @tool
    def home() -> dict:
        """Home all axes. Needed after start-up and after a stop."""
        return machine.home()

    @tool
    def move(x: float, y: float, speed: float = 50) -> dict:
        """Point the down-looking camera at machine position x, y in mm. Speed is 1-100 percent."""
        return machine.move(x, y, speed)

    @tool
    def feed(feeder: int) -> dict:
        """Advance a tape feeder by one part. pick does this by itself."""
        return machine.feed(feeder)

    @tool
    def pick(feeder: int, nozzle: int, height: float = 0.0, speed: float = 100) -> dict:
        """Pick a part from a feeder with nozzle 1 or 2, checking the vacuum."""
        return machine.pick(feeder, nozzle, height, speed)

    @tool
    def inspect_part(nozzle: int, footprint: str = "", angle: float = 0.0) -> dict:
        """Measure a held part with the up camera. Pass the rotation it will be placed at."""
        return machine.inspect(nozzle, footprint, angle)

    @tool
    def place(nozzle: int, x: float, y: float, rotation: float = 0.0, height: float = 0.0) -> dict:
        """Place a held part at board coordinates in mm, corrected if it was inspected."""
        return machine.place(nozzle, x, y, rotation, height)

    @tool
    def discard(nozzle: int) -> dict:
        """Drop a held part in the waste box."""
        return machine.discard(nozzle)

    @tool
    def reload_feeder(feeder: int) -> dict:
        """Mark a tray feeder as full again, after a person refilled it."""
        return machine.reload_feeder(feeder)

    @tool
    def get_image(camera: str = "up") -> Image:
        """Picture from the up or down camera."""
        return Image(data=machine.image(camera), format="png")

    @tool
    def load_job(name: str, csv: str) -> dict:
        """Load a YY1 placement file (its CSV text). Does not start it."""
        return jobs.load(name, csv).as_dict()

    @tool
    def start_job(job_id: int) -> dict:
        """Start a loaded job or resume a paused one. Returns at once; poll get_status."""
        return jobs.start(job_id).as_dict()

    @tool
    def pause_job(job_id: int) -> dict:
        """Pause a job after the current part."""
        return jobs.pause(job_id).as_dict()

    @tool
    def cancel_job(job_id: int) -> dict:
        """Give up on a job that is not running."""
        return jobs.cancel(job_id).as_dict()

    return mcp


class Guard:
    """Token check and body limit for every /api and /mcp request."""

    def __init__(self, app, token):
        self.app, self.expected = app, b"Bearer " + token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] != "/":
            headers = dict(scope["headers"])
            if not hmac.compare_digest(headers.get(b"authorization", b""), self.expected):
                return await JSONResponse({"error": "missing or wrong token"}, 401)(
                    scope, receive, send)
            length = headers.get(b"content-length", b"0")
            if (b"transfer-encoding" in headers or not length.isdigit()
                    or int(length) > MAX_BODY):
                return await JSONResponse({"error": "request too large"}, 413)(
                    scope, receive, send)
        await self.app(scope, receive, send)


def create_app(machine, token):
    if len(token) < 16:
        raise ValueError("the token must have at least 16 characters")
    jobs = JobRunner(machine)
    mcp = build_mcp(machine, jobs)
    # The token already blocks cross-site requests, and the Pi is reached by
    # whatever name the network gives it, so skip the Host header allowlist.
    mcp_app = mcp.streamable_http_app(transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False))

    @contextlib.asynccontextmanager
    async def lifespan(_):
        async with mcp.session_manager.run():
            yield
        machine.close()

    app = FastAPI(title="YY1", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.state.machine, app.state.jobs = machine, jobs

    @app.exception_handler(MachineError)
    async def machine_error(_: Request, error: MachineError):
        return JSONResponse({"error": str(error)}, 403 if isinstance(error, NotArmed) else 409)

    @app.exception_handler(JobFileError)
    async def job_error(_: Request, error: JobFileError):
        return JSONResponse({"error": str(error)}, 422)

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE.read_text()

    @app.get("/api/status")
    def status():
        return {**machine.status(), "jobs": [j.as_dict() for j in list(jobs.jobs.values())]}

    @app.get("/api/events")
    def events(after: int = 0):
        return [e for e in list(machine.events) if e["id"] > after]

    @app.post("/api/arm")
    def arm(body: Arm):
        machine.arm(body.code)
        return {"armed": True}

    @app.post("/api/disarm")
    def disarm():
        machine.disarm()
        return {"armed": False}

    # async on purpose: it must not wait for a free worker thread.
    @app.post("/api/stop")
    async def stop():
        import anyio
        return await anyio.to_thread.run_sync(machine.stop, limiter=anyio.CapacityLimiter(1))

    @app.post("/api/home")
    def home():
        return machine.home()

    @app.post("/api/move")
    def move(b: Move):
        return machine.move(b.x, b.y, b.speed)

    @app.post("/api/actuator")
    def actuator(b: Actuate):
        return machine.actuate(b.name, b.on)

    @app.post("/api/feeders/{slot}/feed")
    def feed(slot: int):
        return machine.feed(slot)

    @app.post("/api/feeders/{slot}/reload")
    def reload_feeder(slot: int):
        return machine.reload_feeder(slot)

    @app.post("/api/pick")
    def pick(b: Pick):
        return machine.pick(b.feeder, b.nozzle, b.height, b.speed, b.check_vacuum)

    @app.post("/api/inspect")
    def inspect(b: Inspect):
        return machine.inspect(b.nozzle, b.footprint, b.angle)

    @app.post("/api/place")
    def place(b: Place):
        return machine.place(b.nozzle, b.x, b.y, b.rotation, b.height, b.speed)

    @app.post("/api/discard/{nozzle}")
    def discard(nozzle: int):
        return machine.discard(nozzle)

    @app.get("/api/image/{which}")
    def image(which: str):
        return Response(machine.image(which), media_type="image/png")

    @app.post("/api/jobs")
    def load(b: NewJob):
        return jobs.load(b.name, b.csv).as_dict()

    @app.get("/api/jobs/{job_id}")
    def job(job_id: int):
        return jobs.get(job_id).as_dict(detail=True)

    @app.post("/api/jobs/{job_id}/{action}")
    def act(job_id: int, action: str):
        if action not in ("start", "pause", "cancel"):
            raise MachineError("action must be start, pause or cancel")
        return getattr(jobs, action)(job_id).as_dict()

    app.mount("/", mcp_app)          # serves /mcp
    app.add_middleware(Guard, token=token)
    return app
