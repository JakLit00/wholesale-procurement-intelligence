# Business Logic

[Project overview](../README.md) · [Development Notes](development-notes.md) · [Power BI](power-bi/README.md)

## Business Objective

The project turns published wholesale food quotations into consistent evidence for comparing markets and following product prices over time. It answers four questions: what prices are available for a comparable product, how they differ between selected markets, how they change across periods, and how much of the collected evidence qualifies for analysis.

**Business assumption: all analyzed prices are treated as gross prices in PLN.** No VAT conversion, transport costs or transaction volumes are modeled. A quotation is a published price indication, not a completed purchase or a guaranteed offer.

## Data Definitions and Grain

| Term | Definition |
|---|---|
| Market | One of the four source markets, identified by `market_code`. |
| Product | A canonical identity assigned through the validated product reference mapping. |
| Product category | A classification from the canonical catalog, it is not itself a comparable product. |
| Standard unit | The denominator of a comparable price: `kg`, `l`, `piece`, `bunch`, `head` or `cob`. |
| Packaging | The source package description and its physical quantity, distinct from the quantity covered by the quoted price. |
| Publication | A source price list: market and publication date for HTTP sources, source publication ID for Targpiast. |
| Publication version | One distinct content state of a publication. |
| Metadata revision | One distinct combination of publication date, available publication time and source URL. |
| Extraction event | One capture of a source snapshot, with a UTC timestamp and links to content and metadata identities. |
| Price observation | One occurrence of a product row in a particular publication version, repeated identical rows remain separate occurrences. |
| Observation date | The source publication date used for analysis, not the date when the page was downloaded. |
| Processed batch | A complete serialized snapshot of the processed archive. Different batches can contain overlapping business history. |
| Analytical eligibility | Whether a current, accepted observation satisfies the product, price and unit rules for price analysis. |

Publication dates retain source meaning. Extraction timestamps are timezone-aware UTC values. A missing publication time remains unknown, it is not replaced with midnight.

## Business Rules

### Publication identity, versions and deduplication

Content hashes are calculated from the source records, preserving duplicate multiplicity. Metadata is versioned independently. Repeated extraction of unchanged content retains observation identity, a distinct publication with identical prices remains a separate publication.

Analytical models use only the active warehouse batch. For each market and publication, the latest extraction event is selected by extraction timestamp and event ID. This supplies the current content version and metadata revision. All observations belonging to that content version are retained, even if they were first captured in an earlier extraction. Previous versions remain available in the archive and landing layer, not as additional current price facts.

### Product, category and origin mapping

The mapping key is `(market_code, category_raw, product_name_raw, origin_raw, packaging_raw)`. Exact reference joins associate this key with canonical product attributes, unit rules and origin information. The catalog defines product category, family and optional variety, grouping by category does not make different products price-comparable.

Mappings carry status, confidence and `requires_manual_review`. Unmapped or lower-confidence products remain visible in quality data. A product does not require presence in every market to be eligible. Origin can be domestic, imported, unknown or ambiguous, missing country information is not filled with an assumed country.

### Units, packaging and price basis

Conversion requires a resolved positive `price_basis_quantity`. Physical package size alone is insufficient. Standard units remain separate: a price per bunch, head or piece is not converted into kilograms without a supported quantity basis.

Targpiast shelled pumpkin seeds in `5 kg.` packaging have a `conditional` mapping and an `unknown` price basis. Package size cannot justify conversion: basis quantity and standard prices remain NULL. These accepted observations are `unit_unresolved` and stay outside the price fact, the separate `kg.` mapping remains convertible.

The conversion code also supports explicitly documented `manual_override` mappings, producing `converted_with_override`. This supported status is distinct from the conditional mapping above, it is not a license to infer an unconfirmed price basis.

### Validation, exclusions and missing values

Great Expectations validates the standardized schema and status consistency before records are partitioned. A contract failure stops batch publication. Valid record outcomes are then separated as follows:

