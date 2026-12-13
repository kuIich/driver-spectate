-- Only the companion program opens network sockets. This mapping stays on this PC.
local sim = ac.getSim()
local shared = ac.writeMemoryMappedFile('RAC.DriverSpectator.v1', [[
  unsigned int sequence;
  int count;
  int session;
  int sessionIndex;
  unsigned char names[24832];
  float states[1152];
]])
local elapsed, refresh = 0, 0
local cached = {}
local previous = {}

local function put(index, text)
  text = text or ''
  if cached[index] == text then return end
  cached[index] = text
  local offset = index * 128
  local n = math.min(#text, 127)
  for i = 1, n do shared.names[offset + i - 1] = text:byte(i) end
  shared.names[offset + n] = 0
end

local function updateCar(i, car, metadata)
  local j = i * 18
  local v = shared.states
  local connected = car and car.isConnected
  if metadata or previous[i] ~= connected then
    put(2 + i*3, ac.getCarID(i))
    put(3 + i*3, ac.getCarSkinID(i))
    put(4 + i*3, connected and ac.getDriverName(i) or '')
    previous[i] = connected
  end
  v[j] = connected and 1 or 0
  if not connected then return end
  local tr = car.transform
  local pos, look, vel = tr.position, tr.look, car.velocity
  v[j+1], v[j+2], v[j+3] = pos.x, pos.y, pos.z
  v[j+4] = math.atan2(-look.x, look.z)
  v[j+5] = math.asin(math.max(-1, math.min(1, look.y)))
  v[j+6] = math.atan2(-tr.side.y, tr.up.y)
  v[j+7], v[j+8], v[j+9] = vel.x, vel.y, vel.z
  v[j+10], v[j+11], v[j+12] = car.rpm, car.gear + 1, car.steer
  v[j+13], v[j+14] = car.gas, car.brake
  v[j+15], v[j+16] = car.lapCount, car.previousLapTimeMs
  local wheel = car.wheels[0].look
  v[j+17] = math.deg(math.asin(math.max(-1, math.min(1, wheel:dot(tr.side)))))
end

function script.update(dt)
  elapsed, refresh = elapsed + dt, refresh - dt
  if elapsed < 1/30 then return end
  elapsed = elapsed % (1/30)
  -- Odd while writing. A host joining midway discards the incomplete frame.
  local nextFrame = shared.sequence - shared.sequence % 2 + 2
  shared.sequence = nextFrame - 1
  local count = math.min(64, sim.carsCount)
  -- The pause menu changes nothing online: the cars keep racing and their states stay live.
  -- A replay shows recorded positions, so only a heartbeat goes out: a negative count tells the host
  -- to keep the session and its watchers and wait for live data.
  if sim.isReplayActive then
    shared.count = -count
    shared.sequence = nextFrame
    return
  end
  local metadata = refresh <= 0 or count ~= shared.count or sim.currentSessionIndex ~= shared.sessionIndex
  if metadata then
    put(0, ac.getTrackID())
    put(1, ac.getTrackLayout())
    refresh = 1
  end
  shared.count, shared.session, shared.sessionIndex = count, sim.raceSessionType, sim.currentSessionIndex
  for i = 0, count - 1 do updateCar(i, ac.getCar(i), metadata) end
  shared.sequence = nextFrame
end

function script.windowMain()
  if shared.count < 0 then
    ui.text('Replay: live feed paused, watchers stay connected')
  else
    ui.text('Live feed on this PC: ' .. shared.count .. ' cars')
  end
  ui.textWrapped('Start or stop sharing in the Driver Spectator desktop app.')
end
