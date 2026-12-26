"""Loading our firmware through OpenOCD, against a stand-in that keeps the chip's memory and OpenOCD's side effects."""
import importlib.util
import re
import socketserver
import struct
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
STOCK = bytes.fromhex("80d8012079020008") + bytes(range(256)) * 2047 + bytes(248)


def tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools/pi" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Chip:
    def __init__(self):
        self.ram, self.flash, self.log, self.spoil = bytearray(0x20000), bytearray(STOCK), [], False
        self.ram[0x88:0x8A] = b"\xf0\xff"

    def do(self, line):
        self.log.append(line)
        if m := re.fullmatch(r"read_memory (\S+) (\d+) (\d+)", line):
            at, width, n = int(m[1], 0), int(m[2]) // 8, int(m[3])
            if at == 0xE0042000:
                return "0x101f6413"
            data = self.ram[at - 0x20000000:] if at >= 0x20000000 else self.flash[at - 0x08000000:]
            return " ".join(hex(int.from_bytes(data[i * width:(i + 1) * width], "little")) for i in range(n))
        if m := re.fullmatch(r"load_image (\S+) 0x20000000 bin", line):
            data = Path(m[1]).read_bytes()
            self.ram[:len(data)] = data
            self.ram[100] ^= self.spoil
        if "verify_image" in line:
            self.ram[:64] = bytes(64)              # its helper program runs there
            return "error"
        if m := re.fullmatch(r"flash write_image erase (\S+) 0x08000000 bin", line):
            data = Path(m[1]).read_bytes()
            assert len(data) == 0x8000
            self.flash[:0x8000] = data
            self.flash[100] ^= self.spoil
        return ""


@pytest.fixture
def chip(monkeypatch):
    chip = Chip()

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            got = b""
            while more := self.request.recv(4096):
                got += more
                while b"\x1a" in got:
                    line, got = got.split(b"\x1a", 1)
                    line = line.decode()
                    if m := re.fullmatch(r"list \[catch \{(.*)\} answer\] \$answer", line):
                        self.request.sendall(b"0 {" + chip.do(m[1]).encode() + b"}\x1a")
                    else:
                        self.request.sendall(chip.do(line).encode() + b"\x1a")

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    chip.port = server.server_address[1]
    yield chip
    server.shutdown()
    server.server_close()


def run_from_ram(chip, tmp_path, monkeypatch):
    image = tmp_path / "yy1ram.bin"
    image.write_bytes(struct.pack("<2I", 0x20020000, 0x20003D1D) + b"firmware" * 200)
    module, real = tool("run_from_ram"), __import__("socket").create_connection
    monkeypatch.setattr(module.socket, "create_connection", lambda at, timeout: real(("127.0.0.1", chip.port), timeout))
    monkeypatch.setattr("sys.argv", ["x", str(image)])
    monkeypatch.setattr("builtins.input", lambda *a: "yes")
    module.main()
    return image.read_bytes()


def test_the_check_leaves_the_copy_alone(chip, tmp_path, monkeypatch):
    image = run_from_ram(chip, tmp_path, monkeypatch)
    assert chip.ram[:len(image)] == image and chip.log[-1] == "resume" and "reg msp 537001984" in chip.log


def test_a_bad_copy_is_never_started(chip, tmp_path, monkeypatch):
    chip.spoil = True
    with pytest.raises(SystemExit, match="didn't match"):
        run_from_ram(chip, tmp_path, monkeypatch)
    assert "resume" not in chip.log and chip.log[-1] == "reset run"


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "stock.bin").write_bytes(STOCK)
    ours = struct.pack("<2I", 0x20020000, 0x08003D1D) + b"FIRMWARE:yy1fw-9 " * 99
    (tmp_path / "ours.bin").write_bytes(ours)
    return str(tmp_path / "stock.bin"), str(tmp_path / "ours.bin"), ours


def test_flash_and_the_way_back(chip, files):
    stock, path, ours = files
    flash = tool("flash_board").main
    flash([stock, path], chip.port)
    assert chip.flash == ours.ljust(0x8000, b"\xff") + STOCK[0x8000:] and chip.log[-1] == "reset run"
    flash([stock, "--restore"], chip.port)
    assert chip.flash == STOCK


def test_flash_refuses_what_it_does_not_know(chip, files, tmp_path):
    stock, path, ours = files
    flash = tool("flash_board").main
    ram = tmp_path / "ram.bin"
    ram.write_bytes(struct.pack("<2I", 0x20020000, 0x20003D1D) + ours[8:])
    with pytest.raises(SystemExit, match="not our firmware"):
        flash([stock, str(ram)], chip.port)
    chip.flash[0x9000] ^= 1
    with pytest.raises(SystemExit, match="Nothing was changed"):
        flash([stock, path], chip.port)
    assert not any("flash write" in line or "reset" in line for line in chip.log)


def test_a_bad_flash_stays_stopped(chip, files):
    chip.spoil = True
    with pytest.raises(SystemExit, match="DOESN'T MATCH"):
        tool("flash_board").main(list(files[:2]), chip.port)
    assert "reset run" not in chip.log