| Outcome | Treatment |
|---|---|
| Out of scope | Excluded from processed analytical observations, counted in the processing report. This includes recognized informational contact rows. |
| Invalid source price | Quarantined, no price analysis. Invalid formats and reversed ranges are not silently repaired. |
| Missing price | Retained as accepted evidence with unavailable price, no zero substitution. |
| Unmapped product or unresolved unit | Retained as accepted evidence with explicit statuses, no invented product identity or conversion. |
| Valid price and mapping | Retained for the separate analytical eligibility assessment. |

Range-width and robust statistical warnings are advisory. They flag observations for inspection without automatically replacing or deleting unusual quotations. Processing counts reconcile accepted, quarantined and excluded records to the source population.

### Analytical eligibility

`int_price_eligibility` evaluates current accepted observations in this order, the first failing condition determines the reported reason:

1. Product mapping must be `mapped` with a nonblank canonical code, otherwise `unmapped_product`.
2. Mapping confidence must be `high` and manual review explicitly false, otherwise `product_review_required`.
3. Source price status must be `valid`, otherwise `price_unavailable`.
4. Conversion must be `converted` or `converted_with_override`, with a nonblank standard unit, otherwise `unit_unresolved`.
5. Standard minimum, midpoint and maximum must be present, positive and ordered, otherwise `invalid_standard_price`.
6. An observation passing all conditions is `eligible` and enters `fct_price_observations`.

Current quarantined observations enter the quality mart with `is_price_eligible=false` and reason `quarantined`. Manual review is a property of records, not an additional disjoint segment alongside eligible and ineligible.

## Price Calculation Rules

Let `L` and `H` be the valid lower and upper quoted prices, and `q` the positive resolved price-basis quantity.

| Calculation | Formula | Meaning |
|---|---|---|
| Quoted midpoint | `(L + H) / 2` | The project’s reference price for one quoted range |
| Standard minimum | `L / q` | Minimum price per standard unit |
| Standard maximum | `H / q` | Maximum price per standard unit |
| Standard midpoint | `((L + H) / 2) / q` | Reference price per standard unit |

A single quoted price has equal minimum and maximum. Calculations use decimal arithmetic. Source-provided averages and percentage changes are not used as the basis of the project’s price measures. A midpoint is not a transaction-weighted average.

### Two distinct averaging rules

**dbt daily average:** within each day, market, product and standard unit, first average eligible midpoints inside each publication, then average the publication means. Publications receive equal weight. Daily minimum and maximum are the outer bounds across eligible observations. Observation counts are summed and publication counts count contributing publications.

**Power BI average:** average eligible standardized midpoints in the current filter context. Each observation receives equal weight. Market benchmarks apply the same rule across the selected markets, they do not give each market equal weight.

For publication A with midpoints **4 and 6**, and publication B with midpoint **9**, the daily publication-weighted result is `(5 + 9) / 2 = 7`. The observation-weighted result is `(4 + 6 + 9) / 3 ≈ 6.33`. Both follow their stated definitions and should not be substituted for each other.

## Detailed Business Logic Flow

```mermaid
flowchart TD
    S[Source rows and<br/>publication metadata] --> V[Assign publication, version<br/>and occurrence identities]
    V --> M[Apply product, category,<br/>origin and unit references]
    M --> P[Parse quoted prices<br/>and calculate midpoint]
    P --> U{Positive resolved<br/>price basis?}
    U -->|Yes, with valid price| C[Calculate<br/>standard-unit prices]
    U -->|No or price unavailable| N[Keep standardized<br/>prices unavailable]
    C --> G{Standardized<br/>contract valid?}
    N --> G
    G -->|No| STOP[Stop batch publication]
    G -->|Yes| O{Out of scope?}
    O -->|Yes| X[Exclude and count in processing report]
    O -->|No| Q{Invalid<br/>source price?}
    Q -->|Yes| QT[Quarantine]
    Q -->|No| A[Accept with explicit statuses]
    QT --> CQ[Select current<br/>publication versions]
    A --> CA[Select current<br/>publication versions]
    CQ --> DQ[Quality mart - ineligible]
    CA --> E1{Mapped product,<br/>high confidence,<br/>no review?}
    E1 -->|No| DQ
    E1 -->|Yes| E2{Valid price and<br/>resolved standard unit?}
    E2 -->|No| DQ
    E2 -->|Yes| E3{Standard prices present,<br/>positive and ordered?}
    E3 -->|No| DQ
    E3 -->|Yes| F[Eligible price fact]
    F --> QA[Quality mart - eligible]
    F --> DAY[Daily publication-weighted prices]
    F --> BI[Context-dependent report measures]
    DAY --> BI
    DQ --> KPI[Quality measures]
    QA --> KPI
```

