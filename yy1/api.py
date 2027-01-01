"""HTTP API, agent (MCP) tools and the status page, behind one token."""
import contextlib
import csv
import functools
import hmac
import io
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from . import boardmap
from .jobfile import JobFileError
from .jobs import JobRunner
from .kicad import Library
from .loading import Loading
from .core import MachineError, NotArmed
from .outline import read as read_outline
from .records import COLUMNS, Records
from .shapes import look_of
from .stock import read_order

PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 2_000_000
PICTURES = ("tape-path.svg", "tape-lock.svg", "tape-extender.svg")          # copies of docs/images, for the Load step
OPEN = ("/", "/guide", *("/" + name for name in PICTURES))


class Arm(BaseModel):
    code: str = Field(default="", max_length=20)
    confirmed: bool = False


class Switch(BaseModel):
    on: bool


class SlotSeen(BaseModel):
    slot: int


class SlotView(BaseModel):
    slot: int
    what: Literal["pickup", "hole", "needle", "nozzle1", "nozzle2"] = "pickup"
    pocket: int | None = None


class LookAt(BaseModel):
    part: str = Field(min_length=1, max_length=60)


class TryTape(BaseModel):
    back: bool = False


class Zoom(BaseModel):
    wide: bool
    lamp: bool = True


class SlotCorrect(BaseModel):
    slot: int
    what: Literal["pickup", "hole"]


class Jog(BaseModel):
    axis: str
    distance: float


Size = Annotated[float, Field(gt=0, le=100)]


class Tape(BaseModel):
    """Millimetres; leave out what is not known."""
    material: str | None = Field(default=None, max_length=40)
    colour: str | None = Field(default=None, max_length=20)
    width: Size | None = None
    pitch: Size | None = None
    pocket: Annotated[list[Size], Field(min_length=3, max_length=3)] | None = None
    body: Annotated[list[Size], Field(min_length=3, max_length=3)] | None = None
    hole: Size | None = None
    edge_to_hole: Size | None = None
    hole_to_part: Size | None = None
    thickness: Size | None = None
    cathode: Literal["holes", "away"] | None = None
    reel: int | None = Field(default=None, ge=0, le=100000)
    source: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=500)


class Loaded(BaseModel):
    part: str = Field(max_length=200)
    footprint: str = Field(default="", max_length=200)
    left: int | None = Field(default=None, ge=0, le=1000000)
    note: str | None = Field(default=None, max_length=200)
    tape: Tape | None = None
    stock: str | None = Field(default=None, max_length=40)


class Wanted(BaseModel):
    part: str = Field(min_length=1, max_length=200)
    footprint: str = Field(default="", max_length=200)
    count: int | None = Field(default=None, ge=0, le=100000)
    note: str = Field(default="", max_length=200)
    stock: str | None = Field(default=None, max_length=40)


class StockItem(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[\w.-]+$")
    mpn: str = Field(min_length=1, max_length=100)
    maker: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=300)
    footprint: str = Field(default="", max_length=60)
    qty: int = Field(ge=0, le=10_000_000)
    note: str = Field(default="", max_length=200)


class Order(BaseModel):
    text: str = Field(max_length=200_000)
    add: bool = True


class LookUp(BaseModel):
    nozzle: int
    thresholds: list[int] = Field(default=[60, 105, 140, 200], min_length=1, max_length=20)
    wide: bool = True
    turn: float = 0
    off_x: float = 0
    off_y: float = 0
    pause: float | None = Field(default=None, ge=0, le=3)


class Shapes(BaseModel):
    x: float
    y: float
    wide: bool = True
    threshold: int = Field(default=120, ge=1, le=255)
    lamp: bool = True


class Left(BaseModel):
    left: int | None = Field(ge=0, le=1000000)


class Needle(BaseModel):
    shifted: bool


class Count(BaseModel):
    qty: int = Field(ge=0, le=10_000_000)


class WantedList(BaseModel):
    parts: list[Wanted] = Field(max_length=200)


class MoveSlot(BaseModel):
    old: int
    new: int


