import decimal
import json
import os
import sys
from datetime import date, datetime

from databricks import sql

def serialize(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    return value

def main():
    catalog = os.environ["DATABRICKS_CATALOG"]
    hostname = os.environ["DATABRICKS_SERVER_HOSTNAME"].removeprefix("https://").rstrip("/")
    http_path = os.environ["DATABRICKS_HTTP_PATH"]
    token = os.environ["DATABRICKS_TOKEN"]

    J = f"`{catalog}`.jolpica"
    M = f"`{catalog}`.jmr_lab"
    R = f"`{catalog}`.resources"

    ROW_COUNT_UNION = " UNION ALL ".join(
        f"SELECT '{t}' AS table_name, COUNT(*) AS row_count FROM {J}.{t}"
        for t in [
            "base_team", "championship_adjustment", "championship_system", "circuit",
            "driver", "driver_championship", "lap", "penalty", "pit_stop",
            "points_system", "`round`", "roundentry", "season", "`session`",
            "session_entry", "team", "team_championship", "team_driver",
        ]
    )

    ITEMS = [
        # -- Report §Tables: the table catalogue -----------------------------
        {"section": "The 18 source tables", "key": "table_inventory",
         "title": "Table inventory",
         "sql": f"""
            SELECT table_name, table_type
            FROM `{catalog}`.information_schema.tables
            WHERE table_schema = 'jolpica'
              AND substring(table_name, 1, 1) <> '_'
            ORDER BY table_name"""},

        {"section": "The 18 source tables", "key": "row_counts",
         "title": "Row counts by table",
         "sql": f"SELECT * FROM ({ROW_COUNT_UNION}) t ORDER BY row_count DESC"},

        # -- Report §Quick analysis → "A first look at the raw tables" ------
        {"section": "The raw export", "key": "season_sample",
         "title": "Season sample",
         "sql": f"SELECT * FROM {J}.season ORDER BY year LIMIT 10"},

        {"section": "The raw export", "key": "pit_stop_sample",
         "title": "Pit stop sample",
         "sql": f"""
            SELECT id, session_entry_id, lap_id, number, duration,
                   local_timestamp, api_id
            FROM {J}.pit_stop LIMIT 25"""},

        {"section": "The raw export", "key": "session_entry_sample",
         "title": "Session entry sample",
         "sql": f"""
            SELECT id, session_id, grid, position, points, laps_completed,
                   fastest_lap_rank, status, is_classified,
                   is_eligible_for_points, detail, api_id
            FROM {J}.session_entry LIMIT 25"""},

        # -- Report §Winner uniqueness + §Shared drives + §Multi-car entries -
        {"section": "Winners & car sharing", "key": "multiple_first_place",
         "title": "Multiple first-place rows",
         "sql": f"""
            SELECT s.id AS session_id, sn.year, r.name AS grand_prix,
                   COUNT(*) AS first_place_rows
            FROM {J}.session_entry AS se
            JOIN {J}.`session` AS s ON se.session_id = s.id
            JOIN {J}.`round` AS r ON s.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            WHERE TRY_CAST(TRIM(CAST(se.position AS STRING)) AS INT) = 1
            GROUP BY s.id, s.type, sn.year, r.name
            HAVING COUNT(*) > 1
            ORDER BY sn.year, grand_prix"""},

        {"section": "Winners & car sharing", "key": "constructors_over_ten",
         "title": "Constructors with more than ten cars",
         "sql": f"""
            SELECT CONCAT(sn.year, ' ', r.name, ' — ', t.name) AS entry,
                   sn.year, r.name AS grand_prix, t.name AS constructor,
                   COUNT(DISTINCT re.car_number) AS cars
            FROM {J}.roundentry AS re
            JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
            JOIN {J}.team AS t ON td.team_id = t.id
            JOIN {J}.`round` AS r ON re.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            GROUP BY sn.year, r.name, t.name
            HAVING COUNT(DISTINCT re.car_number) > 10
            ORDER BY cars DESC, sn.year, grand_prix, constructor"""},

        {"section": "Winners & car sharing", "key": "constructors_over_two",
         "title": "Constructors with more than 2 cars",
         "sql": f"""
            WITH team_race AS (
              SELECT sn.year, r.name AS grand_prix, r.number AS round_number,
                     ci.name AS circuit, t.id AS team_id, t.name AS constructor,
                     lc.country AS nationality,
                     COUNT(DISTINCT re.car_number) AS cars
              FROM {J}.roundentry AS re
              JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
              JOIN {J}.team AS t ON td.team_id = t.id
              JOIN {J}.`round` AS r ON re.round_id = r.id
              JOIN {J}.season AS sn ON r.season_id = sn.id
              JOIN {J}.circuit AS ci ON ci.id = r.circuit_id
              LEFT JOIN {M}.season_team AS st ON st.team_id = t.id AND st.season_id = r.season_id
              LEFT JOIN {R}.countries_lookup AS lc ON lc.country_code = st.country_code
              JOIN {J}.session_entry AS se ON se.round_entry_id = re.id
              JOIN {J}.`session` AS s ON se.session_id = s.id AND s.type = 'R'
              GROUP BY sn.year, r.name, r.number, ci.name, t.id, t.name,
                       st.country_code, lc.country
            ),
            ranked AS (
              SELECT year, grand_prix, round_number, circuit, constructor, nationality, cars,
                     ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY cars DESC, year, round_number) AS rn
              FROM team_race
            )
            SELECT year, grand_prix, round_number, circuit, constructor, nationality, cars
            FROM ranked
            WHERE cars > 2 AND rn = 1
            ORDER BY year, grand_prix, cars DESC"""},

        {"section": "Winners & car sharing", "key": "avg_cars_per_season",
         "title": "Average cars per team by season",
         "sql": f"""
            SELECT sn.year, ROUND(AVG(cars_per_team), 2) AS avg_cars
            FROM (
              SELECT r.season_id, re.round_id, td.team_id,
                     COUNT(DISTINCT re.car_number) AS cars_per_team
              FROM {J}.roundentry AS re
              JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
              JOIN {J}.`round` AS r ON re.round_id = r.id
              JOIN {J}.session_entry AS se ON se.round_entry_id = re.id
              JOIN {J}.`session` AS s ON se.session_id = s.id AND s.type = 'R'
              GROUP BY r.season_id, re.round_id, td.team_id
            ) x
            JOIN {J}.season AS sn ON x.season_id = sn.id
            GROUP BY sn.year
            ORDER BY sn.year"""},

        # -- Report §Fractional points → §Fine fractions → §Ineligible →
        #    §Unclassified ---------------------------------------------------
        {"section": "Points quirks", "key": "fractional_points",
         "title": "Fractional points distribution",
         "sql": f"""
            SELECT ROUND(points - FLOOR(points), 2) AS fractional_part,
                   COUNT(*) AS row_count
            FROM {J}.session_entry
            WHERE points IS NOT NULL AND ABS(points - FLOOR(points)) > 0.000001
            GROUP BY ROUND(points - FLOOR(points), 2)
            ORDER BY row_count DESC"""},

        {"section": "Points quirks", "key": "fine_fraction_points",
         "title": "Fine fractional points detail",
         "sql": f"""
            SELECT sn.year, r.name AS grand_prix, d.forename, d.surname,
                   t.name AS team, se.position, se.points, se.fastest_lap_rank, se.detail
            FROM {J}.session_entry AS se
            JOIN {J}.`session` AS s ON se.session_id = s.id
            JOIN {J}.`round` AS r ON s.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            LEFT JOIN {J}.roundentry AS re ON se.round_entry_id = re.id
            LEFT JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
            LEFT JOIN {J}.driver AS d ON td.driver_id = d.id
            LEFT JOIN {J}.team AS t ON td.team_id = t.id
            WHERE ABS(se.points - FLOOR(se.points)) > 0.000001
              AND ABS((se.points - FLOOR(se.points)) - 0.5) > 0.000001
            ORDER BY sn.year, grand_prix, se.position"""},

        {"section": "Points quirks", "key": "positive_points_ineligible",
         "title": "Positive points, ineligible flag",
         "sql": f"""
            SELECT sn.year, r.name AS grand_prix, d.forename, d.surname,
                   t.name AS team, se.position, se.points,
                   se.is_eligible_for_points, se.detail, se.laps_completed
            FROM {J}.session_entry AS se
            JOIN {J}.`session` AS s ON se.session_id = s.id
            JOIN {J}.`round` AS r ON s.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            LEFT JOIN {J}.roundentry AS re ON se.round_entry_id = re.id
            LEFT JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
            LEFT JOIN {J}.driver AS d ON td.driver_id = d.id
            LEFT JOIN {J}.team AS t ON td.team_id = t.id
            WHERE se.points > 0
              AND LOWER(CAST(se.is_eligible_for_points AS STRING)) IN ('false', 'f', '0')
            ORDER BY sn.year, grand_prix"""},

        {"section": "Points quirks", "key": "ferrari_monaco_1956",
         "title": "Ferrari results — Monaco GP 1956",
         "sql": f"""
            SELECT se.position, re.car_number,
                   CONCAT(d.forename, ' ', d.surname) AS driver_name,
                   se.grid, se.laps_completed, se.points, se.time, se.status, se.detail
            FROM {J}.season AS sn
            JOIN {J}.`round` AS r ON r.season_id = sn.id
            JOIN {J}.`session` AS s ON s.round_id = r.id
            JOIN {J}.session_entry AS se ON se.session_id = s.id
            JOIN {J}.roundentry AS re ON se.round_entry_id = re.id
            JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
            JOIN {J}.team AS t ON td.team_id = t.id
            JOIN {J}.driver AS d ON td.driver_id = d.id
            WHERE sn.year = 1956 AND r.name ILIKE '%monaco%' AND s.type = 'R'
              AND t.name ILIKE '%ferrari%'
            ORDER BY se.position NULLS LAST, re.car_number"""},

        {"section": "Points quirks", "key": "unclassified_positive_points",
         "title": "Unclassified with positive points",
         "sql": f"""
            SELECT sn.year, r.name AS grand_prix, d.forename, d.surname,
                   t.name AS team, se.position, se.points, se.is_classified,
                   se.fastest_lap_rank, se.detail
            FROM {J}.session_entry AS se
            JOIN {J}.`session` AS s ON se.session_id = s.id
            JOIN {J}.`round` AS r ON s.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            LEFT JOIN {J}.roundentry AS re ON se.round_entry_id = re.id
            LEFT JOIN {J}.team_driver AS td ON re.team_driver_id = td.id
            LEFT JOIN {J}.driver AS d ON td.driver_id = d.id
            LEFT JOIN {J}.team AS t ON td.team_id = t.id
            WHERE se.points > 0
              AND LOWER(CAST(se.is_classified AS STRING)) IN ('false', 'f', '0')
            ORDER BY sn.year, grand_prix"""},

        # -- Report §The absent fastest lap ---------------------------------
        {"section": "The absent fastest lap", "key": "fastest_lap_coverage",
         "title": "Fastest-lap coverage by season",
         "sql": f"""
            SELECT sn.year, COUNT(*) AS result_rows,
                   COUNT(se.fastest_lap_rank) AS rows_with_fastest_lap_rank,
                   ROUND(100.0 * COUNT(se.fastest_lap_rank) / COUNT(*), 1) AS coverage_pct
            FROM {J}.session_entry AS se
            JOIN {J}.`session` AS s ON se.session_id = s.id
            JOIN {J}.`round` AS r ON s.round_id = r.id
            JOIN {J}.season AS sn ON r.season_id = sn.id
            WHERE s.type = 'R'
            GROUP BY sn.year
            ORDER BY sn.year"""},

        # -- Report §Country or nationality ---------------------------------
        {"section": "Nationality", "key": "raw_team_nationality",
         "title": "Raw team nationality example",
         "sql": f"""
            SELECT id, name, nationality
            FROM {J}.team
            WHERE LOWER(name) LIKE '%alfa romeo%' OR LOWER(name) LIKE '%renault%'
            ORDER BY name"""},

        {"section": "Nationality", "key": "gachot_raw",
         "title": "Gachot — raw nationality",
         "sql": f"""
            SELECT d.id AS driver_id, d.forename, d.surname, d.nationality, d.country_code
            FROM {J}.driver AS d
            WHERE UPPER(d.surname) = 'GACHOT'"""},

        # -- Report §Transformation: corrections & enrichment ---------------
        {"section": "Corrections & enrichments", "key": "driver_nationality_corrections",
         "title": "Driver nationality corrections",
         "sql": f"""
            SELECT c.driver_id, d.forename || ' ' || d.surname AS driver,
                   c.season_id_start, s1.year AS start_year,
                   c.season_id_end, s2.year AS end_year,
                   c.country_code, co.country AS nationality
            FROM {R}.driver_nationality_corrections AS c
            JOIN {J}.driver AS d ON d.id = c.driver_id
            JOIN {J}.season AS s1 ON s1.id = c.season_id_start
            JOIN {J}.season AS s2 ON s2.id = c.season_id_end
            LEFT JOIN {R}.countries_lookup AS co ON co.country_code = c.country_code
            ORDER BY d.surname"""},

        {"section": "Corrections & enrichments", "key": "team_nationality_corrections",
         "title": "Team nationality corrections",
         "sql": f"""
            SELECT c.team_id, t.name, c.season_id_start, s1.year AS start_year,
                   c.season_id_end, s2.year AS end_year,
                   c.country_code, co.country AS nationality, c.name AS corrected_name
            FROM {R}.team_nationality_corrections AS c
            JOIN {J}.team AS t ON t.id = c.team_id
            JOIN {J}.season AS s1 ON s1.id = c.season_id_start
            JOIN {J}.season AS s2 ON s2.id = c.season_id_end
            LEFT JOIN {R}.countries_lookup AS co ON co.country_code = c.country_code
            ORDER BY s1.year"""},

        {"section": "Corrections & enrichments", "key": "alfa_romeo_1950s",
         "title": "Alfa Romeo 1950s — corrected nationality",
         "sql": f"""
            SELECT t.id AS team_id, t.name, s.year, jt.nationality AS raw_nationality,
                   tc.country_code AS corrected_country_code, co.country AS corrected_nationality
            FROM {M}.team AS t
            JOIN {J}.team AS jt ON jt.id = t.id
            JOIN {R}.team_nationality_corrections AS tc ON tc.team_id = t.id
            JOIN {J}.season AS s ON s.id BETWEEN tc.season_id_start AND tc.season_id_end
            LEFT JOIN {R}.countries_lookup AS co ON co.country_code = tc.country_code
            WHERE t.id = 1 AND s.year BETWEEN 1950 AND 1959
            ORDER BY s.year"""},

        {"section": "Corrections & enrichments", "key": "gachot_corrected",
         "title": "Gachot — corrected nationality",
         "sql": f"""
            SELECT d.id AS driver_id, d.forename || ' ' || d.surname AS driver, s.year,
                   d.nationality AS initial_nationality,
                   c.country_code AS corrected_country_code, co.country AS corrected_nationality
            FROM {J}.driver AS d
            JOIN {R}.driver_nationality_corrections AS c ON c.driver_id = d.id
            JOIN {J}.season AS s ON s.id BETWEEN c.season_id_start AND c.season_id_end
            LEFT JOIN {R}.countries_lookup AS co ON co.country_code = c.country_code
            WHERE UPPER(d.surname) = 'GACHOT'
            ORDER BY s.year"""},

        {"section": "Corrections & enrichments", "key": "fastest_laps_transformed",
         "title": "Fastest laps by season (transformed)",
         "sql": f"""
            SELECT s.year, COUNT(*) AS fastest_laps_identified
            FROM {M}.roundentry AS re
            JOIN {M}.round AS r ON re.round_id = r.id
            JOIN {M}.season AS s ON r.season_id = s.id
            WHERE re.is_fastest_lap
            GROUP BY s.year
            ORDER BY s.year"""},

        # -- Report §Convenience views --------------------------------------
        {"section": "The analytical schema", "key": "result_summary_1950",
         "title": "Result summary sample (1950)",
         "sql": f"""
            SELECT year, round, circuit, driverName, constructorName,
                   positionOrder, points, driverAge, status
            FROM {M}.f1_result_summary
            WHERE year = 1950
            ORDER BY round, positionOrder
            LIMIT 20"""},

        {"section": "The analytical schema", "key": "driver_summary",
         "title": "Driver summary sample",
         "sql": f"""
            SELECT driverCountry, driverName, titles, title_first, title_last,
                   wins, races, seasons, points, career_start, career_end
            FROM {M}.f1_driver_summary
            ORDER BY titles DESC, wins DESC
            LIMIT 15"""},

        {"section": "The analytical schema", "key": "season_summary_1950",
         "title": "Season summary sample (1950)",
         "sql": f"""
            SELECT season, driverName, driverCountry, driverAge, constructorName,
                   constructorCountry, total_points, wins, podiums,
                   max_cumul_points, position
            FROM {M}.f1_season_summary
            WHERE season = 1950
            ORDER BY position
            LIMIT 20"""},
    ]

    os.makedirs("site/data", exist_ok=True)

    with sql.connect(server_hostname=hostname, http_path=http_path, access_token=token) as conn:
        def fetch_all(sql_text):
            with conn.cursor() as cur:
                cur.execute(sql_text)
                cols = [d[0] for d in cur.description]
                return [dict(zip(cols, (serialize(v) for v in row))) for row in cur.fetchall()]

        # --- KPI header ---
        totals = fetch_all(
            f"SELECT SUM(row_count) AS total_rows, COUNT(*) AS n_tables FROM ({ROW_COUNT_UNION}) t"
        )[0]
        seasons = fetch_all(
            f"SELECT MIN(year) AS first_season, MAX(year) AS latest_season, "
            f"COUNT(*) AS season_rows FROM {J}.season"
        )[0]
        gps = fetch_all(f"SELECT COUNT(*) AS gp_count FROM {J}.`round`")[0]

        meta = {
            "snapshot": date.today().isoformat(),
            "kpis": [
                {"value": f"{totals['total_rows']:,}", "caption": "Total rows · 18 source tables"},
                {"value": str(totals["n_tables"]), "caption": "Tables in the Jolpica export"},
                {"value": f"{seasons['first_season']}–{seasons['latest_season']}",
                 "caption": f"{seasons['season_rows']} seasons of championship history"},
                {"value": f"{gps['gp_count']:,}", "caption": "Grands Prix held since 1950"},
            ],
            "sections": [],
        }

        # --- Dashboard queries ---
        for item in ITEMS:
            rows = fetch_all(item["sql"])
            out_path = f"site/data/{item['key']}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(rows, f, separators=(",", ":"))
            print(f"{item['key']}: {len(rows)} rows -> {out_path} ({os.path.getsize(out_path)} bytes)")

            if not meta["sections"] or meta["sections"][-1]["name"] != item["section"]:
                meta["sections"].append({"name": item["section"], "items": []})
            meta["sections"][-1]["items"].append(
                {"key": item["key"], "title": item["title"]}
            )

    with open("site/data/_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f)
    print(f"Wrote site/data/_meta.json with {len(ITEMS)} datasets in {len(meta['sections'])} sections")

if __name__ == "__main__":
    main()