The diagram distinguishes record classification from analytical eligibility. Both accepted and quarantined current observations contribute to quality reporting. Out-of-scope records do not enter the quality mart.

## Analytical Data Model

| Model | Grain | Purpose and analytical use |
|---|---|---|
| `dim_date` | One calendar date across the full years covered by current publications | Date filtering and calendar attributes, including dates without quotations |
| `dim_market` | One market code | Market name, city, region and country |
| `dim_product` | One represented canonical product, plus `__unknown__` | Product labels, category, family and variety, unmatched quality records retain a dimension member |
| `fct_price_observations` | One eligible observation occurrence in a current publication version within the active batch | Detailed standardized bounds/midpoint, origin, price basis and publication lineage |
| `mart_daily_prices` | Active batch × publication date × market × product × standard unit | Daily price bounds, publication-weighted average and coverage counts |
| `mart_data_quality` | Active batch × publication date × market × product × quality-status combination | Counts by mapping, review, price, conversion, eligibility and processing statuses |

The quality grain includes the status columns defined in the model, it does not include standard unit. Quality ratios therefore describe their own in-scope population rather than a unit-filtered price fact. Unmapped records use `__unknown__`. Daily price aggregates pool eligible origin and package details within the standard unit, detailed lineage remains in the price fact.

```mermaid
erDiagram
    DIM_DATE ||--o{ FCT_PRICE_OBSERVATIONS : filters
    DIM_DATE ||--o{ MART_DAILY_PRICES : filters
    DIM_DATE ||--o{ MART_DATA_QUALITY : filters
    DIM_MARKET ||--o{ FCT_PRICE_OBSERVATIONS : filters
    DIM_MARKET ||--o{ MART_DAILY_PRICES : filters
    DIM_MARKET ||--o{ MART_DATA_QUALITY : filters
    DIM_PRODUCT ||--o{ FCT_PRICE_OBSERVATIONS : filters
    DIM_PRODUCT ||--o{ MART_DAILY_PRICES : filters
    DIM_PRODUCT ||--o{ MART_DATA_QUALITY : filters
```

In the reporting model, the three dimensions filter each fact in one direction. There are no direct fact-to-fact relationships. Joins use publication date, market code and canonical product code, shared dimensions provide consistent filter propagation.

## Business Metrics and KPIs

SQL/dbt supplies standardized values, eligible rows, daily aggregates and quality counts. Power BI calculates filter-dependent measures, percentages and rankings are not stored as universal row-level results in dbt.

