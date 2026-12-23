FROM apache/spark:3.5.5

USER root

# Kafka kaynağı/hedefi için bağlayıcı jar'ları (Spark 3.5.5 / Scala 2.12)
RUN cd /opt/spark/jars && M=https://repo1.maven.org/maven2 && \
    curl -fsSLO $M/org/apache/spark/spark-sql-kafka-0-10_2.12/3.5.5/spark-sql-kafka-0-10_2.12-3.5.5.jar && \
    curl -fsSLO $M/org/apache/spark/spark-token-provider-kafka-0-10_2.12/3.5.5/spark-token-provider-kafka-0-10_2.12-3.5.5.jar && \
    curl -fsSLO $M/org/apache/kafka/kafka-clients/3.4.1/kafka-clients-3.4.1.jar && \
    curl -fsSLO $M/org/apache/commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar

# İmajdaki Python 3.8 ile uyumlu son sürümlerden biri
RUN pip3 install --no-cache-dir "clickhouse-connect==0.7.19" "pyyaml==6.0.1"

USER spark
