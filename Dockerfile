FROM apache/airflow:3.4.0-python3.13

USER airflow

RUN mkdir -p /opt/airflow/project

WORKDIR /opt/airflow/project

COPY --chown=airflow:root pyproject.toml ./
COPY --chown=airflow:root src/ ./src/
COPY --chown=airflow:root scripts/ ./scripts/
COPY --chown=airflow:root config/reference/ ./config/reference/
COPY --chown=airflow:root dbt/ ./dbt/
COPY --chown=airflow:root dbt/profiles.example.yml ./dbt/profiles.yml

# Pin Airflow to prevent unintended upgrades during dependency installation.
RUN python -m pip install --no-cache-dir \
    "apache-airflow==3.4.0" \
    . \
    && python -m pip check