class Move(BaseModel):
    x: float
    y: float
    speed: float = 100


class Actuate(BaseModel):
    name: str
    on: bool


class Pick(BaseModel):
    feeder: int
    nozzle: int
    height: float = 0.0
    speed: float = 100
    check_vacuum: bool = True
    pocket: int | None = None
    footprint: str | None = None
    sense: bool = False


class Photo(BaseModel):
    nozzle: int
    footprint: str
    angle: float = 0.0
    x: float
    y: float
    speed: float = 100
    stand_s: float | None = None


class PartKind(BaseModel):
    part: str
    footprint: str


class Touchdown(BaseModel):
    footprint: str
    slow_mm: float
    speed: float
    grip_s: float


class UpLight(BaseModel):
    stay: bool


class Twins(BaseModel):
    same: bool


class Lowering(BaseModel):
    speed: float
    accel: float = 300.0


class Tune(BaseModel):
    axis: Literal["X", "Y", "I", "J"]
    speed: float
    accel: float


class Current(BaseModel):
    axis: Literal["X", "Y", "Z", "E"]
    percent: float


class Shaper(BaseModel):
    x: float = 0
    y: float = 0
    damping: float = 0.1


class TryAxis(BaseModel):
    axis: Literal["X", "Y"]
    stroke: float = 300
    repeats: int = 2


class TryTurning(BaseModel):
    nozzle: int
    repeats: int = 5


class TryLowering(BaseModel):
    slot: int
    nozzle: int
    strokes: int = 3
    clearance: float = 4.0


class PutBack(BaseModel):
    pocket: int | None = None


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


class Nozzles(BaseModel):
    fitted: dict[int, str]
    places: dict[int, str]


class Change(BaseModel):
    name: str = Field(max_length=20)
    leave_in: int | None = None


class Rehearse(BaseModel):
    nozzle: int
    place: int
    depth: float = 0.0


class Choice(BaseModel):
    key: str = Field(max_length=40)


class NewJob(BaseModel):
    name: str = Field(max_length=200)
    csv: str


class Group(BaseModel):
    """What to do with all parts of one value and package."""
    value: str
    package: str
    slot: int | None = Field(default=None, description="feeder slot, or null to leave these parts out")
    nozzle: int = 1
    mode: int = Field(default=3, description="0 no check, 1 camera, 2 vacuum, 3 camera and vacuum, 4 big chip")
    height: float = Field(default=0.0, description="the part's own height in mm")
    size: tuple[float, float] | None = Field(default=None, description="mm, as the up-camera sees it; needed if the size isn't known")


class KiCad(BaseModel):
    text: str
    inches: bool = False


class Board(BaseModel):
    text: str = Field(max_length=MAX_BODY)


class KiCadJob(KiCad):
    name: str = Field(max_length=200)
    groups: list[Group] = Field(max_length=500)
    marks: list[tuple[float, float]] | None = Field(default=None, max_length=3)


class Marks(BaseModel):
    marks: list[tuple[float, float]] = Field(max_length=3)


INSTRUCTIONS = """Controls a NeoDen YY1 pick-and-place machine.
Check get_status first. If it is not armed, ask a person to arm it; you cannot.
Home before moving. Prefer jobs over single steps. Call stop at once if anything looks wrong.
After a stop, a person has to arm the machine again and it has to be homed."""


