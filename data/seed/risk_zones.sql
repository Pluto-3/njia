-- Known seasonal risk zones on East African freight corridors
-- active_months: PostgreSQL int array — months when zone is active
-- Flood zones active during long rains (3,4,5) and short rains (10,11,12)

BEGIN;

ALTER TABLE risk_zones ADD COLUMN IF NOT EXISTS name_sw TEXT;

TRUNCATE risk_zones;

INSERT INTO risk_zones (name, name_sw, risk_type, severity, active_months, geom)
VALUES

-- Kilosa–Mikumi section (TANZAM Highway, floods Mar-May)
('Kilosa Flood Zone', 'Eneo la mafuriko Kilosa', 'flood_zone', 'high', ARRAY[3,4,5],
 ST_Buffer(ST_SetSRID(ST_MakePoint(36.9993, -6.8306), 4326)::geography, 25000)::geometry),

-- Mikumi National Park section (road degradation, year-round)
('Mikumi Corridor', 'Ukanda wa Mikumi', 'poor_road', 'moderate', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(36.8997, -7.3917), 4326)::geography, 30000)::geometry),

-- Dodoma–Singida murram section (wet season impassable stretches)
('Dodoma–Singida Seasonal', 'Dodoma–Singida (msimu wa mvua)', 'flood_zone', 'moderate', ARRAY[3,4,5,10,11],
 ST_Buffer(ST_SetSRID(ST_MakePoint(35.3870, -5.3200), 4326)::geography, 40000)::geometry),

-- Rusumo approach road (floods, long rains)
('Ngara Flood Approach', 'Njia ya Ngara yenye mafuriko', 'flood_zone', 'critical', ARRAY[3,4,5],
 ST_Buffer(ST_SetSRID(ST_MakePoint(30.7200, -2.5000), 4326)::geography, 20000)::geometry),

-- Mwanza–Musoma (Lake Victoria corridor, murram patches)
('Mwanza–Musoma Murram', 'Mwanza–Musoma (barabara ya changarawe)', 'poor_road', 'moderate', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(33.9200, -1.7500), 4326)::geography, 50000)::geometry),

-- Nairobi weighbridge (Mariakani — A109)
('Mariakani Weighbridge', 'Mizani ya Mariakani', 'weighbridge', 'low', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(39.4655, -3.8697), 4326)::geography, 500)::geometry),

-- Mlolongo weighbridge (Nairobi south, A109)
('Mlolongo Weighbridge', 'Mizani ya Mlolongo', 'weighbridge', 'low', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(36.9322, -1.3772), 4326)::geography, 500)::geometry),

-- Chalinze junction flooding (TZ, A7 + A14 fork)
('Chalinze Junction Flood', 'Mafuriko kwenye makutano ya Chalinze', 'flood_zone', 'moderate', ARRAY[3,4,5],
 ST_Buffer(ST_SetSRID(ST_MakePoint(38.3325, -6.5633), 4326)::geography, 15000)::geometry),

-- Tanzania weighbridges (TANZAM Highway, Dar-Lusaka corridor)
-- APPROX coordinates (town-level) — verify against TANROADS before production use
('Vigwaza Weighbridge', 'Mizani ya Vigwaza', 'weighbridge', 'low', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(38.4931, -6.5978), 4326)::geography, 500)::geometry),

('Mikese Weighbridge', 'Mizani ya Mikese', 'weighbridge', 'low', ARRAY[1,2,3,4,5,6,7,8,9,10,11,12],
 ST_Buffer(ST_SetSRID(ST_MakePoint(37.7594, -6.8235), 4326)::geography, 500)::geometry);

COMMIT;
