import snowflake.connector


def create_snowflake_connection(account: str):
    if not account.strip():
        raise ValueError("Snowflake account identifier is required.")

    connection = snowflake.connector.connect(
        account=account.strip(),
        user="WHOLESALE_PIPELINE_SERVICE",
        authenticator="WORKLOAD_IDENTITY",
        workload_identity_provider="AWS",
        role="WHOLESALE_LOADER",
        warehouse="WHOLESALE_WH",
        database="WHOLESALE_PROCUREMENT",
        schema="LANDING",
        paramstyle="qmark",
        autocommit=True,
        login_timeout=60,
    )

    try:
        with connection.cursor() as cursor:
            cursor.execute("USE SECONDARY ROLES NONE")
    except Exception:
        connection.close()
        raise

    return connection