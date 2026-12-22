FROM python:3.12-slim

# SUMO ikili dosyalarının ihtiyaç duyduğu sistem kütüphaneleri
RUN apt-get update && apt-get install -y --no-install-recommends \
      libx11-6 libxext6 libxrender1 libxft2 libxcursor1 libxfixes3 libxinerama1 \
      libglu1-mesa libgl1 libfontconfig1 libgomp1 libatomic1 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
      eclipse-sumo==1.29.0.1 \
      traci==1.29.0 \
      sumolib==1.29.0 \
      confluent-kafka==2.16.2 \
      clickhouse-connect==1.14.0

ENV SUMO_HOME=/usr/local/lib/python3.12/site-packages/sumo

RUN pip install --no-cache-dir pyyaml==6.0.2
