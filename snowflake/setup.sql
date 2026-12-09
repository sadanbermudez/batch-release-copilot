-- B3a setup. Run once as ACCOUNTADMIN (python snowflake/run_sql.py snowflake/setup.sql --admin).
-- Everything after this script runs as BRC_ROLE, which owns only what it needs.

USE ROLE ACCOUNTADMIN;

-- 1. Cost guard first: 3 credits for the whole project, notify at 50 / 80, hard suspend at 100.
CREATE OR REPLACE RESOURCE MONITOR BRC_MONITOR
  WITH CREDIT_QUOTA = 3 FREQUENCY = MONTHLY START_TIMESTAMP = IMMEDIATELY
  TRIGGERS ON 50 PERCENT DO NOTIFY
           ON 80 PERCENT DO NOTIFY
           ON 100 PERCENT DO SUSPEND
           ON 110 PERCENT DO SUSPEND_IMMEDIATE;

-- 2. Dedicated warehouse: X-Small, suspends after 60 s, starts only when queried.
--    WAREHOUSE_TYPE = STANDARD is explicit on purpose: this trial account creates ADAPTIVE
--    warehouses by default, which ignore size and auto-suspend (see docs/b3-snowflake.md).
CREATE OR REPLACE WAREHOUSE BRC_WH
  WAREHOUSE_TYPE = STANDARD WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE
  RESOURCE_MONITOR = BRC_MONITOR
  COMMENT = 'Batch Release Copilot B3a';
ALTER WAREHOUSE BRC_WH SET RESOURCE_MONITOR = BRC_MONITOR;
ALTER WAREHOUSE COMPUTE_WH SET AUTO_SUSPEND = 60 WAREHOUSE_SIZE = XSMALL;

-- 3. Role, database, schemas.
CREATE ROLE IF NOT EXISTS BRC_ROLE;
CREATE DATABASE IF NOT EXISTS BRC;
CREATE SCHEMA IF NOT EXISTS BRC.RAW;
CREATE SCHEMA IF NOT EXISTS BRC.CURATED;
CREATE SCHEMA IF NOT EXISTS BRC.ML;

-- 4. Least privilege. BRC_ROLE gets: compute on BRC_WH only, and object creation per schema
--    by purpose. No ACCOUNTADMIN, no access to other databases, no account-level rights.
GRANT USAGE, OPERATE ON WAREHOUSE BRC_WH TO ROLE BRC_ROLE;
GRANT USAGE ON DATABASE BRC TO ROLE BRC_ROLE;
GRANT USAGE ON SCHEMA BRC.RAW TO ROLE BRC_ROLE;
GRANT USAGE ON SCHEMA BRC.CURATED TO ROLE BRC_ROLE;
GRANT USAGE ON SCHEMA BRC.ML TO ROLE BRC_ROLE;

-- RAW: landing zone. Tables and stages only.
GRANT CREATE TABLE, CREATE STAGE, CREATE FILE FORMAT ON SCHEMA BRC.RAW TO ROLE BRC_ROLE;
-- CURATED: modelled data and outputs. Tables, views, dynamic tables.
GRANT CREATE TABLE, CREATE VIEW, CREATE DYNAMIC TABLE ON SCHEMA BRC.CURATED TO ROLE BRC_ROLE;
-- ML: code and models. Procedures, functions, models, stages, Streamlit apps.
GRANT CREATE PROCEDURE, CREATE FUNCTION, CREATE STAGE, CREATE MODEL, CREATE STREAMLIT,
      CREATE TABLE ON SCHEMA BRC.ML TO ROLE BRC_ROLE;

-- Needed so BRC_ROLE can create dynamic tables on its own warehouse.
GRANT MONITOR ON WAREHOUSE BRC_WH TO ROLE BRC_ROLE;
-- Read-only access to ACCOUNT_USAGE views (cost report).
GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO ROLE BRC_ROLE;

-- Let the connecting user assume the role.
-- <<USER>> is replaced by run_sql.py with the quoted connecting user name.
GRANT ROLE BRC_ROLE TO USER <<USER>>;
