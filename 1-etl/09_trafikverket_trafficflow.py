#!/usr/bin/env python3
"""
Fetch Trafikverket TrafficFlow data for Västra Götaland (county 14)
for a given time period and save it to CSV and/or PostgreSQL.

Usage examples:
    export TRAFIKVERKET_API_KEY="your-key"

    # CSV only (default if --pg is not used)
    python fetch_trafficflow_vg.py --start 2026-10-25 --end 2026-10-26

    # PostgreSQL only
    export PG_DSN="postgresql://user:password@localhost:5432/mydb"
    python fetch_trafficflow_vg.py --start 2026-10-25 --end 2026-10-26 --pg

    # Both
    python fetch_trafficflow_vg.py --start "2026-10-25 06:00" --end "2026-10-25 10:00" \
        --out rush.csv --pg --pg-table trafikverket_flow

Naive timestamps are interpreted as Swedish local time (Europe/Stockholm).
Get a free API key at https://data.trafikverket.se (or via Trafiklab).

PostgreSQL output requires:  pip install psycopg2-binary
Re-running over the same period is safe: rows are upserted on
(site_id, measurement_time, measurement_side, specific_lane, vehicle_type).

If the API answers HTTP 400, the script prints the API's own error message.
Use --debug to also print the XML request that was sent.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

API_URL = "https://api.trafikinfo.trafikverket.se/v2/data.json"
OBJECT_TYPE = "TrafficFlow"
DEFAULT_SCHEMA_VERSION = "1.4"   # TrafficFlow schema version; override with --schema-version
COUNTY_NO = 14                   # Västra Götaland
LOCAL_TZ = ZoneInfo("Europe/Stockholm")

# Field names as defined in the TrafficFlow v1.4 schema
# "{COUNTY}" is replaced by whichever county field name the API accepts.
FIELDS = [
    "SiteId", "MeasurementTime", "MeasurementSide", "SpecificLane",
    "VehicleType", "VehicleFlowRate", "AverageVehicleSpeed",
    "MeasurementOrCalculationPeriod", "{COUNTY}", "RegionId",
    "ModifiedTime", "Deleted", "Geometry.WGS84",
]
# Name of the county field is not certain across schema versions; try in order.
COUNTY_FIELD_CANDIDATES = ["CountyNo", "Counties"]
# Column names used in CSV output / internally
CSV_FIELDS = [f if f != "{COUNTY}" else "Counties" for f in FIELDS]


class ApiError(Exception):
    """Non-retryable error returned by the Trafikverket API."""


# ----------------------------------------------------------------------------
# Trafikverket API
# ----------------------------------------------------------------------------

def parse_dt(value: str) -> datetime:
    """Parse an ISO-like date/time string into an aware datetime (UTC)."""
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LOCAL_TZ)
    return dt.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class QueryConfig:
    """Mutable query settings that adapt when the API rejects an attribute."""

    def __init__(self, schema_version):
        self.schema_version = schema_version
        self.county_idx = 0
        self.fields = list(FIELDS)

    @property
    def county_field(self):
        return COUNTY_FIELD_CANDIDATES[self.county_idx]

    def include_names(self):
        return [self.county_field if f == "{COUNTY}" else f for f in self.fields]

    def handle_invalid(self, attr):
        """React to 'Invalid query attribute TrafficFlow.<attr>'. True if adapted."""
        if attr == self.county_field:
            if self.county_idx + 1 < len(COUNTY_FIELD_CANDIDATES):
                self.county_idx += 1
                print(f"  API rejected '{attr}'; trying '{self.county_field}' instead",
                      file=sys.stderr)
                return True
            return False
        if attr in self.include_names():
            self.fields = [f for f in self.fields if f != attr]
            print(f"  API rejected field '{attr}'; dropping it from the request",
                  file=sys.stderr)
            return True
        return False


def build_query(api_key: str, start: datetime, end: datetime, cfg: QueryConfig) -> str:
    includes = "\n".join(f"    <INCLUDE>{f}</INCLUDE>" for f in cfg.include_names())
    return f"""<REQUEST>
  <LOGIN authenticationkey="{api_key}" />
  <QUERY objecttype="{OBJECT_TYPE}" schemaversion="{cfg.schema_version}" orderby="MeasurementTime">
    <FILTER>
      <AND>
        <EQ name="{cfg.county_field}" value="{COUNTY_NO}" />
        <GTE name="MeasurementTime" value="{iso(start)}" />
        <LT name="MeasurementTime" value="{iso(end)}" />
      </AND>
    </FILTER>
{includes}
  </QUERY>
