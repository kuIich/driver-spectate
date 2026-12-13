"""Local CSP shared memory to Assetto Corsa's spectator game protocol."""
import asyncio
import hmac
import math
import mmap
import os
import struct
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'vendor'))
import mirror
from journal import STATUS_BRAKE_LIGHTS

MAPPING = 'RAC.DriverSpectator.v1'
HEADER = struct.Struct('<Iiii')
CAR = struct.Struct('<18f')
STATE_OFFSET = HEADER.size + 128 * (2 + 64 * 3)
SIZE = STATE_OFFSET + 64 * CAR.size


def text(frame, index):
    start = HEADER.size + 128 * index
    return frame[start:start+128].split(b'\0', 1)[0].decode('utf8', 'replace')


def byte(value):
    return min(255, max(0, round(value)))


class DriverMirror(mirror.Mirror):
    def __init__(self, folder, name, password, game_port, http_port, bind='0.0.0.0'):
        super().__init__(SimpleNamespace(live=folder, direct=True, journal=None, delay=0,
            label=name, port=game_port, http_port=http_port, bind=bind, max_viewers=8,
            info_url=None, session_as=None))
        self.password = password.encode('utf8')
        self.session_key = None
        self.completed = {}
        self.sequence = 0
        self.last_frame = 0

    def scan(self):
        # Live state comes from shared memory only.
        pass

    def name(self):
        return self.args.label

    def http_info(self):
        info = super().http_info()
        info['pass'] = bool(self.password)
        return info

    def on_tcp_packet(self, viewer, body):
        if viewer.car is None and self.password and body[0] == mirror.P_HANDSHAKE:
            # GUID, UTF-32 name, team, nation, requested car, UTF-8 password.
            try:
                _, pos = mirror.read_s8(body, 3)
                _, pos = mirror.read_s32(body, pos)
                for _ in range(3):
                    _, pos = mirror.read_s8(body, pos)
                length = body[pos]
                supplied = body[pos+1:pos+1+length]
                valid = len(supplied) == length and hmac.compare_digest(supplied, self.password)
            except IndexError:
                valid = False
            if not valid:
                viewer.send(b'\x3c')
                return False
        return super().on_tcp_packet(viewer, body)

    def reset(self):
        if self.journal is not None:
            self.close_journal('Driver feed ended')
        self.session_key = None
        self.completed.clear()

    def read(self, mapping):
        sequence, = struct.unpack_from('<I', mapping)
        if sequence != self.sequence and not sequence % 2:
            frame = mapping[:SIZE]
            if sequence == struct.unpack_from('<I', mapping)[0]:
                self.sequence = sequence
                self.last_frame = time.monotonic()
                self.update(frame)
        if time.monotonic() - self.last_frame > 4:
            self.reset()

    def update(self, frame):
        _, count, kind, session_index = HEADER.unpack_from(frame)
        if count < 0:
            # The driver is watching a replay: keep the session and its watchers, send nothing until live
            # data comes back. read() has already counted this heartbeat against the four-second timeout.
            return
        track, layout = text(frame, 0), text(frame, 1)
        if not 1 <= count <= 64 or not track:
            self.reset()
            return
        models = tuple((text(frame, 2+3*i), text(frame, 3+3*i)) for i in range(count))
        if not models[0][0]:
            self.reset()
            return
        now = time.time()
        key = track, layout, kind, session_index, models
        if key != self.session_key:
            self.reset()
            cars = [dict(id=i, model=model or models[0][0], skin=skin)
                    for i, (model, skin) in enumerate(models)]
            session = {2: 'QUALIFY', 3: 'RACE'}.get(kind, 'PRACTICE')
            self.open_journal(self.args.live, dict(track=track, layout=layout, cars=cars,
                session=session, start_unix=now-10, server=self.args.label))
            self.session_key = key
        for i in range(count):
            state = CAR.unpack_from(frame, STATE_OFFSET + i * CAR.size)
            if not state[0]:
                if i in self.drivers:
                    self.apply_event(dict(type='disconnect', car=i))
                    self.completed.pop(i, None)
                continue
            if not all(math.isfinite(v) for v in state):
                continue
            name = text(frame, 4+3*i) or 'Driver %d' % (i+1)
            if self.drivers.get(i) != (name, ''):
                self.journal.had_driver.add(i)
                self.apply_event(dict(type='connect', car=i, driver=name))
                self.completed.pop(i, None)
            rpm, gear, steer, gas, brake, laps, lap_ms, wheel = state[10:]
            if laps > self.completed.get(i, laps) and lap_ms > 0:
                self.apply_event(dict(type='lap', car=i, lap_ms=int(lap_ms)))
            self.completed[i] = laps
            status = STATUS_BRAKE_LIGHTS if brake > 0.02 else 0
            record = (now, 0, i, byte(gear), byte(127+steer), byte(255*gas), min(65535, max(0, int(rpm))),
                      byte(127+2*wheel), 0, status) + state[1:10] + (steer,)
            self.journal.add_sample(record)


async def host(name, password, port, http_port, stop, notify, bind='0.0.0.0'):
    with tempfile.TemporaryDirectory() as folder, mmap.mmap(-1, SIZE, tagname=MAPPING) as mapping:
        server = DriverMirror(folder, name, password, port, http_port, bind)
        server.sequence = struct.unpack_from('<I', mapping)[0]
        listeners = []
        last_notice = None
        try:
            loop = asyncio.get_running_loop()
            listeners.append(await asyncio.start_server(server.on_tcp, bind, port))
            listeners.append(await asyncio.start_server(server.on_http, bind, http_port))
            await loop.create_datagram_endpoint(lambda: mirror.UdpSide(server), local_addr=(bind, port))
            while not stop.is_set():
                server.read(mapping)
                server.tick()
                if server.journal:
                    notice = '%s  •  %d drivers  •  %d/8 watching' % (
                        server.journal.meta['track'], len(server.drivers), len(server.viewers))
                else:
                    notice = 'Waiting for the Driver Spectator CSP app and a live session…'
                if notice != last_notice:
                    notify(notice)
                    last_notice = notice
                await asyncio.sleep(0.005 if server.viewers else 0.03)
        finally:
            for listener in listeners:
                listener.close()
            for viewer in list(server.viewers):
                viewer.close('Driver stopped hosting')
            if server.udp:
                server.udp.close()
            if server.journal:
                server.journal.close()
