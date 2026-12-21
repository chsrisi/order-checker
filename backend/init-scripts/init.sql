-- Runs once, on the first start of an empty data volume (docker-entrypoint-initdb.d): psql as
-- the superuser, connected to $POSTGRES_DB, with ON_ERROR_STOP=1.
-- It only creates the application role. Schemas and tables belong to Alembic
-- (`alembic upgrade head`). A database that exists never runs this again: change a live server
-- with a migration, or by hand.

\set app_password `cat /run/secrets/app_password 2>/dev/null`

SELECT :'app_password' = '' AS app_password_missing \gset
\if :app_password_missing
DO $$ BEGIN
    RAISE EXCEPTION 'The app_password secret (/run/secrets/app_password) is missing or empty.';
END $$;
\endif

SELECT format('CREATE ROLE bh_backend LOGIN PASSWORD %L', :'app_password') \gexec
\unset app_password

-- CONNECT to use the database, CREATE so that migrations can create their schemas.
SELECT format('GRANT CONNECT, CREATE ON DATABASE %I TO bh_backend', current_database()) \gexec
