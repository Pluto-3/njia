DB_URL ?= postgresql://njia:njia@localhost:5433/njia
PBF_DIR := data/raw
PIPELINE := data/pipeline

.PHONY: help setup db-up db-down pipeline download merge filter load classify topology tarmac-vertices seed places-borders verify osrm-build osrm-up

help:
	@echo "Njia pipeline commands:"
	@echo "  make setup      Install system dependencies (osm2pgrouting, osmium-tool)"
	@echo "  make db-up      Start PostGIS+pgRouting container"
	@echo "  make db-down    Stop container"
	@echo "  make pipeline   Run full pipeline (download → merge → filter → load → classify → topology → seed)"
	@echo "  make download   Download TZ/KE/UG PBF extracts from Geofabrik"
	@echo "  make merge      Merge country PBFs into east-africa.osm.pbf"
	@echo "  make filter     Extract highways only, convert to OSM XML for osm2pgrouting"
	@echo "  make load       Load highway XML into PostGIS via osm2pgrouting"
	@echo "  make classify   Apply quality scores from OSM class_id"
	@echo "  make topology   Add indexes, verify connectivity"
	@echo "  make tarmac-vertices  Precompute tarmac-only vertex set for fast routing"
	@echo "  make osrm-build Build the fast routing network (needs about 6 GB of free memory)"
	@echo "  make osrm-up    Start the fast routing engine"
	@echo "  make seed       Insert known checkpoints and risk zones"
	@echo "  make places-borders  Rebuild the town list and country outlines from the OSM extracts"
	@echo "  make verify     Run test route query (Dar → Dodoma)"

setup:
	sudo apt-get install -y osm2pgrouting osmium-tool

db-up:
	docker compose up -d db
	@echo "Waiting for PostGIS to be ready..."
	@until docker compose exec db pg_isready -U njia -d njia -q; do sleep 1; done
	@echo "PostGIS ready."

db-down:
	docker compose down

pipeline: download merge filter load classify topology tarmac-vertices seed osrm-build
	@echo "Pipeline complete. Road network is queryable."

download:
	@mkdir -p $(PBF_DIR)
	bash $(PIPELINE)/01_download.sh $(PBF_DIR)

merge:
	bash $(PIPELINE)/02_merge.sh $(PBF_DIR)

filter:
	bash $(PIPELINE)/02b_filter.sh $(PBF_DIR)

load:
	bash $(PIPELINE)/03_load.sh $(PBF_DIR)/east-africa.osm.pbf "$(DB_URL)"

classify:
	psql "$(DB_URL)" -f $(PIPELINE)/04_classify.sql

topology:
	psql "$(DB_URL)" -f $(PIPELINE)/05_topology.sql

tarmac-vertices:
	psql "$(DB_URL)" -f $(PIPELINE)/06_tarmac_vertices.sql

seed:
	psql "$(DB_URL)" -v ON_ERROR_STOP=1 -q -f data/seed/countries.sql
	psql "$(DB_URL)" -v ON_ERROR_STOP=1 -q -f data/seed/checkpoints.sql
	psql "$(DB_URL)" -v ON_ERROR_STOP=1 -q -f data/seed/risk_zones.sql

verify:
	psql "$(DB_URL)" -f $(PIPELINE)/verify.sql

places-borders:
	python3 $(PIPELINE)/08_places_borders.py $(PBF_DIR) "$(DB_URL)"

osrm-build:
	bash $(PIPELINE)/07_osrm_build.sh $(PBF_DIR)

osrm-up:
	docker compose up -d osrm
