DB_URL ?= postgresql://njia:njia@localhost:5433/njia
PBF_DIR := data/raw
PIPELINE := data/pipeline

.PHONY: help setup db-up db-down pipeline download merge load classify topology seed

help:
	@echo "Njia pipeline commands:"
	@echo "  make setup      Install system dependencies (osm2pgsql, osmium-tool)"
	@echo "  make db-up      Start PostGIS container"
	@echo "  make db-down    Stop PostGIS container"
	@echo "  make pipeline   Run full OSM pipeline (download → load → classify → topology → seed)"
	@echo "  make download   Download TZ/KE/UG PBF extracts from Geofabrik"
	@echo "  make merge      Merge country PBFs into single east-africa.osm.pbf"
	@echo "  make load       Load merged PBF into PostGIS via osm2pgsql"
	@echo "  make classify   Apply road quality scores from OSM tags"
	@echo "  make topology   Build pgRouting topology on road_edges"
	@echo "  make seed       Insert known checkpoints and risk zones"

setup:
	sudo apt-get install -y osm2pgsql osmium-tool

db-up:
	docker compose up -d db
	@echo "Waiting for PostGIS to be ready..."
	@until docker compose exec db pg_isready -U njia -d njia -q; do sleep 1; done
	@echo "PostGIS ready."

db-down:
	docker compose down

pipeline: download merge load classify topology seed
	@echo "Pipeline complete. Road network is queryable."

download:
	@mkdir -p $(PBF_DIR)
	bash $(PIPELINE)/01_download.sh $(PBF_DIR)

merge:
	bash $(PIPELINE)/02_merge.sh $(PBF_DIR)

load:
	bash $(PIPELINE)/03_load.sh $(PBF_DIR)/east-africa.osm.pbf "$(DB_URL)"

classify:
	psql "$(DB_URL)" -f $(PIPELINE)/04_classify.sql

topology:
	psql "$(DB_URL)" -f $(PIPELINE)/05_topology.sql

seed:
	psql "$(DB_URL)" -f data/seed/checkpoints.sql
	psql "$(DB_URL)" -f data/seed/risk_zones.sql
