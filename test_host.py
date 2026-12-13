"""Exercise the Lua layout, Windows shared memory, HTTP, password and game sockets together."""
import asyncio
import json
import mmap
import os
from pathlib import Path
import socket
import struct
import threading

from lupa.luajit21 import LuaRuntime

import host
from host import mirror


def unused_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def bridge():
    lua = LuaRuntime(encoding=None)
    lua.execute(b"""
        local ffi = require('ffi')
        script = {}
        sim_state = {carsCount=2, raceSessionType=3, currentSessionIndex=1}
        function setReplay(on) sim_state.isReplayActive = on end
        ac = {
            writeMemoryMappedFile = function(name, layout)
                buffer = ffi.new('struct { ' .. layout .. ' }')
                return buffer
            end,
            getSim = function() return sim_state end,
            getTrackID = function() return 'monza' end,
            getTrackLayout = function() return '' end,
            getDriverName = function(i) return 'Driver '..i end,
            getCarID = function() return 'lotus' end,
            getCarSkinID = function() return 'red' end,
            getCar = function(i)
                local v = {x=0,y=0,z=1}
                v.dot = function() return 0 end
                return {isConnected=true, transform={position={x=10+i,y=2,z=3}, side={y=0}, up={y=1}, look=v},
                    velocity=v, brake=0.2, gas=0, gear=3, rpm=6100, steer=0, lapCount=0,
                    previousLapTimeMs=0, wheels={[0]={look=v}}}
            end
        }
        function sample()
            script.update(0.034)
            return ffi.string(ffi.cast('char*', buffer), ffi.sizeof(buffer))
        end
    """)
    lua.execute((Path(__file__).parent / 'apps/lua/DriverSpectator/DriverSpectator.lua').read_bytes())
    return lua.globals().sample, lua.globals().setReplay


async def join(port, password):
    reader, writer = await asyncio.open_connection('127.0.0.1', port)
    hello = (struct.pack('<BH', 0x3D, 202) + mirror.s8('7656') + mirror.s32('Viewer')
             + mirror.s8('team') + mirror.s8('GB') + mirror.s8('lotus') + mirror.s8(password))
    writer.write(struct.pack('<H', len(hello)) + hello)
    size, = struct.unpack('<H', await reader.readexactly(2))
    return writer, (await reader.readexactly(size))[0]


async def http_info(port):
    reader, writer = await asyncio.open_connection('127.0.0.1', port)
    writer.write(b'GET /INFO HTTP/1.0\r\n\r\n')
    info = json.loads((await reader.read()).split(b'\r\n\r\n')[1])
    writer.close()
    return info


async def main():
    sample, set_replay = bridge()
    host.MAPPING += '.test.' + str(os.getpid())
    port, http = unused_port(), unused_port()
    stop = threading.Event()
    ready = asyncio.Event()
    with mmap.mmap(-1, host.SIZE, tagname=host.MAPPING) as mapping:
        task = asyncio.create_task(host.host('Team', 'abc123', port, http, stop, lambda _: ready.set(), '127.0.0.1'))
        try:
            await asyncio.wait_for(ready.wait(), 3)
            mapping[:] = sample()
            await asyncio.sleep(0.1)
            info = await http_info(http)
            assert info['pass'] and info['clients'] == 2 and info['track'].endswith('monza')
            for password in ('', 'abc123x', 'no'):
                writer, result = await join(port, password)
                assert result == 0x3c
                writer.close()
            writer, result = await join(port, 'abc123')
            assert result == 0x3e
            loop = asyncio.get_running_loop()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setblocking(False)
                sock.connect(('127.0.0.1', port))
                sock.send(b'\x4e\x01')
                assert await loop.sock_recv(sock, 500) == b'\x4e'
                sock.send(b'\x46' + bytes(61))
                ping = await loop.sock_recv(sock, 500)
                assert ping[0] == 0xf9
                sock.send(b'\xf8' + ping[1:5] + struct.pack('<I', 5000))
                await asyncio.sleep(0.05)
                mapping[:] = sample()
                seen = {}
                while len(seen) < 2:
                    packet = await loop.sock_recv(sock, 500)
                    if packet[0] == 0x46:
                        seen[packet[1]] = mirror.POSITION_OUT.unpack(packet)[5]
                assert seen == {0: 10.0, 2: 11.0}, seen
                # The driver opens a replay: the session and the watcher stay, and no positions go out.
                set_replay(True)
                for _ in range(5):
                    mapping[:] = sample()
                    await asyncio.sleep(0.04)
                info = await http_info(http)
                assert info['clients'] == 2 and info['track'].endswith('monza'), info
                while True:
                    try:
                        packet = await asyncio.wait_for(loop.sock_recv(sock, 500), 0.2)
                    except asyncio.TimeoutError:
                        break
                    assert packet[0] != 0x46, 'a position was sent during a replay'
                    if packet[0] == 0xf9:
                        sock.send(b'\xf8' + packet[1:5] + struct.pack('<I', 5000))
                set_replay(False)
                mapping[:] = sample()
                while (await loop.sock_recv(sock, 500))[0] != 0x46:
                    pass
            writer.close()
        finally:
            stop.set()
            await task
        ready.clear()
        stop.clear()
        task = asyncio.create_task(host.host('Team', '', port, http, stop, lambda _: ready.set(), '127.0.0.1'))
        try:
            await asyncio.wait_for(ready.wait(), 3)
            mapping[:] = sample()
            await asyncio.sleep(0.1)
            writer, result = await join(port, '')
            assert result == 0x3e
            writer.close()
        finally:
            stop.set()
            await task
    print('Lua bridge, Windows mapping, HTTP, private/public join, position stream, replay pause and restart passed')


if __name__ == '__main__':
    asyncio.run(asyncio.wait_for(main(), 12))
