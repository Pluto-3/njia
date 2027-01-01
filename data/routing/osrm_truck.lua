package.path = '/opt/?.lua;/opt/lib/?.lua;' .. package.path
local car = dofile('/opt/car.lua')

local BASE = {
  motorway = 1.00, motorway_link = 1.00, trunk = 0.95, trunk_link = 0.95, primary = 0.85, primary_link = 0.85,
  secondary = 0.75, secondary_link = 0.75, tertiary = 0.60, tertiary_link = 0.60, unclassified = 0.45
}
local SURFACE = {
  asphalt = 0.10, paved = 0.10, concrete = 0.08, gravel = 0.00, compacted = -0.05,
  dirt = -0.15, earth = -0.15, mud = -0.30, sand = -0.20
}
local SMOOTHNESS = {
  excellent = 0.05, good = 0.02, intermediate = 0.00, bad = -0.10, very_bad = -0.20,
  horrible = -0.30, very_horrible = -0.40, impassable = -1.00
}

local RATE = 22

local function quality(way)
  local q = (BASE[way:get_value_by_key('highway')] or 0.35)
    + (SURFACE[way:get_value_by_key('surface')] or 0)
    + (SMOOTHNESS[way:get_value_by_key('smoothness')] or 0)
  return math.max(0, math.min(1, q))
end

local function setup()
  local p = car.setup()
  p.vehicle_height = 4.2
  p.vehicle_width = 2.5
  p.vehicle_length = 17
  p.vehicle_weight = 30000
  p.properties.weight_precision = 2
  return p
end

local function process_way(profile, way, result, relations)
  car.process_way(profile, way, result, relations)
  result.pronunciation = way:get_value_by_key('name:sw') or ''
  local q = quality(way)
  if q <= 0 then
    result.forward_mode = mode.inaccessible
    result.backward_mode = mode.inaccessible
    return
  end
  if way:get_value_by_key('route') == 'ferry' then return end
  local speed = 20 + 60 * q
  local rate = RATE * q
  if result.forward_speed > 0 then
    result.forward_speed = speed
    result.forward_rate = rate
  end
  if result.backward_speed > 0 then
    result.backward_speed = speed
    result.backward_rate = rate
  end
end

return { setup = setup, process_way = process_way, process_node = car.process_node, process_turn = car.process_turn }
