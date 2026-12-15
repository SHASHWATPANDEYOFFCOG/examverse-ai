#!/bin/sh
# Runs once, on first start of an empty data volume (postgres image entrypoint). Local development only.
# Creates the migration owner, the login users and the database. Group roles and grants come from migrations and
# `python -m examverse_api.ops.grants` (migrate job), not from here.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v owner_pw="$EXAMVERSE_DB_OWNER_PASSWORD" -v app_pw="$EXAMVERSE_DB_APP_PASSWORD" -v exam_pw="$EXAMVERSE_DB_EXAM_PASSWORD" \
  -v public_pw="$EXAMVERSE_DB_PUBLIC_PASSWORD" <<'SQL'
CREATE ROLE examverse_owner LOGIN CREATEROLE PASSWORD :'owner_pw';
CREATE ROLE examverse_app LOGIN PASSWORD :'app_pw';
CREATE ROLE examverse_exam LOGIN PASSWORD :'exam_pw';
CREATE ROLE examverse_public LOGIN PASSWORD :'public_pw';
CREATE DATABASE examverse OWNER examverse_owner;
REVOKE ALL ON DATABASE examverse FROM PUBLIC;
GRANT CONNECT ON DATABASE examverse TO examverse_app, examverse_exam, examverse_public;
SQL
