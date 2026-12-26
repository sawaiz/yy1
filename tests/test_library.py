"""The parts someone owns: reading an order, searching, matching a job's names, and counts that follow the reel."""
import pytest
from fastapi.testclient import TestClient

from conftest import EXAMPLE
from yy1.api import create_app
from yy1.jobs import JobRunner
from yy1.loading import Loading
from yy1.machine import MachineError
from yy1.stock import StockError, read_order, suits
from yy1.tapes import describe
from test_api import server  # noqa: F401

ORDER = """LCSC #\tManufacturer\tMPN\tDescription\tQty\tUnit\tTotal
C2286\tHubei KENTO Elec\tKT-0603R\tLED 0603 red, 615–630 nm, 20 mA\t5,000\t$0.0036\t$18.00
C965793\tXINGLIGHT\tXL-1005UGC\tLED 0402 emerald green, 516–531 nm\t1,000\t$0.0052\t$5.20
C25744\tUNI-ROYAL\t0402WGF1002TCE\t10 kΩ thick film resistor, 0402, ±1%, 62.5 mW, 50 V, ±100 ppm/°C\t1,000\t$0.0005\t$0.50

LCSC #\tManufacturer\tMPN\tDescription\tQty\tUnit\tTotal
C1525\tSamsung\tCL05B104KO5NNNC\t100 nF 16 V X7R 0402 ceramic capacitor\t1,000\t$0.0009\t$0.90
C52923\tSamsung\tCL05A105KA5NQNC\t1 µF 25 V X5R ±10% 0402 ceramic capacitor\t1,000\t$0.0023\t$2.30
C95239\tST\tSTM8L151G4U6\tSTM8L151 16 MHz MCU, UFQFPN-28\t55\t$0.9340\t$51.37
C967633\tST\tLSM6DS3TR-C\tAccelerometer/gyroscope IMU, LGA-14\t55\t$0.7538\t$41.46
"""


def test_an_order_is_read():
    items = {i["id"]: i for i in read_order(ORDER)}
    assert len(items) == 7 and items["C2286"]["qty"] == 5000 and items["C25744"]["footprint"] == "0402"
    assert items["C95239"]["footprint"] == "UFQFPN-28"
    csv = 'LCSC Part Number,Manufacture Part Number,Manufacturer,Package,Description,Order Qty.\nC1,ABC,Me,0603,"a, b",20\n'
    assert read_order(csv)[0] | {"note": ""} == {"id": "C1", "mpn": "ABC", "maker": "Me", "footprint": "0603", "description": "a, b", "qty": 20, "note": ""}
    for bad in ("", "hello", "C1\tx\t5", ORDER + "C9\tbroken\n", "LCSC #\tQty\n"):
        with pytest.raises(StockError):
            read_order(bad)


@pytest.mark.parametrize("part,footprint,found", [
    ("10k", "0402", {"C25744": "same"}), ("10K", "R_0402_1005Metric", {"C25744": "same"}), ("100nF", "C_0402", {"C1525": "same"}), ("0.1uF", "0402", {"C1525": "same"}),
    ("1u", "0402", {"C52923": "same"}), ("LED", "0402", {"C965793": "choose"}), ("STM8L151G4U6", "QFN-28", {"C95239": "same"}),
    ("LSM6DSM", "LGA-14_3x2.5mm", {}), ("10k", "0603", {}), ("1k", "0402", {}), ("100k", "0402", {}), ("4k7", "0402", {}), ("10n", "0402", {}), ("100p", "0402", {}), ("", "0402", {})])
def test_only_what_fits_is_offered(part, footprint, found):
    assert {i["id"]: suits(i, part, footprint) for i in read_order(ORDER) if suits(i, part, footprint)} == found


