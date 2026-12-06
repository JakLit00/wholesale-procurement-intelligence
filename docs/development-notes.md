# Development Notes

[Project overview](../README.md) · [Business Logic](business-logic.md) · [Power BI](power-bi/README.md)

The project progressed from source analysis to a deployed batch pipeline and completed report. These stages explain the engineering decisions.

## 1. Requirements and Business Analysis

The business scope was defined around published wholesale food prices: comparable product prices, historical variation, market coverage and the quality of the evidence behind each comparison. Transaction volumes, transport costs and realized procurement savings were outside that scope.

The resulting requirements emphasized source preservation, repeatable processing, publication history and explicit eligibility rules. Gross PLN pricing was adopted as the business assumption, missing or ambiguous quotations were to remain distinguishable from usable prices.

## 2. Data Source Analysis and Architecture Design

Zjazdowa, WGRO, Elizówka and Targpiast were examined for page structure, price formats, publication dates, product descriptions, packaging and historical availability. Three sources could be retrieved through HTTP, Targpiast required browser interaction with its publication archive.

The architecture assigned source handling and standardization to Python, orchestration to Airflow, archive storage to S3, warehouse storage to Snowflake, analytical transformations to dbt and interactive measures to Power BI. A single-host batch runtime matched the data volume and publication frequency. PostgreSQL was reserved for Airflow metadata.

## 3. Project and Environment Setup

A Python 3.13 package was organized into extraction, versioning, standardization, quality, storage and warehouse modules. CLI entry points use the same execution functions as the DAG, keeping the business rules in one implementation.

Direct dependencies were pinned in `pyproject.toml`, environment and profile templates were separated from private configuration. Git and Docker ignore rules exclude credentials, local environments, raw archives, generated batches and logs. Platform-specific Snowflake connector pins support both Windows development and Linux execution.

## 4. Data Extraction and Raw Storage

Requests and Beautiful Soup extract the HTTP sources. Parsers verify the expected table structure and retain source fields before standardization. HTTP capture uses bounded requests, an explicit user agent and response-size checks.

Selenium selects Targpiast publications, waits for table replacement and verifies the selected publication before and after capture. The backfill resumes from verified snapshots and can revisit publications to detect corrections. HTML and accompanying JSON metadata preserve the evidence behind each extraction, extraction timestamps use UTC, separately from publication dates and times.

The initial Targpiast backfill covered 95 publications from 1 December 2025 to 27 November 2026. Other markets contributed their available current quotations, so historical coverage was treated as source-dependent from the start.

## 5. Processing, Product Mapping and Unit Standardization

Source profiling produced a canonical catalog and separate product, unit and origin mappings. Their shared key contains the market, raw category, product name, origin and packaging. Cardinality and key-consistency checks prevent reference joins from multiplying observations.

Prices are parsed with decimal arithmetic. Quoted minimum, maximum and midpoint are kept separately from prices per standard unit. Package size and price-basis quantity are distinct fields: a known package size alone does not authorize conversion. Unconfirmed bases follow the `conditional` / `unknown` path, preserving the original observation while leaving standard prices unavailable.

## 6. Data Quality and Analytical Qualification

Great Expectations validates the standardized-record contract before batch publication. Contract violations stop processing. Records are then partitioned into accepted, quarantined and out-of-scope groups, with count reconciliation across the partition.

Invalid source prices are quarantined. Missing prices and unresolved mappings remain accepted records with explicit statuses, allowing quality reporting without inventing values. Range-width and robust statistical warnings support inspection without automatically removing unusual valid prices. dbt subsequently applies the stricter rules for admission to price analysis.

## 7. Publication Versioning and Local Batches

Publication identity, content identity, metadata revisions and extraction events were modeled separately. A corrected date can therefore select new metadata without requiring new price observations. An occurrence ordinal preserves repeated identical rows within a publication version.

The archive is processed into five typed Parquet datasets, a JSON quality report and a manifest containing file sizes, SHA-256 hashes and row counts. A prepared temporary directory is published as a complete batch, an existing batch is verified rather than overwritten. Full archive processing keeps the design straightforward at this scale and applies current reference rules consistently to historical observations.

## 8. Containerization and Airflow Orchestration

The custom Airflow image installs the application and dbt project. Compose separates the API server, scheduler, DAG processor, PostgreSQL and Selenium Chrome. Persistent host mounts retain data and logs, the UI is accessible through host loopback.

The main DAG coordinates four extraction tasks, local processing, S3 publication, Snowflake loading and dbt transformation. It passes small summaries through XCom. Task-specific retries and execution timeouts isolate transient integration failures. `max_active_runs=1` serializes pipeline runs, while four concurrent tasks allow independent source extraction.

