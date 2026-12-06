# Wholesale Procurement Intelligence — Power BI Report

[Project overview](../../README.md) · [Business Logic](../business-logic.md) · [Development Notes](../development-notes.md)

## Report Overview

The completed Power BI report is the analytical endpoint of the Wholesale Procurement Intelligence Pipeline. It uses validated Snowflake data to compare published food prices, explore product history and explain which observations are suitable for analysis.

Four pages connect price analysis with its supporting evidence: Market Overview, Market Comparison, Product Explorer and Data Quality. The public presentation consists of this documentation and report screenshots.

## Data Source and Semantic Model

The report connects to `WHOLESALE_PROCUREMENT.MARTS` in Snowflake through the dedicated `WHOLESALE_READER` role. Product mapping, price normalization, publication selection and eligibility are prepared upstream by Python and dbt, Power Query connects the reporting tables, and DAX supplies interactive calculations.

| Tables | Reporting role |
|---|---|
| `DIM_DATE`, `DIM_MARKET`, `DIM_PRODUCT` | Shared date, market and product context |
| `FCT_PRICE_OBSERVATIONS` | Eligible standardized price observations and publication lineage |
| `MART_DAILY_PRICES` | Daily prices and observation/publication counts |
| `MART_DATA_QUALITY` | Mapping, review, conversion and eligibility counts |

The semantic model is a fact constellation: each of the three fact tables has an active many-to-one relationship with each of the three dimensions. Nine relationships propagate filters from dimensions to facts in one direction. Facts do not filter one another directly. `DIM_DATE` is the designated date table, measures are organized in the disconnected `_Measures` table.

The [analytical model diagram and metric definitions](../business-logic.md#analytical-data-model) describe the grains and calculations. Report averages weight eligible observations equally. Market benchmarks use the selected market population, the daily dbt model separately weights publications equally. Product and unit guards keep price comparisons meaningful.

## Report Pages

### 1. Market Overview

![Market Overview — coverage and category distribution](images/market-overview.png)

**Purpose:** establish the breadth of the available price evidence before comparing individual products. Which markets and product categories are represented? How broad is each market’s coverage? How much of the evidence qualifies for price analysis?

**Key Metrics and Visualizations:** KPI cards summarize markets, products, price observations and eligibility. Category treemaps, a donut chart, bar charts and a coverage matrix show how observations and products are distributed across markets and categories. Measures: `Markets Covered`, `Products Tracked`, `Price Observations` and `Price Eligibility Rate`.

**Interactions and Filtering:** use the page’s date and business filters to narrow coverage, selecting categories or markets updates the relevant context. A common recent period is useful for reviewing coverage across all four sources.

### 2. Market Comparison

![Market Comparison — market averages, benchmark and relative price gap](images/market-comparison.png)

**Purpose:** compare indicative prices for a selected product and standard unit across the selected markets. Which selected market has the lowest average? How far is a market above or below the benchmark? What relative price gap exists within a comparable selection?

**Key Metrics and Visualizations:** A price-comparison matrix, conditional formatting, bar charts and KPI cards show market averages, the selected-market benchmark, the cheapest market and the relative gap between the highest and lowest market averages. Measures: `Average Price PLN`, `Market Benchmark PLN`, `Price vs Benchmark %`, `Market Price Rank`, `Cheapest Market`, `Cheapest Market Price PLN` and `Relative Market Price Gap %`.

**Interactions and Filtering:** filter the product, period and markets, keeping a single standard unit. Ranking responds to the selected markets. The relative gap requires at least two comparable markets, incomparable or insufficient selections return blank results.

The benchmark weights observations equally, so markets with more observations contribute more. The relative gap describes published price differences and excludes transport costs and transaction volumes.

### 3. Product Explorer

![Product Explorer — price history and period comparisons](images/product-explorer.png)

**Purpose:** examine the history and price range of a selected product using its available publications. How has the published price changed? What range of prices was observed? How do recent available observations compare with the preceding period?

**Key Metrics and Visualizations:** The main historical price chart uses a continuous date axis, retaining the actual spacing between publications. Price and period-change indicators provide the minimum, maximum, average and comparisons between adjacent seven-day and thirty-day windows. Measures: `Average Price PLN`, `Minimum Price PLN`, `Maximum Price PLN`, `Average Price 7D`, `Price Change 7D %`, `Average Price 30D`, `Price Change 30D %`, `Selected Price Unit` and `Price Chart Title`.

**Interactions and Filtering:** select the product, market and date range and inspect the resulting price context. The longer Targpiast archive supports extended historical exploration, the reference date and window definitions are specified in Business Logic.

### 4. Data Quality

![Data Quality — eligibility, mapping and conversion outcomes](images/data-quality.png)

**Purpose:** explain the usable analytical population and the reasons that other observations remain outside price analysis. What share of the evidence supports price comparisons? Which eligibility reasons dominate? Where do mapping or unit decisions require attention?

**Key Metrics and Visualizations:** KPI cards, a donut chart, stacked bars and status bar charts present eligible and ineligible observations, product-mapping outcomes, conversion results, manual-review counts and eligibility by market. Measures: `Total Observations`, `Eligible Observations`, `Ineligible Observations`, `Price Eligibility Rate`, `Manual Review Observations` and `Manual Review Rate`.

**Interactions and Filtering:** use market, product and date context to inspect the corresponding quality counts and status breakdowns. Counts are summed from the quality mart rather than inferred from the number of aggregated rows.

Manual review can overlap the ineligible population. Accepted observations with unresolved price bases remain visible here even though they are excluded from the price fact.

## Report Navigation and Interaction

A side navigation panel links the four pages through Power BI buttons and SVG icons. Page-specific filters support coverage, comparison, historical exploration and quality analysis without forcing the same time range on every page. Dynamic measures, unit labels and chart titles respond to the current context.

## Key Business Insights

The report can reveal differences in product coverage, the relative position of a market’s average price, periods with changing published prices and the contribution of mapping or conversion outcomes to analytical eligibility.

Interpret results within the selected product, unit, period and markets, following the [business assumptions](../business-logic.md#business-assumptions-and-interpretation). Published price gaps do not represent achieved procurement savings.

[Return to the project overview](../../README.md)