def build_mcp(machine, jobs, loading, library, records):
    mcp = MCPServer("yy1", instructions=INSTRUCTIONS)
    tool = mcp.tool()

    def act(function):
        """A tool that changes something: refused while a person has switched agents off."""
        @functools.wraps(function)
        def allowed(*args, **kwargs):
            if not machine.agent_allowed:
                raise MachineError("a person has switched agent control off")
            return function(*args, **kwargs)
        return tool(allowed)

    @tool
    def get_status() -> dict:
        """Machine state: armed, homed, position, held parts, and all jobs."""
        return {**machine.status(), "jobs": [j.as_dict() for j in list(jobs.jobs.values())]}

    @tool
    def get_events(after: int = 0) -> list[dict]:
        """Recent events newer than the given event id."""
        return [e for e in list(machine.events) if e["id"] > after]

    @tool
    def get_loading() -> dict:
        """Which slot needs which part for the current job, and what a person says is loaded."""
        return loading.as_dict(jobs.current())

    @tool
    def find_parts(query: str = "") -> list[dict]:
        """Search the parts someone owns: LCSC number, maker, part number, description, package. Every word must occur; empty lists all.
        qty is everything owned, loaded or not, as counted by people and the machine. slots says where it is loaded and in_machine what is left there, if counted.
        Add the word "shelf" for parts that are not in the machine."""
        return loading.stock.find(query, loading.loaded)

    @tool
    def stop() -> dict:
        """Stop everything now. Always allowed."""
        return machine.stop("stop requested by an agent")

    @act
    def home() -> dict:
        """Home all axes. Needed after start-up and after a stop."""
        return machine.home()

    @act
    def move(x: float, y: float, speed: float = 100) -> dict:
        """Point the down-looking camera at machine position x, y in mm. Speed is 1-100 percent."""
        return machine.move(x, y, speed)

    @act
    def look_for_mark(x: float, y: float) -> dict:
        """Search about 3 mm around machine position x, y with the down-camera and measure the board mark there. The head moves; nothing is lowered."""
        return machine.look_for_mark(x, y)

    @act
    def look_for_shapes(x: float, y: float, wide: bool = True, threshold: int = 120, lamp: bool = True) -> dict:
        """Move the down-camera to machine position x, y and list every bright shape it sees, with size. wide=False zooms in.
        Only a hint: use look_for_mark to measure. The head moves; nothing is lowered."""
        return machine.look_for_shapes(x, y, wide, threshold, lamp)

    @act
    def look_up(nozzle: int, thresholds: list[int] = [60, 105, 140, 200], wide: bool = True, turn: float = 0,
                off_x: float = 0, off_y: float = 0) -> dict:
        """Hold a raised nozzle over the up-camera and list what the camera reports at each threshold, with or without a part.
        Raw answers for tests, not a check: use inspect to accept a part. The head moves; nothing is lowered."""
        return machine.look_up(nozzle, thresholds, wide, turn, off_x, off_y)

    @act
    def zoom_camera(wide: bool, lamp: bool = True) -> dict:
        """Switch the down-camera's own screen between its close and wide view, and its lamp on or off. Nothing moves."""
        return machine.zoom(wide, lamp)

    @act
    def look_at_slot(slot: int, what: str = "pickup") -> dict:
        """Bring the down-camera over a slot's pickup point or sprocket "hole", or the raised "needle", "nozzle1" or "nozzle2" over where it
        would go down, for a person to compare by eye. Nothing is lowered. Only a person can save a correction."""
        return machine.look_at_slot(slot, what)

    @act
    def look_at_part(job_id: int, part: str) -> dict:
        """Bring the down-camera over a part of a job (its designator) or a board mark ("Mark 1"), to compare by eye. Nothing is lowered.
        The first time after homing it finds the board's marks by itself."""
        return jobs.look_at(job_id, part)

    @act
    def feed(feeder: int) -> dict:
        """Advance a tape feeder by one part. pick does this by itself."""
        return machine.feed(feeder)

    @act
    def pick(feeder: int, nozzle: int, height: float = 0.0, speed: float = 100, pocket: int | None = None) -> dict:
        """Pick a part from a feeder with nozzle 1 or 2, checking the vacuum. `pocket` picks from a numbered tray pocket, from 1."""
        return machine.pick(feeder, nozzle, height, speed, pocket=pocket)

    @act
    def inspect_part(nozzle: int, footprint: str = "", angle: float = 0.0) -> dict:
        """Measure a held part with the up camera. Pass the rotation it will be placed at."""
        return machine.inspect(nozzle, footprint, angle)

    @act
    def place(nozzle: int, x: float, y: float, rotation: float = 0.0, height: float = 0.0) -> dict:
        """Place a held part at board coordinates in mm, corrected if it was inspected."""
        return machine.place(nozzle, x, y, rotation, height)

    @act
    def discard(nozzle: int) -> dict:
        """Drop a held part in the waste box."""
        return machine.discard(nozzle)

    @act
    def put_back(nozzle: int, pocket: int | None = None) -> dict:
        """Return a held part to the tray pocket it came from. Prefer this to discard for costly parts.
        `pocket` puts it in another one: only if a person said that pocket is empty."""
        return machine.put_back(nozzle, pocket)

    @act
    def change_nozzle(nozzle: int, name: str) -> dict:
        """Swap the nozzle on head 1 or 2 for one that is in the holder, such as CN400. Jobs do this by themselves.

        get_status shows under "rack" what is where. Only a person can confirm that list, or that a change went well.
        """
        return machine.change_nozzle(nozzle, name)

    @act
    def reload_feeder(feeder: int) -> dict:
        """Mark a tray feeder as full again, after a person refilled it."""
        return machine.reload_feeder(feeder)

    @tool
    def get_image(camera: str = "up") -> Image:
        """Picture from the up or down camera."""
        return Image(data=machine.image(camera), format="png")

    @act
    def load_job(name: str, csv: str) -> dict:
        """Load a YY1 placement file (its CSV text). Does not start it."""
        return jobs.load(name, csv).as_dict()

    @tool
    def read_kicad(positions: str, inches: bool = False) -> dict:
        """Read a KiCad position file (CSV or .pos text). Returns its parts in groups, with suggested slots, checks and board marks.

        Changes nothing. A slot of null means nobody has said where that part is loaded: ask, don't guess.
        """
        return library.draft(positions, loading, inches)

    @act
    def load_kicad_job(name: str, positions: str, groups: list[Group], marks: list[tuple[float, float]] | None = None,
                       inches: bool = False) -> dict:
        """Make a job from a KiCad position file and one decision for every group from read_kicad. Does not start it.

        Leave marks out to use the suggested ones; an empty list means none.
        """
        return from_kicad(name, positions, groups, marks, inches)

    @tool
    def get_part_trends() -> list[dict]:
        """Signs of a worn nozzle or a bad feeder, from the measurements of recent parts."""
        return records.trends(machine.cfg)

    def from_kicad(name, positions, groups, marks, inches):
        groups = [g.model_dump() for g in groups]
        source = {"text": positions, "groups": [dict(g) for g in groups], "marks": marks, "inches": inches}
        job = jobs.load(name, library.build(positions, groups, marks, inches, loading), kicad=source)
        library.remember(groups)
        return job.as_dict()
    mcp.from_kicad = from_kicad
    jobs.rebuild = lambda k: library.build(k["text"], [dict(g) for g in k["groups"]], k["marks"], k["inches"], loading)

    @tool
    def list_saved_jobs() -> list[dict]:
        """Jobs in progress and every saved job, with the key that choose_job takes."""
        return jobs.choices()

    @act
    def choose_job(key: str) -> dict:
        """Make a saved or waiting job the next one. Does not start it, and nothing moves."""
        return jobs.choose(key).as_dict()

    @act
    def set_board_marks(job_id: int, marks: list[tuple[float, float]]) -> dict:
        """Say where up to three board marks are, as x, y in mm on the board. The down-camera finds them at every start.

        Two or three, far apart, correct the board's shift and turn. One corrects only the shift.
        """
        return jobs.set_marks(job_id, marks).as_dict()

    @act
    def start_job(job_id: int) -> dict:
        """Start a loaded job or resume a paused one. Returns at once; poll get_status."""
        return jobs.start(job_id).as_dict()

    @act
    def pause_job(job_id: int) -> dict:
        """Pause a job after the current part."""
        return jobs.pause(job_id).as_dict()

    @act
    def cancel_job(job_id: int) -> dict:
        """Give up on a job that is not running."""
        return jobs.cancel(job_id).as_dict()

    return mcp


