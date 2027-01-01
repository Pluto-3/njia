-- Known East African border crossings with freight wait time estimates
-- Source: corridor operator reports, manual field data — update monthly

BEGIN;

ALTER TABLE checkpoints ADD COLUMN IF NOT EXISTS notes_sw TEXT;

TRUNCATE checkpoints;

INSERT INTO checkpoints (name, name_sw, country_from, country_to, location, avg_wait_hours, notes, notes_sw)
VALUES
-- Tanzania → Kenya
('Namanga Border', 'Mpaka wa Namanga',     'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(36.7923, -2.5462), 4326), 8.0,
 'Main TZ-KE crossing on A104. Heavy truck queues Mon-Fri. TRA/KRA dual processing.',
 'Mpaka mkuu wa Tanzania na Kenya kwenye A104. Foleni kubwa za malori Jumatatu hadi Ijumaa. TRA na KRA hutoa huduma kwa pamoja.'),

('Holili / Taveta', 'Mpaka wa Holili',     'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(37.6422, -3.3812), 4326), 6.0,
 'Alternative TZ-KE crossing near Kilimanjaro. Less congested than Namanga.',
 'Mpaka mbadala wa Tanzania na Kenya karibu na Kilimanjaro. Una msongamano mdogo kuliko Namanga.'),

('Sirari / Isebania', 'Mpaka wa Sirari',   'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(34.4753, -1.2447), 4326), 5.0,
 'Western TZ-KE crossing on Lake Victoria corridor.',
 'Mpaka wa magharibi wa Tanzania na Kenya, ukanda wa Ziwa Victoria.'),

('Tarakea / Loitokitok', 'Mpaka wa Tarakea', 'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(37.5682, -2.9909), 4326), NULL,
 'TZ-KE crossing north of Himo. No wait data yet.',
 'Mpaka wa Tanzania na Kenya kaskazini mwa Himo. Bado hatuna takwimu za muda wa kusubiri.'),

('Horohoro / Lunga Lunga', 'Mpaka wa Horohoro', 'TZ', 'KE',
 ST_SetSRID(ST_MakePoint(39.1055, -4.6012), 4326), NULL,
 'Coastal TZ-KE crossing between Tanga and Mombasa. No wait data yet.',
 'Mpaka wa pwani wa Tanzania na Kenya kati ya Tanga na Mombasa. Bado hatuna takwimu za muda wa kusubiri.'),

-- Tanzania → Uganda
('Mutukula', 'Mpaka wa Mutukula',          'TZ', 'UG',
 ST_SetSRID(ST_MakePoint(31.4197, -0.9831), 4326), 10.0,
 'Main TZ-UG crossing. Known for long delays; customs scanning equipment slow.',
 'Mpaka mkuu wa Tanzania na Uganda. Unajulikana kwa ucheleweshaji; mashine za ukaguzi wa forodha hufanya kazi taratibu.'),

-- Tanzania → Rwanda (via Rusumo)
('Rusumo Falls', 'Maporomoko ya Rusumo',   'TZ', 'RW',
 ST_SetSRID(ST_MakePoint(30.7833, -2.3667), 4326), 12.0,
 'Single-lane bridge; major bottleneck on Dar-Kigali corridor. Up to 48hr in peak.',
 'Daraja la njia moja; msongamano mkubwa kwenye njia ya Dar hadi Kigali. Hadi saa 48 wakati wa shughuli nyingi.'),

-- Tanzania → Malawi (Kasumulu)
('Kasumulu / Songwe', 'Mpaka wa Kasumulu', 'TZ', 'MW',
 ST_SetSRID(ST_MakePoint(33.7741, -9.5823), 4326), 14.0,
 'TZ-Malawi crossing near Mbeya. COMESA paperwork intensive.',
 'Mpaka wa Tanzania na Malawi karibu na Mbeya. Nyaraka nyingi za COMESA.'),

-- Tanzania → Zambia (Tunduma / Nakonde)
('Tunduma / Nakonde', 'Mpaka wa Tunduma',     'TZ', 'ZM',
 ST_SetSRID(ST_MakePoint(32.7658, -9.2975), 4326), 14.0,
 'Main TZ-Zambia crossing on TANZAM Highway. Serves Dar-Lusaka corridor. SADC/COMESA paperwork, heavy freight truck queues.',
 'Mpaka mkuu wa Tanzania na Zambia kwenye barabara ya TANZAM, njia ya Dar hadi Lusaka. Nyaraka za SADC na COMESA, foleni kubwa za malori.'),

-- Kenya → Uganda
('Malaba', 'Mpaka wa Malaba',              'KE', 'UG',
 ST_SetSRID(ST_MakePoint(34.2667, 0.6333), 4326), 7.0,
 'Busiest KE-UG crossing. Northern Corridor gateway. OSBP operational.',
 'Mpaka wenye shughuli nyingi zaidi kati ya Kenya na Uganda. Lango la Ukanda wa Kaskazini. Kituo cha pamoja cha mpakani kinafanya kazi.'),

('Busia', 'Mpaka wa Busia',                'KE', 'UG',
 ST_SetSRID(ST_MakePoint(34.0906, 0.4639), 4326), 4.0,
 'Alternative KE-UG crossing. Lighter truck traffic than Malaba.',
 'Mpaka mbadala wa Kenya na Uganda. Malori machache kuliko Malaba.'),

-- Uganda → Rwanda
('Gatuna / Katuna', 'Mpaka wa Gatuna',     'UG', 'RW',
 ST_SetSRID(ST_MakePoint(30.0125, -1.4275), 4326), 5.0,
 'UG-RW crossing. EAC integration improving clearance times.',
 'Mpaka wa Uganda na Rwanda. Ushirikiano wa EAC unapunguza muda wa ukaguzi.');

COMMIT;