def test_search_and_counts_over_the_network(server):  # noqa: F811
    rig, http = server
    assert len(http.post("/api/stock/order", json={"text": ORDER}).json()) == 7
    ids = lambda q: {i["id"] for i in http.get("/api/stock", params={"q": q}).json()}
    assert ids("0402 led") == {"C965793"} and ids("st mcu") == {"C95239"} and ids("c1525") == {"C1525"} and not ids("0402 purple")
    http.post("/api/stock/order", json={"text": ORDER})                     # a second, equal order
    assert next(i for i in http.get("/api/stock").json() if i["id"] == "C1525")["qty"] == 2000
    assert http.post("/api/loading/3", json={"part": "x", "stock": "C404"}).status_code == 409
    d = http.post("/api/loading/3", json={"part": "0402WGF1002TCE", "footprint": "0402", "left": 900, "stock": "C25744"}).json()
    assert d["others"][0]["tape"]["pitch"] == 2 and "UNI-ROYAL" in d["others"][0]["tape"]["source"]
    here = next(i for i in http.get("/api/stock").json() if i["id"] == "C25744")
    assert here["slots"] == [3] and here["in_machine"] == 900 and "C25744" not in ids("shelf")
    rig.machine.on_stock(3, 100, 0)                                         # as the machine does for each part
    assert next(i for i in http.get("/api/loading").json()["others"])["left"] == 800
    http.request("DELETE", "/api/loading/3")
    here = next(i for i in http.get("/api/stock").json() if i["id"] == "C25744")
    assert here["slots"] == [] and here["qty"] == 1900                      # of 2000: only what was used is gone
    http.request("DELETE", "/api/stock/C25744")
    assert "C25744" not in ids("") and http.post("/api/stock/C25744", json={"qty": 1}).status_code == 409


def test_agents_may_look_but_not_change(make_rig):
    person, agent = ({"Authorization": "Bearer " + t} for t in ("person-token-0123456789", "agent-token-0123456789"))
    with TestClient(create_app(make_rig().machine, "person-token-0123456789", "agent-token-0123456789")) as http:
        http.post("/api/agent", json={"allowed": True}, headers=person)
        assert http.post("/api/stock/order", json={"text": ORDER}, headers=person).status_code == 200
        assert len(http.get("/api/stock?q=led", headers=agent).json()) == 2
        for path, body in (("stock", {"id": "C1", "mpn": "x", "qty": 1}), ("stock/order", {"text": ORDER}), ("stock/C1525", {"qty": 1}), ("loading/3/needle", {"shifted": True})):
            assert http.post("/api/" + path, json=body, headers=agent).status_code == 403
        assert http.delete("/api/stock/C1525", headers=agent).status_code == 403


def test_a_library_reel_counts_for_the_job(make_rig, tmp_path):
    rig = make_rig()
    loading = Loading(rig.cfg, tmp_path / "loaded.json")
    loading.stock.put(read_order(ORDER.replace("0402", "0603").replace("CL05B104", "CL10B104")))
    job = JobRunner(rig.machine, tmp_path / "jobs", None, loading).load("b", EXAMPLE)
    need = next(n for n in loading.to_load(loading.needs(job)) if n["part"] == "10k")
    assert [r["id"] for r in need["reels"]] == ["C25744"] and need["reels"][0]["sure"]
    loading.set(need["slot"], "0402WGF1002TCE", "0603", 50, stock="C25744")
    assert next(n for n in loading.needs(job) if n["part"] == "10k")["loaded"]
    back = Loading(rig.cfg, tmp_path / "loaded.json")                       # and all of it survives a restart
    assert back.stock.items == loading.stock.items and back.holds(need["slot"], "10k", "0603")


def test_leds_sit_four_millimetres_apart():
    assert describe("LED", "0402")["pitch"] == 4 and describe("10k", "0402")["pitch"] == 2
    for part in ("BL-HUB37A-AV-TRB", "TZ-P2-0402YTIA1-0.45T", "XL-1005UGC"):
        from yy1.tapes import from_datasheet
        t = describe(part, "0402", "LED", from_datasheet(part))
        assert t["pitch"] == 4 and t["cathode"] == "holes" and "colour" in t["guessed"] and t["kind"] == "led"


