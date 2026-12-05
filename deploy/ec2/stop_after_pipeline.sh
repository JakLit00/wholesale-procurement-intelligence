#!/bin/bash
set -euo pipefail

cd /home/ec2-user/projects/wholesale-procurement-intelligence

if ! /usr/bin/systemctl is-active --quiet wholesale-procurement-airflow.service; then
    exit 0
fi

runs=$(/usr/bin/docker compose --env-file .env.airflow exec -T airflow-scheduler airflow dags list-runs wholesale_procurement_pipeline --output json)

if printf '%s\n' "$runs" | /usr/bin/python3 /usr/local/lib/wholesale-procurement/check_pipeline_completion.py; then
    echo "Stopping Airflow after scheduled pipeline completion."

    /usr/bin/systemctl stop wholesale-procurement-airflow.service
    /usr/bin/systemctl poweroff
else
    status=$?

    if [ "$status" -eq 3 ]; then
        exit 0
    fi

    exit "$status"
fi