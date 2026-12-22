#!/bin/sh
# OSM verisinden SUMO ağını üretir. Repo kökünden çalıştırın:
#   docker build -t yazlab-sumo-base docker/sumo
#   docker run --rm -v "$PWD:/work" -w /work yazlab-sumo-base sh sumo/network/build_network.sh
#
# Farklı bir bölge için OSM_FILE, BOUNDARY ve OUT değişkenlerini verin.
set -e
DIR=sumo/network
OSM_FILE=${OSM_FILE:-$DIR/izmit.osm.gz}
BOUNDARY=${BOUNDARY:-29.9195,40.7612,29.9378,40.7645}   # batı,güney,doğu,kuzey
OUT=${OUT:-$DIR/izmit.net.xml}

netconvert \
  --osm-files "$OSM_FILE" \
  --keep-edges.in-geo-boundary "$BOUNDARY" \
  --keep-edges.by-vclass passenger \
  --remove-edges.by-type highway.service,highway.track,highway.pedestrian \
  --keep-edges.components 1 \
  --geometry.remove \
  --junctions.join --junctions.join-dist 25 \
  --tls.guess-signals --tls.guess-signals.dist 40 \
  --tls.join --tls.discard-simple \
  --output.street-names \
  -o "$OUT"