@pytest.mark.parametrize("pitch", [2, 4, 8, 12, 16])
@pytest.mark.parametrize("slot", [1, 27])
def test_each_tape_is_pulled_by_its_own_spacing(make_rig, tmp_path, slot, pitch):
    rig = make_rig()
    rig.ready()
    loading = Loading(rig.cfg, tmp_path / "loaded.json")
    loading.attach(rig.machine)
    rig.world.pitch[slot] = pitch
    loading.set(slot, "x", "0402", 50, tape={"pitch": pitch})
    for n in range(1, 6):                                                   # odd, so a 2 mm tape ends halfway
        rig.machine.feed(slot)
        assert rig.world.tape_ready[slot] and rig.world.pulled[slot] == pytest.approx(n * pitch) and not rig.world.crashes
    assert loading.left(slot) == 45
    back = Loading(rig.cfg, tmp_path / "loaded.json")                       # the halfway state survives a restart
    assert back.shifted == ({slot} if pitch == 2 else set())
    loading.set(slot, "another", "0402")
    assert not rig.machine.shifted


@pytest.mark.parametrize("pitch", [2, 4, 8, 12, 16])
@pytest.mark.parametrize("slot", [1, 27])
def test_a_tape_can_be_moved_back(make_rig, slot, pitch):
    rig = make_rig()
    rig.ready()
    m, loading = rig.machine, Loading(rig.cfg)
    loading.attach(m)
    rig.world.pitch[slot] = pitch
    loading.set(slot, "x", "0402", 50, tape={"pitch": pitch})
    at = 0
    for step in (1, 1, 1, -1, -1, 1, -1, -1, -1, 1):                        # through both halves of a 2 mm tape, and past the start
        m.try_tape(slot, back=step < 0)
        at += step
        assert rig.world.pulled[slot] == pytest.approx(at * pitch) and rig.world.tape_ready[slot] and not rig.world.crashes
        assert not rig.board.on["D"] and not rig.board.on["L"] and not rig.board.on["R"]
        f = rig.cfg.feeders[slot]
        assert (m.position["X"], m.position["Y"]) == pytest.approx((f.x, f.y), abs=.01)
    assert loading.left(slot) == 50 - at and (slot in m.shifted) == (pitch == 2 and at % 2 == 1)


def test_a_sticking_needle_is_worked_loose_or_reported(make_rig):
    rig = make_rig()
    rig.ready()
    m, loading = rig.machine, Loading(rig.cfg)
    loading.attach(m)
    loading.set(1, "x", "0402", 50, tape={"pitch": 4})
    rig.board.sticky = 2
    m.try_tape(1)
    assert m.homed and not rig.board.on["D"] and rig.world.pulled[1] == 4 and not rig.world.crashes
    rig.board.sticky = 99
    with pytest.raises(MachineError, match="by hand"):
        m.try_tape(1)
    assert not m.homed and rig.board.on["D"]
    with pytest.raises(MachineError):                                       # it must not drag the tape along
        m.jog("x", 1)


def test_the_tape_test_needs_setup_arming_and_a_tape(make_rig):
    rig = make_rig()
    with pytest.raises(MachineError):
        rig.machine.try_tape(1)
    rig.ready()
    with pytest.raises(MachineError, match="tray"):
        rig.machine.try_tape(53, back=True)
    from yy1.machine import BEFORE_SETUP
    assert "try_tape" not in BEFORE_SETUP


def test_a_wrong_start_shows_and_can_be_set_right(make_rig):
    rig = make_rig()
    rig.ready()
    loading = Loading(rig.cfg)
    loading.attach(rig.machine)
    rig.world.pitch[1], rig.world.pulled[1] = 2, 2.0                         # put in with a hole 2 mm on
    loading.set(1, "10k", "0402")
    rig.machine.feed(1)
    assert rig.world.crashes and not rig.world.tape_ready[1]
    rig.world.crashes.clear()
    loading.set_needle(1, True)
    rig.machine.feed(1)
    assert rig.world.tape_ready[1] and not rig.world.crashes
    loading.set(2, "odd", "0402", tape={"pitch": 3})
    with pytest.raises(MachineError, match="can't feed"):
        rig.machine.feed(2)
    with pytest.raises(MachineError, match="2 mm apart"):
        loading.set_needle(2, True)


