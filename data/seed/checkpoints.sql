-- Known East African border crossings with freight wait time estimates
-- Source: corridor operator reports, manual field data — update monthly

TRUNCATE checkpoints;

INSERT INTO checkpoints (name, name_sw, country_from, country_to, location, avg_wait_hours, notes)
VALUES
-- Tanzania → Kenya
('Namanga Border', 'Mpaka wa Namanga',     'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(36.7923, -2.5462), 4326), 8.0,
 'Main TZ-KE crossing on A104. Heavy truck queues Mon-Fri. TRA/KRA dual processing.'),

('Holili / Taveta', 'Mpaka wa Holili',     'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(37.6755, -3.3942), 4326), 6.0,
 'Alternative TZ-KE crossing near Kilimanjaro. Less congested than Namanga.'),

('Sirari / Isebania', 'Mpaka wa Sirari',   'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(34.0278, -1.1833), 4326), 5.0,
 'Western TZ-KE crossing on Lake Victoria corridor.'),

-- Tanzania → Uganda
('Mutukula', 'Mpaka wa Mutukula',          'TZ', 'UG',
 ST_SetSRID(ST_MakePoint(31.4197, -0.9831), 4326), 10.0,
 'Main TZ-UG crossing. Known for long delays; customs scanning equipment slow.'),

-- Tanzania → Rwanda (via Rusumo)
('Rusumo Falls', 'Maporomoko ya Rusumo',   'TZ', 'RW',
 ST_SetSRID(ST_MakePoint(30.7833, -2.3667), 4326), 12.0,
 'Single-lane bridge; major bottleneck on Dar-Kigali corridor. Up to 48hr in peak.'),

-- Tanzania → Malawi (Kasumulu)
('Kasumulu / Songwe', 'Mpaka wa Kasumulu', 'TZ', 'MW',
 ST_SetSRID(ST_MakePoint(33.9306, -9.5708), 4326), 14.0,
 'TZ-Malawi crossing near Mbeya. COMESA paperwork intensive.'),

-- Tanzania → Zambia (Tunduma / Nakonde)
('Tunduma / Nakonde', 'Mpaka wa Tunduma',     'TZ', 'ZM',
 ST_SetSRID(ST_MakePoint(32.7658, -9.2975), 4326), 14.0,
 'Main TZ-Zambia crossing on TANZAM Highway. Serves Dar-Lusaka corridor. SADC/COMESA paperwork, heavy freight truck queues.'),

-- Kenya → Uganda
('Malaba', 'Mpaka wa Malaba',              'KE', 'UG',
 ST_SetSRID(ST_MakePoint(34.2667, 0.6333), 4326), 7.0,
 'Busiest KE-UG crossing. Northern Corridor gateway. OSBP operational.'),

('Busia', 'Mpaka wa Busia',                'KE', 'UG',
 ST_SetSRID(ST_MakePoint(34.0906, 0.4639), 4326), 4.0,
 'Alternative KE-UG crossing. Lighter truck traffic than Malaba.'),

-- Uganda → Rwanda
('Gatuna / Katuna', 'Mpaka wa Gatuna',     'UG', 'RW',
 ST_SetSRID(ST_MakePoint(29.8500, -1.0667), 4326), 5.0,
 'UG-RW crossing. EAC integration improving clearance times.');