</REQUEST>"""


_INVALID_ATTR_RE = re.compile(r"Invalid query attribute\s+%s\.([\w.]+)" % OBJECT_TYPE)


def fetch_chunk(api_key, start, end, cfg, retries=3, debug=False):
    headers = {"Content-Type": "text/xml"}
    adaptations = 0
    attempt = 0
    while True:
        xml = build_query(api_key, start, end, cfg)
        if debug:
            print(xml.replace(api_key, "***"), file=sys.stderr)
        try:
            r = requests.post(API_URL, data=xml.encode("utf-8"), headers=headers, timeout=120)
            if 400 <= r.status_code < 500:
                m = _INVALID_ATTR_RE.search(r.text)
                if m and adaptations < 10 and cfg.handle_invalid(m.group(1)):
                    adaptations += 1
                    continue
                raise ApiError(f"HTTP {r.status_code} from API:\n{r.text[:2000]}")
            r.raise_for_status()
            payload = r.json()["RESPONSE"]["RESULT"][0]
            if "ERROR" in payload:
                msg = json.dumps(payload["ERROR"], ensure_ascii=False)
                m = _INVALID_ATTR_RE.search(msg)
                if m and adaptations < 10 and cfg.handle_invalid(m.group(1)):
                    adaptations += 1
                    continue
                raise ApiError(f"API error: {msg}")
            return payload.get(OBJECT_TYPE, [])
        except ApiError:
            raise
        except (requests.RequestException, KeyError, ValueError) as exc:
            attempt += 1
            if attempt >= retries:
                raise
            wait = 2 ** attempt
            print(f"  retry {attempt}/{retries - 1} after error: {exc} (waiting {wait}s)",
                  file=sys.stderr)
            time.sleep(wait)


def flatten(rec: dict) -> dict:
    row = {}
    for k in CSV_FIELDS:
        if k == "Geometry.WGS84":
            row[k] = (rec.get("Geometry") or {}).get("WGS84")
        elif k == "Counties":
            row[k] = rec.get("CountyNo", rec.get("Counties"))
        else:
            row[k] = rec.get(k)
    return row


def csv_row(row: dict) -> dict:
    out = dict(row)
    if isinstance(out.get("Counties"), list):
        out["Counties"] = ";".join(str(c) for c in out["Counties"])
    return out

# ----------------------------------------------------------------------------
# PostgreSQL output
# ----------------------------------------------------------------------------

_POINT_RE = re.compile(r"POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)", re.I)


class PostgresWriter:
    COLUMNS = [
        "site_id", "measurement_time", "measurement_side", "specific_lane",
        "vehicle_type", "vehicle_flow_rate", "average_vehicle_speed",
        "measurement_period", "counties", "region_id",
        "modified_time", "deleted", "wgs84", "lon", "lat",
    ]
    KEY = ["site_id", "measurement_time", "measurement_side",
           "specific_lane", "vehicle_type"]

    def __init__(self, dsn: str, table: str, schema: str = "public"):
        try:
            import psycopg2
            from psycopg2 import sql
            from psycopg2.extras import execute_values
        except ImportError:
            sys.exit("PostgreSQL output needs psycopg2:  pip install psycopg2-binary")
        self._sql = sql
        self._execute_values = execute_values
        self.conn = psycopg2.connect(dsn)
        self.table = sql.Identifier(schema, table)
        self._create_table()

    def _create_table(self):
        sql = self._sql
        ddl = sql.SQL("""
            CREATE TABLE IF NOT EXISTS {t} (
                site_id                  BIGINT           NOT NULL,
                measurement_time         TIMESTAMPTZ      NOT NULL,
                measurement_side         TEXT             NOT NULL DEFAULT '',
                specific_lane            TEXT             NOT NULL DEFAULT '',
                vehicle_type             TEXT             NOT NULL DEFAULT '',
                vehicle_flow_rate        INTEGER,
                average_vehicle_speed    DOUBLE PRECISION,
                measurement_period       INTEGER,
                counties                 INTEGER[],
                region_id                INTEGER,
                modified_time            TIMESTAMPTZ,
                deleted                  BOOLEAN,
                wgs84                    TEXT,
                lon                      DOUBLE PRECISION,
                lat                      DOUBLE PRECISION,
                PRIMARY KEY (site_id, measurement_time, measurement_side,
                             specific_lane, vehicle_type)
            )""").format(t=self.table)
        with self.conn, self.conn.cursor() as cur:
            cur.execute(ddl)
            cur.execute(sql.SQL(
                "CREATE INDEX IF NOT EXISTS {i} ON {t} (measurement_time)").format(
                i=sql.Identifier(f"idx_{self.table.strings[-1]}_time"), t=self.table))

    @staticmethod
    def _to_tuple(row: dict):
        wgs = row.get("Geometry.WGS84")
        lon = lat = None
        if wgs:
            m = _POINT_RE.search(wgs)
            if m:
                lon, lat = float(m.group(1)), float(m.group(2))
        counties = row.get("Counties")
        if counties is not None and not isinstance(counties, list):
            counties = [counties]
        return (
            row.get("SiteId"),
            row.get("MeasurementTime"),
            row.get("MeasurementSide") or "",
            row.get("SpecificLane") or "",
            row.get("VehicleType") or "",
            row.get("VehicleFlowRate"),
            row.get("AverageVehicleSpeed"),
            row.get("MeasurementOrCalculationPeriod"),
            counties,
            row.get("RegionId"),
            row.get("ModifiedTime"),
            row.get("Deleted"),
            wgs, lon, lat,
        )

    def write(self, rows):
        # Deduplicate on the primary key (last one wins), otherwise a single
        # INSERT ... ON CONFLICT cannot touch the same row twice.
        unique = {}
        for r in rows:
            t = self._to_tuple(r)
            if t[0] is None or t[1] is None:
                continue
            unique[t[:5]] = t
        if not unique:
            return 0
        sql = self._sql
        updates = [c for c in self.COLUMNS if c not in self.KEY]
        stmt = sql.SQL(
            "INSERT INTO {t} ({cols}) VALUES %s "
            "ON CONFLICT ({key}) DO UPDATE SET {upd}"
        ).format(
            t=self.table,
            cols=sql.SQL(", ").join(map(sql.Identifier, self.COLUMNS)),
            key=sql.SQL(", ").join(map(sql.Identifier, self.KEY)),
            upd=sql.SQL(", ").join(
                sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in updates),
        )
        with self.conn, self.conn.cursor() as cur:   # commits per chunk
            self._execute_values(cur, stmt, list(unique.values()), page_size=5000)
        return len(unique)

    def close(self):
        self.conn.close()

# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", required=True, help="Start (inclusive), e.g. 2026-10-25 or '2026-10-25 06:00'")
    ap.add_argument("--end", required=True, help="End (exclusive)")
    ap.add_argument("--api-key", default=os.environ.get("TRAFIKVERKET_API_KEY"),
                    help="API key (or set TRAFIKVERKET_API_KEY)")
    ap.add_argument("--schema-version", default=DEFAULT_SCHEMA_VERSION,
                    help=f"TrafficFlow schema version (default {DEFAULT_SCHEMA_VERSION})")
    ap.add_argument("--chunk-minutes", type=int, default=60,
                    help="Split the period into windows of this size to stay under API row limits")
    ap.add_argument("--out", nargs="?", const="trafficflow_vg.csv", default=None,
                    help="Write CSV to this path (CSV is the default output when --pg is not used)")
    ap.add_argument("--pg", action="store_true", help="Also/only write to PostgreSQL")
    ap.add_argument("--pg-dsn", default=os.environ.get("PG_DSN"),
                    help="PostgreSQL DSN/URL (or set PG_DSN), "
                         "e.g. postgresql://user:pw@host:5432/db")
    ap.add_argument("--pg-table", default="trafficflow_vg", help="Target table name")
    ap.add_argument("--pg-schema", default="public", help="Target schema")
    ap.add_argument("--debug", action="store_true", help="Print the XML request sent to the API")
    args = ap.parse_args()

    if not args.api_key:
        sys.exit("Missing API key: use --api-key or set TRAFIKVERKET_API_KEY")

    use_pg = args.pg
    csv_path = args.out if args.out else (None if use_pg else "trafficflow_vg.csv")
    if use_pg and not args.pg_dsn:
        sys.exit("PostgreSQL output requested but no DSN: use --pg-dsn or set PG_DSN")

    start, end = parse_dt(args.start), parse_dt(args.end)
    if end <= start:
        sys.exit("--end must be after --start")

    # Fetch the first window before creating files/tables, so a bad request
    # fails fast without leaving empty outputs behind.
    step = timedelta(minutes=args.chunk_minutes)
    windows = []
    cur = start
    while cur < end:
        windows.append((cur, min(cur + step, end)))
        cur += step

    cfg = QueryConfig(args.schema_version)
    first_rows = None
    try:
        print(f"Fetching {iso(windows[0][0])} -> {iso(windows[0][1])} ...", file=sys.stderr)
        first_rows = [flatten(r) for r in fetch_chunk(
            args.api_key, *windows[0], cfg, debug=args.debug)]
    except ApiError as exc:
        sys.exit(f"\n{exc}\n\nTip: check --schema-version and your API key; use --debug to see the request.")

    pg = PostgresWriter(args.pg_dsn, args.pg_table, args.pg_schema) if use_pg else None
    fh = writer = None
    if csv_path:
        fh = open(csv_path, "w", newline="", encoding="utf-8")
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()

    total_fetched = total_pg = 0
    try:
        for i, (w_start, w_end) in enumerate(windows):
            if i == 0:
                rows = first_rows
            else:
                print(f"Fetching {iso(w_start)} -> {iso(w_end)} ...", file=sys.stderr)
                rows = [flatten(r) for r in fetch_chunk(
                    args.api_key, w_start, w_end, cfg, debug=args.debug)]
            if writer:
                writer.writerows(csv_row(r) for r in rows)
            if pg:
                total_pg += pg.write(rows)
            total_fetched += len(rows)
            print(f"  {len(rows)} records", file=sys.stderr)
    except ApiError as exc:
        sys.exit(f"\n{exc}")
    finally:
        if fh:
            fh.close()
        if pg:
            pg.close()

    msg = f"Done. {total_fetched} records fetched"
    if csv_path:
        msg += f", written to {csv_path}"
    if pg:
        msg += f", {total_pg} upserted into {args.pg_schema}.{args.pg_table}"
    print(msg, file=sys.stderr)


if __name__ == "__main__":
    main()
