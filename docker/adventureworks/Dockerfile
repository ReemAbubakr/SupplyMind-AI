# One-time loader: downloads AdventureWorks from its publishers and loads it into PostgreSQL.
# The data is fetched when the container runs. It is not part of this image or of the repository.
FROM postgres:16

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl ruby unzip \
    && rm -rf /var/lib/apt/lists/*

COPY docker/adventureworks/load.sh /usr/local/bin/load-adventureworks
USER postgres
WORKDIR /tmp
ENTRYPOINT ["bash", "/usr/local/bin/load-adventureworks"]