The weekday schedule uses `Europe/Warsaw`, `catchup=False` and explicitly configured trigger-time cron semantics. An `offline` run reuses snapshots while leaving downstream cloud stages governed by their own enablement flags.

## 9. Automated Testing and Continuous Integration

pytest tests were added alongside extraction, standardization, versioning and storage work. Fixtures, temporary directories and mocks cover repeat runs, malformed inputs, metadata-only changes, duplicate source rows, interrupted publication and downstream blocking after extraction failure.

GitHub Actions runs dependency checks, Ruff and pytest on Windows and Linux for `main` and its pull requests. Cloud credentials are unnecessary for this suite. Container and cloud validation complement these checks rather than being represented as part of Python CI.

## 10. AWS Infrastructure and S3 Storage

The runtime was deployed to EC2 in `eu-north-1` on Amazon Linux 2023 with encrypted EBS, restricted SSH access and an instance profile. The operator connects through SSH and forwards the loopback Airflow endpoint, application credentials are supplied through workload identity rather than embedded cloud keys.

S3 receives raw snapshots before processed batch files. Conditional writes prevent application-level replacement, existing objects are verified against size and hash, and the processed manifest is written last. A private bucket, SSE-S3 encryption and prefix-scoped permissions separate project storage from other resources. Deployment uses Git Bundle and SCP, with no GitHub credentials required on the host.

## 11. Snowflake Integration and Warehouse Loading

Snowflake was configured with project-specific roles, landing and operational tables, transformation schemas and a restricted S3 storage integration. Loader and transformer operations use AWS workload identity, reporting uses a separate reader role. An XSMALL warehouse, auto-suspend, query timeouts and a resource monitor keep compute aligned with the workload.

The loader checks the manifest, reads Parquet through the external stage with explicit type conversion, and reconciles row counts and unique identities. A transaction loads the datasets, registers the batch and changes the active-batch pointer. Reprocessing an already registered batch leaves the current active snapshot unchanged. Failure-path validation exercised transaction rollback.

## 12. dbt Transformations and Analytical Marts

Fifteen models were implemented across `STAGING`, `INTERMEDIATE` and `MARTS`, supported by the market reference seed. Staging selects the active batch, intermediate models select current publication versions and classify price eligibility. The six reporting models comprise three dimensions, one detailed price fact and two marts.

Daily price aggregation first averages observations within a publication, then gives publications equal weight within each day, market, product and unit. This definition is tested with unequal publication row counts. Four synthetic unit tests cover publication selection, current observations, eligibility and daily aggregation, 108 data tests cover the resulting contracts and reconciliations.

Development models use `DBT_DEV` and interactive OAuth. Production uses workload identity, views for staging/intermediate logic and tables for reporting. The Airflow dbt task runs data tests with the build and can be retried after a registered batch is skipped by the loader.

## 13. Automated Cloud Scheduling

EventBridge Scheduler starts the instance at 17:50 and supplies a 19:00 stop fallback on weekdays. systemd starts Compose services in dependency order and waits for health checks. A separate timer checks the 18:00 scheduled DAG run and permits graceful shutdown after a terminal result when no other runs are active.

The lifecycle components were validated through start/stop checks, service startup, health checks and shutdown decision tests. The 19:00 fallback bounds runtime independently of pipeline success. The deployed schedule and timezone match Airflow, including daylight-saving changes.

## 14. Power BI Reporting

The completed report connects to Snowflake MARTS through the dedicated reader identity. Its semantic model has three dimensions shared by three fact tables, nine active relationships and one-way filtering from dimensions to facts. DAX measures are organized in `_Measures`, the date dimension is marked as a date table.

Data profiling informed four pages: Market Overview, Market Comparison, Product Explorer and Data Quality. Report averages weight observations equally, while market comparisons preserve the user’s selected markets. Product and unit guards keep price measures comparable. `Relative Market Price Gap %` expresses an indicative difference between market averages and requires at least two comparable markets.

## 15. Final Validation and Documentation

The recorded validation on **6 December 2026** included 497 passing Python tests, successful Ruff and dependency checks, valid Compose configuration and a successful full cloud DAG run through S3, Snowflake and dbt. The reporting snapshot reconciled **10,124 eligible observations**, **9,388 daily rows** and **11,418 in-scope quality observations**. These are counts from that validation snapshot, not fixed targets for future runs.

Eight Power BI regression checks covered snapshot identity, count reconciliation, unresolved price bases, benchmark calculations, ranking and price gaps, mixed-unit/product guards, period comparisons and filter propagation across facts. The reporting procedure requires a successful full build, no active writer, a passing `check_marts_snapshot.sql` result and expected counts before refresh.

Documentation and report screenshots provide a public presentation independent of continued cloud operation.
