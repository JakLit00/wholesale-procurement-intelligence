import logging

import pendulum
from airflow.sdk import dag, task

logger = logging.getLogger(__name__)


@dag(
    dag_id="infrastructure_smoke_test",
    description="Verify local Airflow task execution and XCom communication.",
    start_date=pendulum.datetime(2026, 12, 1, tz="Europe/Warsaw"),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["infrastructure", "smoke-test"],
)
def infrastructure_smoke_test():

    @task
    def extract() -> list[int]:
        prices = [10, 15, 20]
        logger.info("Extracted prices: %s", prices)
        return prices

    @task
    def transform(prices: list[int]) -> float:
        average_price = sum(prices) / len(prices)
        logger.info("Average price: %.2f PLN", average_price)
        return average_price

    @task
    def validate(average_price: float) -> None:
        if average_price != 15.0:
            raise ValueError("Unexpected average price.")

        logger.info("Validation passed.")

    prices = extract()
    average_price = transform(prices)
    validate(average_price)


infrastructure_smoke_test()