| Metric | Definition / Calculation | Business Interpretation |
|---|---|---|
| Daily average / minimum / maximum — dbt | Equal-weight mean of publication means / minimum lower bound / maximum upper bound | Daily price indication for one market, product and unit |
| `Price Observations` | Count of rows in the eligible price fact | Amount of usable price evidence, not sales volume |
| `Markets Covered` / `Products Tracked` | Distinct market / product identities represented by eligible observations in context | Coverage of the selected analytical population |
| `Publication Versions` | Distinct contributing publication-version identities in the price fact | Publication coverage behind the selected prices |
| `Latest Publication Date` | Latest publication date represented in the selected price data | Recency of available evidence |
| `Average Price PLN` | Arithmetic mean of eligible standardized midpoints | Observation-weighted reference price |
| `Minimum Price PLN` / `Maximum Price PLN` | Minimum standard lower bound / maximum standard upper bound | Outer range of selected published prices |
| `Price Spread PLN` | Maximum price minus minimum price | Absolute range of selected price bounds |
| `Market Benchmark PLN` | Average price across `ALLSELECTED(DIM_MARKET)` | Observation-weighted benchmark for the user’s selected markets |
| `Price vs Benchmark %` | `(Average Price − Benchmark) / Benchmark` | Relative position against the selected benchmark |
| `Market Price Rank` | Ascending dense rank of market averages | Rank within a comparable selected product/unit context, total rank is blank |
| `Cheapest Market` | Market name or names attaining the lowest market average | Lowest indicative average in the selection, including ties |
| `Cheapest Market Price PLN` / `Most Expensive Market Price PLN` | Minimum / maximum of the selected market averages | Endpoints of the cross-market average-price comparison |
| `Relative Market Price Gap %` | `(Highest market average − Lowest market average) / Highest market average` | Indicative relative gap, requires at least two comparable markets |
| `Analysis Reference Date` | Latest available observation date in the selected time context, independently of product and market filters | Common anchor for period comparisons |
| `Average Price 7D` / `Previous Average Price 7D` | Observation means for anchor−6…anchor / anchor−13…anchor−7 | Two adjacent seven-day calendar windows |
| `Average Price 30D` / `Previous Average Price 30D` | Observation means for anchor−29…anchor / anchor−59…anchor−30 | Two adjacent thirty-day calendar windows |
| `Price Change 7D %` / `Price Change 30D %` | `(Current-window average − Previous-window average) / Previous-window average` | Change between the corresponding available-price populations |
| `Total Observations` | Sum of quality-mart `observation_count` | Current in-scope accepted plus quarantined observations |
| `Eligible Observations` / `Ineligible Observations` | Quality counts passing eligibility / the remaining in-scope counts | Usable versus nonqualifying price evidence |
| `Price Eligibility Rate` | Eligible observations / total observations | Share of in-scope observations usable for price analysis |
| `Manual Review Observations` / `Manual Review Rate` | Counts flagged for manual review / those counts divided by total observations | Product-mapping review workload, overlaps ineligible observations |
| `Selected Price Unit` / `Price Chart Title` | Labels derived from report context | Unit-aware presentation of selected prices |

Price measures require a single product and standard unit. The benchmark retains the user’s market selection while removing the local market-row context. Ranking requires a valid benchmark for that selection, preventing rankings across mixed units. The relative gap is blank for fewer than two comparable markets or unavailable endpoint prices. Missing inputs and undefined divisions remain blank rather than becoming zero.

Quality measures sum `observation_count`, counting quality-mart rows would count status groups instead of source observations. The processing report covers the processed archive, including historical versions, whereas the analytical quality mart covers current versions. Their totals are not interchangeable without aligning the populations.

## Reporting Snapshot Procedure

A consistent reporting snapshot aligns all three facts with one active batch and reconciles their observation counts. Refresh also requires a successful full build and no active writer, a passing SQL check alone cannot establish those conditions. Follow the [operational reporting gate in Daily Use](../README.md#daily-use).

## Business Assumptions and Interpretation

- Use one canonical product and standard unit for price comparisons. Compatible units and mappings do not guarantee identical origin, quality, variety or commercial terms.
- Compare the selected publication periods explicitly. Different markets can contribute different dates and observation counts, an aggregate across them is an indicative comparison, not a simultaneous set of offers.
- A market with more observations has more influence on the report benchmark. Neither observation counts nor publication counts represent market size or sales volume.
- Missing days and prices are not filled forward. Missing evidence does not mean zero price, no stock or unchanged price.
- The Targpiast refresh lookback is an extraction setting, not a universal freshness threshold for analytical eligibility.
- A relative price gap identifies a difference in published reference prices. It does not estimate achievable savings after transport, order size or other procurement terms.