class Guard:
    """Token check and body limit for every /api and /mcp request.

    A person's token opens everything. An agent's token cannot arm the machine, lift the agent switch or
    vouch for the nozzles, or start the movement calibration, which someone has to film.
    """
    people_only = ("/api/arm", "/api/agent", "/api/nozzles", "/api/nozzles/checked", "/api/nozzles/free", "/api/nozzles/rehearse", "/api/nozzles/same", "/api/shake", "/api/setup/check", "/api/setup/correct")

    def __init__(self, app, token, agent_token, machine):
        self.app, self.machine = app, machine
        self.expected = b"Bearer " + token.encode()
        self.agent = b"Bearer " + agent_token.encode() if agent_token else None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] not in OPEN:    # static pages, no data
            headers = dict(scope["headers"])
            given = headers.get(b"authorization", b"")
            agent = bool(self.agent) and hmac.compare_digest(given, self.agent)
            if not agent and not hmac.compare_digest(given, self.expected):
                return await JSONResponse({"error": "missing or wrong token"}, 401)(
                    scope, receive, send)
            path = scope["path"].rstrip("/")
            if agent and path.startswith("/api") and scope["method"] != "GET" and path != "/api/stop":
                if path in self.people_only or path.startswith(("/api/loading/", "/api/stock", "/api/saved")) or not self.machine.agent_allowed:
                    return await JSONResponse({"error": "only a person may do this"}, 403)(
                        scope, receive, send)
            length = headers.get(b"content-length", b"0")
            if (b"transfer-encoding" in headers or not length.isdigit()
                    or int(length) > MAX_BODY):
                return await JSONResponse({"error": "request too large"}, 413)(
                    scope, receive, send)
        await self.app(scope, receive, send)


