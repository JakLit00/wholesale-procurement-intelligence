# Wholesale Procurement Intelligence Pipeline

An end-to-end batch data pipeline for comparing published wholesale food prices across four Polish markets, from source capture to validated analytical datasets and Power BI reporting.

**Stack:** Python, SQL, Selenium, Beautiful Soup, Requests, pandas, PyArrow, Parquet, Boto3, Docker, Docker Compose, Apache Airflow, PostgreSQL, AWS (EC2, EBS, S3, IAM, EventBridge Scheduler), Snowflake, dbt Core, Great Expectations, Power BI, DAX, pytest, Ruff, GitHub Actions.

[![CI](https://github.com/JakLit00/wholesale-procurement-intelligence/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/JakLit00/wholesale-procurement-intelligence/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Airflow 3.4.0](https://img.shields.io/badge/Airflow-3.4.0-017CEE?logo=apacheairflow&logoColor=white)](Dockerfile)
[![License MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Results](#project-at-a-glance) · [Architecture](#architecture) · [Power BI](#analytics-and-power-bi) · [Run on another computer](#run-on-another-computer) · [Daily use](#daily-use) · [Documentation](#documentation)

## Project Overview

Wholesale price lists differ in names, packaging, units and publication history. This project turns them into traceable product comparisons, price trends and quality indicators. Python and Airflow collect and process the data on AWS S3, Snowflake and dbt deliver six analytical models to a four-page Power BI report.

## Project at a Glance

| Metric | Value |
|---|---:|
| Wholesale markets | 4 |
| Eligible price observations | 10,124 |
| Daily price records | 9,388 |
| Python tests passed | 497 |
| dbt models | 15 |
| dbt data tests | 108 |
| Power BI report pages | 4 |

Recorded at final validation on **6 December 2026**, these are snapshot results, not live counters.

## Key Features

- **Traceable prices:** source snapshots, publication history and explicit product/unit mappings.
- **Reliable batches:** validated Parquet, immutable publication and transactional warehouse loading.
- **Automated operation:** weekday execution, retries and completion-based EC2 shutdown.
- **Analytical delivery:** tested dbt marts, consistent reporting snapshots and interactive Power BI comparisons.

## Architecture

Solid arrows show data movement, dotted arrows show orchestration or validation dependencies.

```mermaid
flowchart TB
    A[Airflow DAG]
    subgraph capture[Source capture]
        direction LR
        SRC[Four public<br/>wholesale markets] --> E[HTTP or Selenium<br/>and Beautiful Soup]
        E --> R[(Raw HTML<br/>and JSON)]
    end
    subgraph processing[Python processing]
        direction LR
        V[Publication<br/>versioning] --> N[Reference mapping<br/>and price normalization]
        N --> Q[Great Expectations<br/>and classification]
        Q --> B[Typed Parquet<br/>and quality report]
    end
    subgraph storage[S3 publication]
        direction LR
        SR[(raw archive)]
        SP[(processed batches<br/>and manifest)]
    end
    subgraph warehouse[Snowflake and dbt]
        direction LR
        L[Transactional<br/>Python loader] --> O[(LANDING<br/>and OPS)]
        O --> S[STAGING and<br/>INTERMEDIATE views]
        S --> M[(MARTS tables)]
    end
    C[Snapshot consistency check]
    BI[Power BI report]
    R --> V
    R -->|Raw snapshots| SR
    B -->|Processed batch| SP
    SP -->|Parquet via external stage| L
    M --> BI
    M -.-> C
    C -. refresh gate .-> BI
    A -. extract .-> E
    A -. process .-> V
    A -. publish .-> SP
    A -. load and dbt build .-> warehouse
```

Batches represent the processed archive. `OPS.ACTIVE_BATCH` selects the landing snapshot for dbt, its views resolve current publications and its MARTS tables serve reporting. PostgreSQL holds Airflow metadata only.

## Technology Stack

| Area | Technologies |
|---|---|
| Language | Python 3.13 |
| Extraction | Requests, Beautiful Soup, Selenium |
| Processing | pandas, PyArrow, Parquet |
| Data quality | Great Expectations |
| Orchestration | Apache Airflow 3.4.0 |
| Containerization | Docker, Docker Compose v2 |
| Orchestration metadata | PostgreSQL 16 |
| Cloud infrastructure | AWS EC2, EBS, S3, IAM, EventBridge Scheduler, boto3 |
| Data warehouse | Snowflake, Snowflake Python Connector |
| Transformation | dbt Core, dbt-snowflake |
| Testing and CI | pytest, Ruff, Git, GitHub Actions |
| Analytics | Power BI Desktop, Power Query, DAX |

Dependency pins and image versions: [pyproject.toml](pyproject.toml), [Dockerfile](Dockerfile), [compose.yaml](compose.yaml).

## Cloud Infrastructure

Solid arrows show data access, dotted arrows show control or authentication.

```mermaid
%%{init: {'flowchart': {'nodeSpacing': 20, 'rankSpacing': 25}}}%%
flowchart LR
    CLI[Operator: AWS CLI and SSH]
    PBI[Power BI Desktop]
    subgraph aws[AWS]
        EB[EventBridge Scheduler<br/>scoped IAM role]
        IR[IAM EC2 instance profile]
        S3[(Private S3 bucket)]
        subgraph ec2[EC2 - Amazon Linux 2023]
            SYS[systemd startup service]
            TIMER[systemd completion timer]
            subgraph docker[Docker Compose]
                AF[Airflow API server<br/>DAG processor<br/>Scheduler and LocalExecutor]
                PG[(PostgreSQL metadata)]
                SEL[Selenium Chrome]
                DBT[dbt Core process]
            end
            EBS[(Encrypted EBS - data and logs)]
        end
    end
    subgraph snowflake[Snowflake]
        WIF[AWS workload identity]
        SI[S3 storage integration<br/>restricted IAM read role]
        DB[(Project database<br/>XSMALL warehouse + monitor)]
    end
    CLI -. SSH tunnel .-> AF
    EB -. starts and stops .-> ec2
    SYS -. starts services .-> docker
    AF -. run status .-> TIMER
    TIMER -. graceful stop and host shutdown .-> SYS
    AF --> PG
    AF -. browser tasks .-> SEL
    AF <--> EBS
    IR -. temporary credentials .-> AF
    AF -->|Publish| S3
    S3 -->|Staged Parquet| DB
    AF -. authentication .-> WIF
    AF -. launches .-> DBT
    DBT -. authentication .-> WIF
    WIF -. authorizes .-> DB
    SI -. ExternalId and read access .-> S3
    SI -. permits stage access .-> DB
    DB -->|Read-only MARTS| PBI
```

Weekdays in `Europe/Warsaw`: EventBridge starts EC2 at **17:50**, Airflow runs at **18:00**, and the systemd timer checks completion every minute during that hour. A terminal run (success or failure), with no other active runs, permits graceful shutdown. The **19:00** EventBridge fallback can interrupt unfinished work, shutdown does not prove pipeline success.

SSH provides access to the loopback Airflow UI, PostgreSQL and Selenium ports stay internal. Instance-profile credentials, Snowflake workload identity and a separate S3 read role avoid embedded cloud keys. Warehouse auto-suspend, query timeouts and a resource monitor control compute usage.

## Business Logic Overview

```mermaid
flowchart TB
    subgraph preparation[Prepare price evidence]
        direction LR
        O[Source<br/>observations] --> N[Map products<br/>and units]
        N --> P[Calculate midpoint<br/>and standard prices]
        P --> Q[Validate and classify<br/>record outcomes]
    end
    subgraph analysis[Build comparable analytics]
        direction LR
        V[Select current<br/>publication versions] --> E[Assess<br/>eligibility]
        E --> F[Price facts and<br/>daily aggregates]
        E --> D[Quality<br/>counts]
        F --> K[Business<br/>metrics]
        D --> K
    end
    Q --> V
```

Python preserves archive versions, dbt selects current records and determines eligibility. [Business Logic](docs/business-logic.md) defines calculations, mappings and aggregation weights.

## Analytics and Power BI

The completed report presents six Snowflake MARTS models through four pages.

![Market Overview](docs/power-bi/images/market-overview.png)

| Report page | Business purpose |
|---|---|
| Market Overview | Inspect market, product and category coverage |
| Market Comparison | Compare selected markets using a benchmark, ranking and relative price gap |
| Product Explorer | Explore product price ranges and 7-day / 30-day changes |
| Data Quality | Understand eligibility, mapping, conversion and manual-review outcomes |

[Power BI documentation](docs/power-bi/README.md) covers pages, filters and measures.

## Data Sources

| Market | Location | Public quotations | Extraction |
|---|---|---|---|
| Zjazdowa | Łódź | [Price service](https://www.zjazdowa.com.pl/pl/serwis-cenowy/) | HTTP and Beautiful Soup |
| WGRO | Poznań | [Small-wholesale prices](https://wgro.com.pl/notowania-cenowe-maly-hurt/) | HTTP and Beautiful Soup |
| Elizówka | Elizówka, near Lublin | [Product prices](https://www.elizowka.pl/notowania-cen-produktow) | HTTP and Beautiful Soup |
| Targpiast | Wrocław | [Prices and publication archive](https://www.targpiast.com.pl/pl/notowania-cenowe) | Selenium and Beautiful Soup |

Source-access checks concern the listed pages and extraction approach, access rules and `robots.txt` directives must be rechecked before collection. Public access does not grant redistribution rights. Available history varies by source.

## Data Quality and Reliability

- **Lineage:** snapshots, publication versions, metadata revisions and observation identities preserve provenance.
- **Validation:** mapping cardinality checks, decimal arithmetic and schema contracts protect price calculations, quarantine and eligibility separate unusable evidence.
- **Publication:** idempotent batches, SHA-256 manifests and conditional S3 writes prevent overwrites, transactional loads reconcile counts and identities.
- **Reporting:** automated dbt tests and the [snapshot check](sql/snowflake/check_marts_snapshot.sql) validate grains, relationships, batch alignment and reconciled counts.

Details: [business rules](docs/business-logic.md) and [engineering decisions](docs/development-notes.md).

## Repository Structure

```text
.
├── .github/workflows/ci.yml
├── airflow/dags/              # Pipeline orchestration and infrastructure checks
├── config/                   # Reference mappings and AWS policy templates
├── dbt/                      # Models, seed, tests and profile template
├── deploy/                   # EC2 scripts and systemd units
├── docs/                     # Development, business and Power BI documentation
├── scripts/                  # Local pipeline, backfill and diagnostics
├── sql/snowflake/             # Warehouse setup and snapshot validation
├── src/wholesale_procurement/ # Shared Python implementation
├── tests/                    # Unit tests, integration tests and fixtures
├── .env.example
├── Dockerfile
├── compose.yaml
├── pyproject.toml
└── LICENSE
```

## Run on Another Computer

<details>
<summary>Expand the complete setup and verification guide</summary>

### 1. Prerequisites and scope

Use Python **3.13**, Git, and Chrome for local extraction. Airflow requires Docker with Linux containers and the **Compose v2** plugin supporting `--wait`. The cloud runtime uses Amazon Linux 2023, Docker, Compose v2, Git and host Python 3 with `zoneinfo`. The application itself runs in the supplied Python 3.13 image.

Cloud deployment additionally needs AWS and Snowflake accounts, an operator authorized to create the project resources, AWS CLI v2 with [browser login](https://docs.aws.amazon.com/cli/latest/reference/login/), and an SSH client. The EC2 deployment used a 2-vCPU / 8-GiB instance. Allocate disk space for images, raw snapshots, processed batches and logs. Cloud setup is manual, the repository contains configuration templates and SQL, not an infrastructure provisioner.

EC2, EBS, S3, public IPv4, Snowflake compute/storage and cross-region transfer may incur charges. Stopped EC2 instances can retain chargeable resources. Local processing and Python tests do not require AWS or Snowflake. Run only the branch of this guide you need. Replace `<...>` and `__...__` placeholders privately before using the examples.

### 2. Clone and prepare the local Python environment

From PowerShell:

```powershell
git clone https://github.com/JakLit00/wholesale-procurement-intelligence.git
Set-Location wholesale-procurement-intelligence
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pip check
python -m ruff check .
python -m pytest -q
```

On Linux, use `python3.13 -m venv .venv` and `source .venv/bin/activate`, then the same Python commands. Run project commands from the repository root.

### 3. Bootstrap the raw archive and run locally

Both the local pipeline and the DAG require an existing snapshot for each market. Bootstrap the three HTTP markets, then download at least one available Targpiast publication. The dates below are an example historical range, select the range required for your analysis.

```powershell
python -c "from wholesale_procurement.extraction.http_capture import capture_http_market, [capture_http_market(m) for m in ('zjazdowa', 'wgro', 'elizowka')]"
python scripts/backfill_targpiast.py --start-date 2025-12-01 --end-date 2026-12-04 --headless
python scripts/run_pipeline.py --offline
```

Keep the Targpiast HTML files and matching JSON metadata together. Confirm snapshots under `data/raw/{zjazdowa,wgro,elizowka,targpiast}/`. The backfill resumes from verified snapshots, `--refresh` revisits selected publications. Local Chrome is used unless `SELENIUM_REMOTE_URL` selects a reachable remote WebDriver.

The local CLI writes batches under `data/processed/batches/`. For a live refresh, run `python scripts/run_pipeline.py --lookback-days 7`. This CLI performs local extraction and processing, cloud publication and transformation are separate DAG tasks.

### 4. Configure local Airflow once

Copy `.env.example` to `.env.airflow` if it does not already exist. Set four independent values: `AIRFLOW_DB_PASSWORD`, `AIRFLOW_FERNET_KEY`, `AIRFLOW_API_SECRET_KEY` and `AIRFLOW_JWT_SECRET`. Generate URL-safe random passwords/secrets with `secrets.token_urlsafe(32)` and a valid Fernet key with `Fernet.generate_key()`:

```powershell
if (-not (Test-Path .env.airflow)) { Copy-Item .env.example .env.airflow }
python -c "import secrets; print(secrets.token_urlsafe(32))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
New-Item -ItemType Directory -Force airflow/logs, secrets, data | Out-Null
```

Run the random-value generator separately for each password/secret and store results only in private configuration. `AIRFLOW_DB_PASSWORD` must be URL-safe: the same raw value is used by PostgreSQL and the SQLAlchemy URI. Create `secrets/airflow-ui-passwords.json` with `{"admin":"<UNIQUE_UI_PASSWORD>"}`. Keep the environment file, password file and real dbt profile out of Git. Keep `S3_UPLOAD_ENABLED`, `SNOWFLAKE_ENABLED` and `DBT_ENABLED` at `false` for local Airflow.

On Linux, grant the image’s `airflow` user (UID 50000, group 0) access to `data/`, `airflow/logs/` and the UI password file. Scope ownership and permissions to these project paths, do not make secrets world-readable. Docker Desktop uses its host file-sharing permissions.

```powershell
docker build -t wholesale-procurement-airflow:3.4.0 .
docker compose --env-file .env.airflow config --quiet
docker compose --env-file .env.airflow up -d --wait postgres selenium
docker compose --env-file .env.airflow run --rm airflow-init
docker compose --env-file .env.airflow up -d --no-deps --wait airflow-api-server airflow-dag-processor
docker compose --env-file .env.airflow up -d --no-deps --wait airflow-scheduler
docker compose --env-file .env.airflow ps
```

Open `http://localhost:8085`, sign in, enable `wholesale_procurement_pipeline` and trigger it with `offline: true`. Check that all tasks complete, then pause the local DAG if scheduled execution is unwanted. `offline` skips extraction only, cloud flags independently control downstream integrations. `airflow-init` is a one-time metadata initialization step, not a daily action. Compose references an image, so build it with `docker build`, not `docker compose build`.

### 5. Create the AWS resources

Authenticate the local operator using `aws login --profile <AWS_PROFILE>` and confirm the intended identity with `aws sts get-caller-identity --profile <AWS_PROFILE>`. Do not copy these credentials to EC2.

In `eu-north-1`, create a project EC2 instance with Amazon Linux 2023, encrypted EBS, an SSH key pair and a Security Group allowing port 22 only from the operator’s current public IPv4 `/32`. Use a reachable public subnet with outbound HTTPS. Require IMDSv2 and set the metadata response hop limit to 2 for the containerized workload. Set instance-initiated shutdown behavior to **Stop**. Do not expose Airflow, PostgreSQL or Selenium ports publicly.

Create a dedicated S3 bucket with Block Public Access enabled and SSE-S3 encryption. Attach an EC2 instance profile trusted by `ec2.amazonaws.com`. Its application policy needs `s3:GetBucketLocation` on this bucket, `s3:ListBucket` restricted to `raw/*` and `processed/*`, and `s3:GetObject` / `s3:PutObject` on those object prefixes. Do not grant deletion or access to unrelated buckets. The pipeline obtains temporary credentials from the instance profile.

Create a separate Snowflake S3 read role using [the read-policy template](config/aws/snowflake-s3-read-policy.json). Its trust relationship is completed in the next step using [the trust-policy template](config/aws/snowflake-trust-policy.json).

### 6. Configure Snowflake and its integrations

Use private working copies of [the setup SQL](sql/snowflake/) and replace the bucket, AWS role ARN and account placeholders. Execute scripts `01`–`05` in order with the administrative roles specified in each file. They create compute, roles, schemas and the initially disabled storage integration.

Run `DESC INTEGRATION WHOLESALE_S3_INTEGRATION`. Insert its `STORAGE_AWS_IAM_USER_ARN` and `STORAGE_AWS_EXTERNAL_ID` into the Snowflake S3 role’s trust policy. Then execute scripts `06`–`20` in order: enable the integration, create the Parquet stage and landing/operational tables, configure AWS workload identity, and create transformation and reader grants.

The `__EC2_ROLE_ARN__` placeholder identifies the instance-profile role, not the S3 read role. The production service user is `WHOLESALE_PIPELINE_SERVICE`, loader and dbt select their respective roles. `WHOLESALE_WH` is XSMALL with 60-second auto-suspend, statement limits and `WHOLESALE_RM`.

For reporting, create the dedicated `WHOLESALE_POWERBI_SERVICE` principal, grant `WHOLESALE_READER`, and configure a dedicated user network policy for the operator’s public IPv4 `/32`. Create a PAT restricted to the reporting role and store it privately. This is a separate manual account step, the numbered scripts create reader privileges but do not provision this reporting identity or token. Use project-specific policies rather than changing unrelated account-wide access.

After step 7 has populated landing data, optional local dbt development uses the ignored `dbt/profiles.yml`. Copy the example profile only when no real profile already exists, then set the account and interactive user:

```powershell
if (-not (Test-Path dbt/profiles.yml)) { Copy-Item dbt/profiles.example.yml dbt/profiles.yml }
$env:SNOWFLAKE_ACCOUNT = '<SNOWFLAKE_ACCOUNT>'
$env:SNOWFLAKE_USER = '<DEVELOPMENT_USER>'
$env:DBT_SEND_ANONYMOUS_USAGE_STATS = 'false'
dbt debug --project-dir dbt --profiles-dir dbt --target dev
dbt build --project-dir dbt --profiles-dir dbt --target dev
```

Grant `WHOLESALE_TRANSFORMER` to the intended development user before this step. The dev target uses interactive OAuth and `DBT_DEV`, its build requires populated landing data. The production target uses AWS workload identity inside EC2. The image includes the profile template, so no real local profile needs to be copied into it.

### 7. Deploy to EC2 using Git Bundle and SCP

Install Git, Docker Engine and Compose v2 on the new host, enable Docker, and verify `sudo docker compose version`. Use `ec2-user` with `sudo docker`, membership of the Docker group is not required. Verify the SSH host fingerprint through AWS before accepting a new host key.

On the workstation, package the selected `main` revision and transfer it without installing GitHub credentials on EC2:

```powershell
git bundle create ../wholesale-procurement.bundle main
scp -i "<SSH_KEY_PATH>" ../wholesale-procurement.bundle ec2-user@<EC2_PUBLIC_IP>:~/wholesale-procurement.bundle
ssh -i "<SSH_KEY_PATH>" ec2-user@<EC2_PUBLIC_IP>
```

For the first deployment on the new host:

```bash
mkdir -p ~/projects
git clone --branch main ~/wholesale-procurement.bundle ~/projects/wholesale-procurement-intelligence
cd ~/projects/wholesale-procurement-intelligence
git bundle verify ~/wholesale-procurement.bundle
git rev-parse HEAD
mkdir -p data airflow/logs secrets
sudo systemctl enable --now docker
```

Transfer the initialized raw archive from the workstation, preserving the Targpiast pairs:

```powershell
scp -i "<SSH_KEY_PATH>" -r data/raw ec2-user@<EC2_PUBLIC_IP>:~/projects/wholesale-procurement-intelligence/data/
```

On EC2, create private `.env.airflow` and `secrets/airflow-ui-passwords.json` as in step 4, using independent secrets. Set `AWS_DEFAULT_REGION=eu-north-1`, `S3_BUCKET_NAME=<S3_BUCKET>`, `SNOWFLAKE_ACCOUNT=<SNOWFLAKE_ACCOUNT>` and all three cloud flags to `true`. Do not add AWS access keys or a Snowflake password for the pipeline service.

```bash
sudo chown -R 50000:0 data airflow/logs
sudo chmod -R u+rwX,g+rwX,o-rwx data airflow/logs
sudo chown 50000:0 secrets/airflow-ui-passwords.json
sudo chmod 660 secrets/airflow-ui-passwords.json
chmod 600 .env.airflow
sudo docker build -t wholesale-procurement-airflow:3.4.0 .
sudo docker compose --env-file .env.airflow config --quiet
```

Repeat the service startup commands from step 4 with `sudo`, including `airflow-init` on this new metadata database. Optional diagnostics for production connectivity and DAG imports:

```bash
sudo docker compose --env-file .env.airflow exec -T airflow-scheduler airflow dags list-import-errors
sudo docker compose --env-file .env.airflow exec -T airflow-scheduler airflow config get-value scheduler create_cron_data_intervals
sudo docker compose --env-file .env.airflow exec -T airflow-scheduler dbt debug --project-dir /opt/airflow/project/dbt --profiles-dir /opt/airflow/project/dbt --target prod
```

Expected results are no import errors, `false` for the cron setting and successful dbt connectivity. Open the SSH tunnel described in Daily Use and run the main DAG with `offline: false`. Verify its successful completion, objects under the S3 `raw/` and `processed/batches/` prefixes, and the Snowflake snapshot using the reporting gate below. Keep `infrastructure_smoke_test` paused outside explicit infrastructure checks.

### 8. Enable automatic lifecycle management

The supplied service files use `/home/ec2-user/projects/wholesale-procurement-intelligence`. If deploying elsewhere, adjust the service working directory and shell-script path together. Install the project units and scripts on EC2:

```bash
sudo install -d -o root -g root -m 755 /usr/local/lib/wholesale-procurement
sudo install -o root -g root -m 644 deploy/ec2/check_pipeline_completion.py /usr/local/lib/wholesale-procurement/
sudo install -o root -g root -m 755 deploy/ec2/stop_after_pipeline.sh /usr/local/lib/wholesale-procurement/
sudo install -o root -g root -m 644 deploy/systemd/wholesale-procurement-* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wholesale-procurement-airflow.service wholesale-procurement-shutdown.timer
sudo systemctl status wholesale-procurement-airflow.service wholesale-procurement-shutdown.timer
```

`active (exited)` is normal for the oneshot Airflow service. Enable `wholesale_procurement_pipeline` in Airflow. Its schedule is `0 18 * * 1-5`, with `catchup=False`, one active run and four concurrent tasks. `CREATE_CRON_DATA_INTERVALS=false` explicitly preserves trigger-time cron semantics.

In EventBridge Scheduler, create group `wholesale-procurement` and the following schedules, with timezone `Europe/Warsaw` and flexible time window off:

| Schedule | Expression | Universal API target | Input |
|---|---|---|---|
| `wholesale-procurement-start` | `cron(50 17 ? * MON-FRI *)` | `arn:aws:scheduler:::aws-sdk:ec2:startInstances` | `{"InstanceIds":["<EC2_INSTANCE_ID>"]}` |
| `wholesale-procurement-stop` | `cron(0 19 ? * MON-FRI *)` | `arn:aws:scheduler:::aws-sdk:ec2:stopInstances` | `{"InstanceIds":["<EC2_INSTANCE_ID>"]}` |

Use a scheduler execution role trusted by `scheduler.amazonaws.com`, scoped by source account and schedule-group ARN. Allow only `ec2:StartInstances` and `ec2:StopInstances` on this instance. Set two retry attempts, with maximum event ages of 300 seconds for start and 600 seconds for stop. Do not enable forced stopping. Enable schedules after initial runtime verification, daily operation does not require manually starting each container.

### 9. Apply the reporting gate and stop safely

After a successful full production `dbt build`, ensure no pipeline/writer is active. In Snowflake select database `WHOLESALE_PROCUREMENT` and run [check_marts_snapshot.sql](sql/snowflake/check_marts_snapshot.sql) using an authorized project role with access to OPS and MARTS. Require `SNAPSHOT_STATUS=PASS` and plausible counts before refreshing reporting data. The query checks active-batch alignment and count reconciliation, it does not itself confirm build success or exclude concurrent writers. If a build fails, correct the cause and rerun the transformation before refreshing.

For local shutdown, use `docker compose --env-file .env.airflow stop --timeout 60`. On EC2 use `sudo systemctl stop wholesale-procurement-airflow.service` for a controlled manual service stop, then stop the instance when appropriate. Keep persistent volumes for subsequent operation. At project close, disable EventBridge schedules, suspend warehouse compute, review retained EBS/S3/IPv4 resources and revoke unused reporting credentials. Preserve presentation materials before removing resources.

</details>

## Daily Use

**Automatic:** the [weekday lifecycle](#cloud-infrastructure) starts the host, runs the pipeline and stops the environment. Check the DAG result separately from instance state.

**Access and runs:** renew AWS authorization with `aws login --profile <AWS_PROFILE>`. Obtain EC2’s current public address, restrict SSH ingress to your current public IPv4 `/32`, and open the tunnel:

```powershell
ssh -i "<SSH_KEY_PATH>" -N -L 127.0.0.1:18085:127.0.0.1:8085 ec2-user@<EC2_PUBLIC_IP>
```

At `http://localhost:18085`, inspect DAG/task status and logs. Trigger a manual run only when needed: `offline: false` collects sources, `offline: true` reuses the archive. Optional CLI checks on EC2:

```bash
cd ~/projects/wholesale-procurement-intelligence
sudo docker compose --env-file .env.airflow exec -T airflow-scheduler airflow dags list-runs wholesale_procurement_pipeline --state running
sudo docker compose --env-file .env.airflow exec -T airflow-scheduler airflow dags list-runs wholesale_procurement_pipeline --state queued
```

**Reporting gate:** inspect S3 publication and warehouse results. Require a successful full production `dbt build` and no active pipeline or other writer. With an authorized OPS/MARTS role, run [check_marts_snapshot.sql](sql/snowflake/check_marts_snapshot.sql) in `WHOLESALE_PROCUREMENT`. Require `SNAPSHOT_STATUS=PASS` and expected counts: one non-null active batch, matching batch IDs across all three facts, fact count = daily observation sum = eligible quality count, and positive total quality count. PASS alone does not prove build success or writer absence, complete any failed build before refresh.

**Refresh and costs:** authenticate Power BI with the dedicated reader identity and private PAT. Update its Snowflake user network policy when your public IP changes, separately from the AWS Security Group, then refresh. Close the tunnel and review warehouse/AWS usage. Routine runs stop automatically, exceptional manual sessions use the controlled stop in [setup](#run-on-another-computer).

## Testing and CI

```powershell
python -m pip check
python -m ruff check .
python -m pytest -q
```

Tests cover extraction, mappings, prices, versioning, batch idempotency, storage conflicts, transactions and shutdown decisions. Mocks isolate external services, integration tests use temporary local data.

[GitHub Actions](.github/workflows/ci.yml) runs dependency checks, Ruff and pytest on Ubuntu/Windows for `main` pushes, pull requests and manual dispatch. dbt adds 108 data tests and four synthetic unit tests, production builds exclude the synthetic tests. Cloud and report validation are recorded separately in [Development Notes](docs/development-notes.md#15-final-validation-and-documentation).

## Scope and Assumptions

- **Prices are treated as gross PLN quotations.** They are not transactions, VAT conversion, transport costs and purchase volumes are outside scope.
- Compare one canonical product and standard unit. Publication dates, origin and commercial quality can differ, historical coverage depends on each source.
- Missing prices remain missing. Unresolved price bases stay in quality reporting and outside price analysis.
- Daily dbt averages weight publications equally, report averages and selected-market benchmarks weight observations equally. See the [numerical example](docs/business-logic.md#two-distinct-averaging-rules).

## Documentation

- [Development Notes](docs/development-notes.md) — engineering sequence, decisions and validation.
- [Business Logic](docs/business-logic.md) — rules, calculations, grains and metrics.
- [Power BI Documentation](docs/power-bi/README.md) — semantic model, report pages and screenshots.

## License

Original code and documentation: [MIT License](LICENSE), copyright © 2026 Jakub. Third-party data, market content and assets retain their separate terms.
