#!/bin/bash
# Tüm deneyleri çalıştırır: senaryo x kontrol x tohum (ayarlar .env içindeki EXP_* değişkenleri).
# Koşular birbirinden bağımsızdır; EXP_PARALLEL tanesi aynı anda çalışır.
# Kullanım (repo kökünden): bash experiments/run_experiments.sh [aynı anda koşu sayısı]
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

EXP_PARALLEL=${1:-$EXP_PARALLEL}
EXP_ID=${EXP_ID:-exp$(date +%Y%m%d%H%M)}
# "ad:kontrol:sabit plan"; ana yol öncelikli sabit plan ek karşılaştırmadır
CONTROLS="fixed:fixed: adaptive:adaptive: fixedmain:fixed:main_priority"

runs=()
for scenario in $EXP_SCENARIOS; do
  for seed in $EXP_SEEDS; do
    for control in $CONTROLS; do runs+=("$scenario:$seed:$control"); done
  done
done
echo "Deney $EXP_ID: ${#runs[@]} koşu, aynı anda $EXP_PARALLEL"
docker compose up -d --build --wait clickhouse spark decision grafana

failed=0
for ((i = 0; i < ${#runs[@]}; i += EXP_PARALLEL)); do
  names=()
  for run in "${runs[@]:i:EXP_PARALLEL}"; do
    IFS=: read -r scenario seed label mode plan <<< "$run"
    id="$EXP_ID-$scenario-$label-s$seed"
    docker compose run -d --no-deps --name "$id" -e RUN_ID="$id" -e SCENARIO="$scenario" \
      -e SEED="$seed" -e CONTROL_MODE="$mode" -e FIXED_PLAN="$plan" sumo-bridge > /dev/null 2>&1
    names+=("$id")
  done
  echo "$(date +%H:%M:%S) grup $((i / EXP_PARALLEL + 1)): ${#names[@]} koşu başladı"
  for name in "${names[@]}"; do
    code=$(docker wait "$name")
    if [ "$code" != 0 ] || [ ! -f "results/raw/$name/summary.json" ]; then
      echo "HATA: $name (çıkış kodu $code)"; docker logs --tail 5 "$name"; failed=$((failed + 1))
    fi
    docker rm "$name" > /dev/null
  done
done
echo "$(date +%H:%M:%S) bitti, başarısız koşu: $failed"
[ "$failed" = 0 ]
docker compose run --rm --build analysis python experiments/analyze.py "$EXP_ID"
