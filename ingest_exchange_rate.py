
"""
NaijaStores Currency Ingestion Script

WHAT THIS SCRIPT DOES:
1. Fetches the latest USD exchange rates from a free API.
2. Extracts the NGN exchange rate.
3. Captures the API's last update timestamp.
4. Saves the rate and timestamp into PostgreSQL.
5. Builds a historical exchange-rate dataset over time.

API:
https://open.er-api.com/v6/latest/USD

Run:
python ingest_exchange_rate.py

Optional:
python ingest_exchange_rate.py --base EUR --quote NGN
"""

import argparse
import sys
import os
from datetime import datetime, timezone

import requests
import psycopg2
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


# --------------------------------------------------
# 1. API CONFIGURATION
# --------------------------------------------------

API_URL = "https://open.er-api.com/v6/latest/{base}"


# --------------------------------------------------
# 2. POSTGRESQL TABLE
# --------------------------------------------------

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS exchange_rates (
    id SERIAL PRIMARY KEY,
    base_currency VARCHAR(3) NOT NULL,
    quote_currency VARCHAR(3) NOT NULL,
    rate NUMERIC(14, 6) NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source VARCHAR(60) NOT NULL DEFAULT 'ExchangeRate-API'
);
"""


# --------------------------------------------------
# 3. INSERT QUERY
# --------------------------------------------------

INSERT_SQL = """
INSERT INTO exchange_rates (
    base_currency,
    quote_currency,
    rate,
    fetched_at,
    source
)
VALUES (%s, %s, %s, %s, %s);
"""


# --------------------------------------------------
# 4. FETCH EXCHANGE RATE
# --------------------------------------------------

def fetch_rate(base: str, quote: str) -> dict:
    """
    Fetch exchange rates from ExchangeRate-API.

    The API returns multiple currencies.
    We extract only the currency we need.
    """

    base = base.upper()
    quote = quote.upper()

    url = API_URL.format(base=base)

    response = requests.get(
        url,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    # Check whether the API request succeeded
    if data.get("result") != "success":
        raise ValueError(
            f"API returned an error: {data}"
        )

    # Extract the requested exchange rate
    rates = data.get("rates", {})

    if quote not in rates:
        raise ValueError(
            f"Currency {quote} was not found in the API response."
        )

    rate = rates[quote]

    # Get the timestamp of the API's last update
    timestamp = data.get("time_last_update_unix")

    if timestamp:
        fetched_at = datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        )
    else:
        fetched_at = datetime.now(timezone.utc)

    return {
        "base": base,
        "quote": quote,
        "rate": rate,
        "fetched_at": fetched_at,
        "source": "ExchangeRate-API"
    }


# --------------------------------------------------
# 5. LOAD DATA INTO POSTGRESQL
# --------------------------------------------------

def load_to_postgres(
    dsn: str,
    base: str,
    quote: str,
    rate: float,
    fetched_at: datetime
):
    """
    Create the exchange_rates table if necessary
    and insert the exchange rate.
    """

    with psycopg2.connect(dsn) as conn:

        with conn.cursor() as cur:

            # Create table if it doesn't exist
            cur.execute(CREATE_TABLE_SQL)

            # Insert exchange rate
            cur.execute(
                INSERT_SQL,
                (
                    base,
                    quote,
                    rate,
                    fetched_at,
                    "ExchangeRate-API"
                )
            )


# --------------------------------------------------
# 6. MAIN PROGRAM
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="NaijaStores Currency Ingestion"
    )

    parser.add_argument(
        "--base",
        default="USD",
        help="Base currency (default: USD)"
    )

    parser.add_argument(
        "--quote",
        default="NGN",
        help="Target currency (default: NGN)"
    )

    parser.add_argument(
        "--dsn",
        default=os.getenv("POSTGRES_DSN"),
        help="PostgreSQL connection string"
    )

    args = parser.parse_args()

    if not args.dsn:
        print(
            "ERROR: PostgreSQL connection string not configured.",
            file=sys.stderr
        )
        print(
            'Set it using: $env:POSTGRES_DSN = "your_connection_string"',
            file=sys.stderr
        )
        sys.exit(1)

    print(
        f"Fetching {args.base.upper()} --> {args.quote.upper()} rate..."
    )

    # Fetch exchange rate
    try:

        result = fetch_rate(
            args.base,
            args.quote
        )

    except Exception as e:

        print(
            f"ERROR: Could not fetch exchange rate: {e}",
            file=sys.stderr
        )

        sys.exit(1)

    rate = result["rate"]
    fetched_at = result["fetched_at"]

    print()
    print("EXCHANGE RATE DETAILS")
    print("---------------------")
    print(f"Base currency: {result['base']}")
    print(f"Quote currency: {result['quote']}")
    print(f"Exchange rate: {rate}")
    print(f"Last API update: {fetched_at}")
    print()

    # Load into PostgreSQL
    try:

        load_to_postgres(
            args.dsn,
            result["base"],
            result["quote"],
            rate,
            fetched_at
        )

    except Exception as e:

        print(
            f"ERROR: Could not load into PostgreSQL: {e}",
            file=sys.stderr
        )

        sys.exit(1)

    print("SUCCESS: Exchange rate loaded into PostgreSQL.")
    print("Table: exchange_rates")


# --------------------------------------------------
# 7. SCRIPT ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    main()