def test_every_owned_part_can_be_drawn(tmp_path):
    """Only known outlines may claim to be exact, and a drawing never decides anything."""
    from yy1.shapes import look_of
    parts = {("KT-0603R", "LED 0603 red, 615 nm", "0603"): "1.6 × 0.8 mm", ("XL-1005UGC", "LED 0402 emerald green, 516 nm", "0402"): "1 × 0.5 mm",
             ("0402WGF1002TCE", "10 kΩ thick film resistor, 0402", "0402"): "1 × 0.5 mm", ("CL05A105KA5NQNC", "1 µF 0402 ceramic capacitor", "0402"): "1 × 0.5 mm",
             ("STM8L151G4U6", "MCU", "UFQFPN-28"): "4 × 4 mm", ("STM8S003F3P6TR", "MCU", "TSSOP-20"): "6.5 × 4.4 mm",
             ("LSM6DS3TR-C", "IMU", "LGA-14"): "3 × 2.5 mm", ("TM1640", "display driver", "SOP-28"): "17.9 × 7.5 mm"}
    rough = [("LMA2718B381-OAT03", "Microphone, SMD-4P, 2.8×1.7 mm", "SMD-4P"), ("KXT331LHS", "Tactile switch SPST, SMD 3×2 mm", ""),
             ("MY-2032-08", "CR2032 SMD battery clip", ""), ("472861001", "SMD P=2 mm blade power connector", ""),
             ("A", "2.54 mm 2×6P IDC connector, 3-piece", ""), ("B", "2.54 mm 2×6P IDC header, right angle, THT", ""),
             ("C", "2.54 mm 2×6P IDC header, straight, THT", ""), ("D", "Magnetic spring pogo pin receptacle, 4P", ""), ("E", "Magnetic pogo pin male connector, 4P", "")]
    look = lambda m, d, f: look_of({"mpn": m, "description": d, "footprint": f})
    drawn = [look(*p) for p in [*parts, *rough]]
    assert [d["size"] for d in drawn[:len(parts)]] == list(parts.values()) and [d["exact"] for d in drawn] == [True] * len(parts) + [False] * len(rough)
    for d in drawn:
        for kind, *v in d["solids"]:
            assert len(v) == {"box": 7, "oval": 5, "rod": 6}[kind] and (v[-1] == "glass" or len(v[-1]) == 7)
            assert kind != "box" or v[0] < v[1] and v[2] <= v[3] and v[4] <= v[5]
    assert any("#4fe07f" in s for s in drawn[1]["solids"]) and any("#ff5a4d" in s for s in drawn[0]["solids"])
    assert look("X1", "something else", "") is None


def test_counting_a_slot_counts_the_library_too(make_rig, tmp_path):
    rig = make_rig()
    loading = Loading(rig.cfg, tmp_path / "loaded.json")
    loading.stock.put([{"id": "C2286", "mpn": "KT-0603R", "description": "LED 0603 red", "footprint": "0603", "qty": 5000}])
    have = lambda: loading.stock.items["C2286"]["qty"]
    loading.set(13, "KT-0603R", "0603", stock="C2286")
    loading.count(13, 4990)                                  # never counted before, so this is the only reel
    assert (loading.left(13), have()) == (4990, 4990)
    loading.count(13, 4980)
    assert (loading.left(13), have()) == (4980, 4980)
    loading.stock.put([{"id": "C2286", "mpn": "KT-0603R", "description": "LED 0603 red", "footprint": "0603", "qty": 1000}], add=True)
    loading.count(13, 4000)                                  # the second reel stays on the shelf
    assert have() == 5000
    loading.count(13, None)
    assert loading.left(13) is None and have() == 5000
    with pytest.raises(MachineError, match="no tape to count"):
        loading.count(12, 5)


def test_needle_and_count_over_the_web(make_rig):
    """The needle button once answered with an error after saving."""
    from fastapi.testclient import TestClient
    from yy1.api import create_app
    rig = make_rig()
    http = TestClient(create_app(rig.machine, "test-token-0123456789"), headers={"Authorization": "Bearer test-token-0123456789"}, base_url="http://127.0.0.1")
    assert http.post("/api/loading/1", json={"part": "10k", "footprint": "0402"}).status_code == 200
    assert http.post("/api/loading/1/needle", json={"shifted": True}).json()["shifted"] == [1]
    assert http.post("/api/loading/1/count", json={"left": 900}).json()["loaded"]["1"]["left"] == 900
    assert http.post("/api/loading/1/count", json={"left": -1}).status_code == 422