def create_app(machine, token, agent_token=None, loading=None, folder=None):
    """`folder` keeps jobs, measurements and part choices across restarts; without it they are forgotten."""
    if len(token) < 16 or agent_token is not None and len(agent_token) < 16:
        raise ValueError("the token must have at least 16 characters")
    if token == agent_token:
        raise ValueError("people and agents need different tokens")
    loading = loading or Loading(machine.cfg)
    loading.attach(machine)
    records = Records(folder and Path(folder) / "measurements.jsonl")
    library = Library(machine.cfg, folder and Path(folder) / "parts.json")      # before the jobs: they need its sizes
    jobs = JobRunner(machine, folder and Path(folder) / "jobs", records, loading)
    boards = folder and Path(folder) / "boards"
    if boards:
        boardmap.remember(boards)
    mcp = build_mcp(machine, jobs, loading, library, records)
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
    app.state.machine, app.state.jobs, app.state.loading = machine, jobs, loading

    @app.exception_handler(MachineError)
    async def machine_error(_: Request, error: MachineError):
        return JSONResponse({"error": str(error)}, 403 if isinstance(error, NotArmed) else 409)

    @app.exception_handler(JobFileError)
    async def job_error(_: Request, error: JobFileError):
        return JSONResponse({"error": str(error)}, 422)

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE.read_text()

    @app.get("/guide")
    def guide():
        return FileResponse(PAGE.with_name("guide.html"), media_type="text/html")

    def picture(name):
        return lambda: FileResponse(PAGE.with_name("pictures") / name, media_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})
    for name in PICTURES:
        app.get("/" + name)(picture(name))

    @app.get("/api/setup")
    def setup_summary():
        return machine.setup.summary() if machine.setup else {"ready": True, "fields": []}

    @app.post("/api/setup/check")
    def setup_check(b: SlotSeen):
        return machine.check_setup(b.slot)

    @app.post("/api/setup/correct")
    def setup_correct(b: SlotCorrect):
        return machine.correct_slot(b.slot, b.what)

    @app.post("/api/zoom")
    def zoom(b: Zoom):
        return machine.zoom(b.wide, b.lamp)

    @app.post("/api/look_at_slot")
    def look_at_slot(b: SlotView):
        return machine.look_at_slot(b.slot, b.what, b.pocket)

    @app.get("/api/status")
    def status():
        current = jobs.current()
        needs = loading.needs(current)
        slots = [n["slot"] for n in needs]
        return {**machine.status(), "current_job": current.id if current else None, "next_job": jobs.next_id, "same_nozzles": jobs.same_nozzles(),
                "slots_used": slots, "slots_missing": [n["slot"] for n in needs if n["to_go"] and not n["loaded"]],
                "slots_unchecked": {n: why for n in slots if (why := machine.slot_problem(n))},
                "stock": loading.warnings(jobs.current()), "choices": jobs.choices(), "jobs": [j.as_dict() for j in list(jobs.jobs.values())]}

    @app.get("/api/events")
    def events(after: int = 0):
        return [e for e in list(machine.events) if e["id"] > after]

    @app.post("/api/arm")
    def arm(body: Arm):
        if body.confirmed:                # the Guard keeps agents out of here
            machine.arm_by_person("from the web page")
        else:
            machine.arm(body.code)
        return {"armed": True}

    @app.post("/api/disarm")
    def disarm():
        machine.disarm()
        return {"armed": False}

    @app.post("/api/agent")
    def agent(body: Switch):
        machine.allow_agent(body.on)
        return {"agent_allowed": machine.agent_allowed}

    @app.post("/api/jog")
    def jog(b: Jog):
        return machine.jog(b.axis, b.distance)

    @app.get("/api/loading")
    def get_loading():
        return loading.as_dict(jobs.current())

    @app.get("/api/stock")
    def stock(q: str = ""):
        return [{**item, "look": look_of(item)} for item in loading.stock.find(q, loading.loaded)]

    @app.post("/api/stock")
    def stock_put(b: StockItem):
        loading.stock.put([b.model_dump()])
        return stock()

    @app.post("/api/stock/order")
    def stock_order(b: Order):
        loading.stock.put(read_order(b.text), b.add)
        return stock()

    @app.post("/api/stock/{item}")
    def stock_count(item: str, b: Count):
        loading.stock.set_count(item, b.qty)
        return stock()

    @app.delete("/api/stock/{item}")
    def stock_remove(item: str):
        loading.stock.remove(item)
        return stock()

    @app.post("/api/loading/wanted")
    def want(b: WantedList):
        loading.want([w.model_dump(exclude_none=True) | {"count": w.count} for w in b.parts])
        return loading.as_dict(jobs.current())

    @app.post("/api/loading/{slot}")
    def set_loaded(slot: int, b: Loaded):
        with jobs._lock:
            machine.manual_allowed()
            loading.set(slot, b.part, b.footprint, b.left, b.note, b.tape and b.tape.model_dump(exclude_none=True), b.stock)
        return loading.as_dict(jobs.current())

    @app.post("/api/loading/{slot}/count")
    def loading_count(slot: int, b: Left):
        with jobs._lock:
            machine.manual_allowed()
            loading.count(slot, b.left)
        return loading.as_dict(jobs.current())

    @app.post("/api/loading/{slot}/needle")
    def loading_needle(slot: int, b: Needle):
        with jobs._lock:
            machine.manual_allowed()
            loading.set_needle(slot, b.shifted)
        return loading.as_dict(jobs.current())

    @app.delete("/api/loading/{slot}")
    def clear_loaded(slot: int):
        with jobs._lock:
            machine.manual_allowed()
            loading.clear(slot)
        return loading.as_dict(jobs.current())

    # async on purpose: it must not wait for a free worker thread.
    @app.post("/api/stop")
    async def stop():
        import anyio
        return await anyio.to_thread.run_sync(machine.stop, limiter=anyio.CapacityLimiter(1))

    @app.post("/api/home")
    def home():
        return machine.home()

    @app.post("/api/shake")
    def shake():
        jobs.shake()
        return machine.status()["shake"]

    @app.post("/api/shake/end")
    def end_shake():
        machine.end_shake()
        return machine.status()["shake"]

    @app.post("/api/move")
    def move(b: Move):
        return machine.move(b.x, b.y, b.speed)

    @app.post("/api/look_for_mark")
    def look_for_mark(b: Move):
        return machine.look_for_mark(b.x, b.y)

    @app.post("/api/look_for_shapes")
    def look_for_shapes(b: Shapes):
        return machine.look_for_shapes(b.x, b.y, b.wide, b.threshold, b.lamp)

    @app.post("/api/up_light")
    def up_light(b: UpLight):
        """Leave the up-camera's light on between checks."""
        machine.keep_up_light(b.stay)
        return {"stays_on": b.stay}

    @app.post("/api/look_up")
    def look_up(b: LookUp):
        return machine.look_up(b.nozzle, b.thresholds, b.wide, b.turn, b.off_x, b.off_y, b.pause)

    @app.post("/api/tune")
    def tune(b: Tune):
        return machine.set_motion(b.axis, b.speed, b.accel)

    @app.post("/api/tune/current")
    def tune_current(b: Current):
        return machine.set_current(b.axis, b.percent)

    @app.post("/api/tune/shaper")
    def tune_shaper(b: Shaper):
        return machine.set_shaper(b.x, b.y, b.damping)

    @app.post("/api/tune/try")
    def try_axis(b: TryAxis):
        return machine.try_axis(b.axis, b.stroke, b.repeats)

    @app.post("/api/tune/turning")
    def try_turning(b: TryTurning):
        return machine.try_turning(b.nozzle, b.repeats)

    @app.post("/api/touchdown")
    def touchdown(b: Touchdown):
        return machine.set_touchdown(b.footprint, b.slow_mm, b.speed, b.grip_s)

    @app.post("/api/nozzles/same")
    def same_nozzles(b: Twins):
        """A person says both heads carry the same nozzle, so small parts can go on either."""
        jobs.set_twins(b.same)
        return {"same": jobs.twins}

    @app.post("/api/lowering")
    def lowering(b: Lowering):
        return machine.set_lowering(b.speed, b.accel)

    @app.post("/api/lowering/try")
    def try_lowering(b: TryLowering):
        return machine.try_lowering(b.slot, b.nozzle, b.strokes, b.clearance)

    @app.post("/api/lowering/check")
    def check_height():
        return machine.check_height()

    @app.post("/api/actuator")
    def actuator(b: Actuate):
        return machine.actuate(b.name, b.on)

    @app.post("/api/feeders/{slot}/feed")
    def feed(slot: int):
        return machine.feed(slot)

    @app.post("/api/feeders/{slot}/try")
    def try_tape(slot: int, b: TryTape):
        return machine.try_tape(slot, b.back)

    @app.post("/api/feeders/{slot}/reload")
    def reload_feeder(slot: int):
        return machine.reload_feeder(slot)

    @app.post("/api/pick")
    def pick(b: Pick):
        return machine.pick(b.feeder, b.nozzle, b.height, b.speed, b.check_vacuum, b.pocket, b.footprint, b.sense)

    @app.post("/api/inspect")
    def inspect(b: Inspect):
        return machine.inspect(b.nozzle, b.footprint, b.angle)

    @app.post("/api/photo")
    def photo(b: Photo):
        """One camera photo, then on to x, y on the board. Never lowers. result: true good, false in doubt, null not possible."""
        return {"result": machine.photo(b.nozzle, b.footprint, b.angle, b.x, b.y, b.speed, stand_s=b.stand_s), "look": machine.last_look}

    @app.post("/api/looks/again")
    def looks_again(b: PartKind):
        """Trust one photo of this kind of part again, and count afresh."""
        records.trust_again(b.part, b.footprint)
        return {"trends": records.trends(machine.cfg)}

    @app.post("/api/place")
    def place(b: Place):
        return machine.place(b.nozzle, b.x, b.y, b.rotation, b.height, b.speed)

    @app.post("/api/discard/{nozzle}")
    def discard(nozzle: int):
        return machine.discard(nozzle)

    @app.post("/api/put_back/{nozzle}")
    def put_back(nozzle: int, b: PutBack | None = None):
        return machine.put_back(nozzle, b.pocket if b else None)

    @app.post("/api/nozzles")
    def confirm_nozzles(b: Nozzles):
        machine.confirm_nozzles(b.fitted, b.places)
        return machine.rack.as_dict()

    @app.post("/api/nozzles/checked")
    def nozzle_checked():
        machine.nozzle_checked()
        return machine.rack.as_dict()

    @app.post("/api/nozzles/free")
    def free_head():
        machine.free_head()
        return machine.rack.as_dict()

    @app.post("/api/nozzles/rehearse")
    def rehearse(b: Rehearse):
        return machine.rehearse_change(b.nozzle, b.place, b.depth)

    @app.post("/api/nozzles/{nozzle}/change")
    def change_nozzle(nozzle: int, b: Change):
        return machine.change_nozzle(nozzle, b.name, b.leave_in)

    @app.get("/api/image/{which}")
    def image(which: str):
        return Response(machine.image(which), media_type="image/png")

    @app.post("/api/choose")
    def choose(b: Choice):
        return jobs.choose(b.key).as_dict()

    @app.post("/api/saved/{number}/delete")
    def delete_saved(number: int):
        jobs.delete_saved(number)
        return jobs.choices()

    @app.post("/api/jobs")
    def load(b: NewJob):
        return jobs.load(b.name, b.csv).as_dict()

    @app.get("/api/jobs/{job_id}")
    def job(job_id: int):
        detail = jobs.get(job_id).as_dict(detail=True)
        for part in detail["placements"]:
            package = part["footprint"].upper()
            part["size"] = machine.cfg.footprints.get(package)
            part["pin1"] = machine.cfg.pin1.get(package)
        edge = boardmap.outline(boardmap.spots(jobs.get(job_id), machine.cfg.footprints))
        return {**detail, "board_size": machine.cfg.board_size, "edge": [[(round(x, 3), round(y, 3)) for x, y in line] for line in edge]}

    @app.post("/api/jobs/{job_id}/look")
    def look_at_part(job_id: int, b: LookAt):
        return jobs.look_at(job_id, b.part)

    @app.post("/api/boards")
    def add_board(b: Board):
        """The outline from a KiCad board file, so that the board map can draw it."""
        try:
            board = read_outline(b.text)
        except (ValueError, TypeError, IndexError) as error:
            raise MachineError("That board file can't be drawn: %s" % error) from error
        boardmap.add(board, boards)
        job = jobs.current()
        fits = bool(job and boardmap.outline(boardmap.spots(job, machine.cfg.footprints)))
        return {"parts": len(board["parts"]), "fits_job": fits}

    @app.post("/api/kicad")
    def read_kicad(b: KiCad):
        return library.draft(b.text, loading, b.inches)

    @app.post("/api/kicad/job")
    def kicad_job(b: KiCadJob):
        return mcp.from_kicad(b.name, b.text, b.groups, b.marks, b.inches)

    @app.get("/api/measurements")
    def measurements(count: int = 200):
        return {"trends": records.trends(machine.cfg), "rows": records.latest(max(1, min(count, 5000)))}

    @app.get("/api/measurements.csv")
    def measurements_csv():
        out = io.StringIO()
        rows = csv.DictWriter(out, COLUMNS)
        rows.writeheader()
        rows.writerows(records.latest(5000))
        return Response(out.getvalue(), media_type="text/csv")

    @app.post("/api/jobs/{job_id}/marks")
    def set_marks(job_id: int, b: Marks):
        return jobs.set_marks(job_id, b.marks).as_dict()

    @app.post("/api/jobs/{job_id}/slot")
    def move_slot(job_id: int, b: MoveSlot):
        jobs.move_slot(job_id, b.old, b.new)
        return loading.as_dict(jobs.current())

    @app.post("/api/jobs/{job_id}/{action}")
    def act(job_id: int, action: str):
        if action not in ("start", "pause", "cancel", "skip", "select", "retry_save"):
            raise MachineError("action must be start, pause, skip, cancel, select or retry_save")
        return getattr(jobs, action)(job_id).as_dict()

    app.mount("/", mcp_app)          # serves /mcp
    app.add_middleware(Guard, token=token, agent_token=agent_token, machine=machine)
    return app
