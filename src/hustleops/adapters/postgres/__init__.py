"""PostgreSQL: the store of the postings and of the runs (ADR-0005).

The package speaks to it through psycopg, in plain SQL (ADR-0022). No other module
imports the driver: no object and no error of psycopg leaves this folder.
"""
