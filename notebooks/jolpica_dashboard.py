# Databricks notebook source
# DBTITLE 1,Jolpica Raw Data Dashboard
# Exported from Databricks workspace (Jupyter source format).
# Re-import via: Databricks workspace → Import → File, or
# databricks workspace import --format SOURCE --language PYTHON
# This file is not executed by the GitHub Actions pipeline.
# MAGIC %md
# MAGIC # Jolpica Dashboard
# MAGIC
# MAGIC Exploration and first-pass quality checks over the raw Jolpica F1 dataset in `workspace.jolpica`, plus a raw-to-transformed comparison against `workspace.jmr_lab.f1_result_summary`.

# COMMAND ----------

# DBTITLE 1,Data Snapshot
# Data snapshot note. The refresh date is derived from Delta table metadata
# (latest lastModified across all workspace.jolpica tables), so it updates automatically.
latest = None
for row in spark.sql(
    "SELECT table_name FROM workspace.information_schema.tables "
    "WHERE table_schema = 'jolpica'"
).collect():
    ts = spark.sql(
        f"DESCRIBE DETAIL workspace.jolpica.`{row.table_name}`"
    ).collect()[0]["lastModified"]
    if ts is not None and (latest is None or ts > latest):
        latest = ts
displayHTML(
    "<i>Data snapshot: Jolpica raw dump (<code>workspace.jolpica</code>) "
    f"· raw tables refreshed {latest:%d %b %Y}</i>"
)

# COMMAND ----------

# DBTITLE 1,KPIs Header
# MAGIC %md
# MAGIC ## KPIs
# MAGIC
# MAGIC Headline figures for the raw Jolpica dataset: total rows across the source tables, table count, season span, and Grands Prix held.

# COMMAND ----------

# DBTITLE 1,KPI Cards
q = """
SELECT
  SUM(cnt) AS total_rows,
  COUNT(*) AS n_tables
FROM (
  SELECT COUNT(*) AS cnt FROM workspace.jolpica.season
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.`round`
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.session
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.session_entry
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.lap
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.pit_stop
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.driver
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.team
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.team_driver
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.roundentry
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.driver_championship
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.team_championship
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.circuit
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.points_system
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.championship_system
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.championship_adjustment
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.base_team
  UNION ALL SELECT COUNT(*) FROM workspace.jolpica.penalty
) t
"""
kpi = spark.sql(q).first()
seasons = spark.sql("SELECT MIN(year), MAX(year), COUNT(*) FROM workspace.jolpica.season").first()
gps = spark.sql("SELECT COUNT(*) FROM workspace.jolpica.`round`").first()[0]

def card(number, caption):
    return f"""
    <div style="flex:1;background:#f1f3f5;border:1px solid #dee2e6;border-radius:0.5rem;
                padding:1rem 0.75rem;text-align:center;">
      <div style="font-size:1.9rem;font-weight:700;color:#15151e;line-height:1.1;">{number}</div>
      <div style="font-size:0.8rem;color:#6c757d;margin-top:0.35rem;">{caption}</div>
    </div>"""

displayHTML(f"""
<div style="display:flex;gap:12px;font-family:system-ui,sans-serif;">
  {card(f"{kpi['total_rows']:,}", "Total rows · 18 source tables")}
  {card(f"{kpi['n_tables']}", "Tables in the Jolpica export")}
  {card(f"{seasons[0]}–{seasons[1]}", f"{seasons[2]} seasons of championship history")}
  {card(f"{gps:,}", "Grands Prix held since 1950")}
</div>
""")

# COMMAND ----------

# DBTITLE 1,Section 1 Header
# MAGIC %md
# MAGIC ## Dataset overview
# MAGIC
# MAGIC The inventory of source tables, row counts per raw table, and the span of seasons.

# COMMAND ----------

# DBTITLE 1,Table Inventory
# MAGIC %sql
# MAGIC -- Table inventory — useful as a dashboard table. This lists the source tables and their recorded types, but does not calculate row counts.
# MAGIC SELECT table_name, table_type
# MAGIC FROM workspace.information_schema.tables
# MAGIC WHERE table_schema = 'jolpica'
# MAGIC   AND table_name NOT LIKE '\_%'
# MAGIC ORDER BY table_name;

# COMMAND ----------

# DBTITLE 1,Row Counts by Table
# MAGIC %sql
# MAGIC -- Row counts for the 18 raw tables — this is a UNION ALL so each table name appears as a row.
# MAGIC SELECT 'base_team' AS table_name, COUNT(*) AS row_count FROM workspace.jolpica.base_team
# MAGIC UNION ALL SELECT 'championship_adjustment', COUNT(*) FROM workspace.jolpica.championship_adjustment
# MAGIC UNION ALL SELECT 'championship_system', COUNT(*) FROM workspace.jolpica.championship_system
# MAGIC UNION ALL SELECT 'circuit', COUNT(*) FROM workspace.jolpica.circuit
# MAGIC UNION ALL SELECT 'driver', COUNT(*) FROM workspace.jolpica.driver
# MAGIC UNION ALL SELECT 'driver_championship', COUNT(*) FROM workspace.jolpica.driver_championship
# MAGIC UNION ALL SELECT 'lap', COUNT(*) FROM workspace.jolpica.lap
# MAGIC UNION ALL SELECT 'penalty', COUNT(*) FROM workspace.jolpica.penalty
# MAGIC UNION ALL SELECT 'pit_stop', COUNT(*) FROM workspace.jolpica.pit_stop
# MAGIC UNION ALL SELECT 'points_system', COUNT(*) FROM workspace.jolpica.points_system
# MAGIC UNION ALL SELECT 'round', COUNT(*) FROM workspace.jolpica.`round`
# MAGIC UNION ALL SELECT 'roundentry', COUNT(*) FROM workspace.jolpica.roundentry
# MAGIC UNION ALL SELECT 'season', COUNT(*) FROM workspace.jolpica.season
# MAGIC UNION ALL SELECT 'session', COUNT(*) FROM workspace.jolpica.`session`
# MAGIC UNION ALL SELECT 'session_entry', COUNT(*) FROM workspace.jolpica.session_entry
# MAGIC UNION ALL SELECT 'team', COUNT(*) FROM workspace.jolpica.team
# MAGIC UNION ALL SELECT 'team_championship', COUNT(*) FROM workspace.jolpica.team_championship
# MAGIC UNION ALL SELECT 'team_driver', COUNT(*) FROM workspace.jolpica.team_driver
# MAGIC ORDER BY row_count DESC;

# COMMAND ----------

# DBTITLE 1,Season Range
# MAGIC %sql
# MAGIC -- Season range and count
# MAGIC SELECT
# MAGIC   MIN(year) AS first_season,
# MAGIC   MAX(year) AS latest_season,
# MAGIC   COUNT(*) AS season_rows
# MAGIC FROM workspace.jolpica.season;

# COMMAND ----------

# DBTITLE 1,Section 2 Header
# MAGIC %md
# MAGIC ## The raw export
# MAGIC
# MAGIC Small samples of the source-shaped rows before transformation: seasons, session entries, and pit stops.

# COMMAND ----------

# DBTITLE 1,Season Sample
# MAGIC %sql
# MAGIC -- Compact season sample
# MAGIC SELECT *
# MAGIC FROM workspace.jolpica.season
# MAGIC ORDER BY year
# MAGIC LIMIT 10;

# COMMAND ----------

# DBTITLE 1,Session Entry Sample
# MAGIC %sql
# MAGIC -- Example result rows: raw session_entry fields
# MAGIC SELECT
# MAGIC   id,
# MAGIC   session_id,
# MAGIC   grid,
# MAGIC   position,
# MAGIC   points,
# MAGIC   laps_completed,
# MAGIC   fastest_lap_rank,
# MAGIC   status,
# MAGIC   is_classified,
# MAGIC   is_eligible_for_points,
# MAGIC   detail,
# MAGIC   api_id
# MAGIC FROM workspace.jolpica.session_entry
# MAGIC LIMIT 25;

# COMMAND ----------

# DBTITLE 1,Pit Stop Sample
# MAGIC %sql
# MAGIC -- Example pit-stop rows
# MAGIC SELECT
# MAGIC   id,
# MAGIC   session_entry_id,
# MAGIC   lap_id,
# MAGIC   number,
# MAGIC   duration,
# MAGIC   local_timestamp,
# MAGIC   api_id
# MAGIC FROM workspace.jolpica.pit_stop
# MAGIC LIMIT 25;

# COMMAND ----------

# DBTITLE 1,Section 3 Header
# MAGIC %md
# MAGIC ## Quality checks
# MAGIC
# MAGIC These queries are intended to surface cases for inspection, not automatically label records as errors.

# COMMAND ----------

# DBTITLE 1,Multiple First-Place Rows
# MAGIC %sql
# MAGIC -- Multiple first-place rows per race session. This finds sessions with more than one entry at position 1. Check that the sessions are race sessions before interpreting them as shared wins.
# MAGIC SELECT
# MAGIC   s.id AS session_id,
# MAGIC   sn.year,
# MAGIC   r.name AS grand_prix,
# MAGIC   COUNT(*) AS first_place_rows
# MAGIC FROM workspace.jolpica.session_entry AS se
# MAGIC JOIN workspace.jolpica.`session` AS s
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC WHERE TRY_CAST(TRIM(CAST(se.position AS STRING)) AS INT) = 1
# MAGIC GROUP BY s.id, s.type, sn.year, r.name
# MAGIC HAVING COUNT(*) > 1
# MAGIC ORDER BY sn.year, grand_prix;

# COMMAND ----------

# DBTITLE 1,Fractional Points Distribution
# MAGIC %sql
# MAGIC -- Fractional points distribution. This groups non-integer point values by their fractional part, rounded to two decimals.
# MAGIC SELECT
# MAGIC   ROUND(points - FLOOR(points), 2) AS fractional_part,
# MAGIC   COUNT(*) AS row_count
# MAGIC FROM workspace.jolpica.session_entry
# MAGIC WHERE points IS NOT NULL
# MAGIC   AND ABS(points - FLOOR(points)) > 0.000001
# MAGIC GROUP BY ROUND(points - FLOOR(points), 2)
# MAGIC ORDER BY row_count DESC;

# COMMAND ----------

# DBTITLE 1,Fine Fractional Points Detail
# MAGIC %sql
# MAGIC -- Inspect finer fractional points by race, driver, and team.
# MAGIC SELECT
# MAGIC   sn.year,
# MAGIC   r.name AS grand_prix,
# MAGIC   d.forename,
# MAGIC   d.surname,
# MAGIC   t.name AS team,
# MAGIC   se.position,
# MAGIC   se.points,
# MAGIC   se.fastest_lap_rank,
# MAGIC   se.detail
# MAGIC FROM workspace.jolpica.session_entry AS se
# MAGIC JOIN workspace.jolpica.`session` AS s
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC LEFT JOIN workspace.jolpica.roundentry AS re
# MAGIC   ON se.round_entry_id = re.id
# MAGIC LEFT JOIN workspace.jolpica.team_driver AS td
# MAGIC   ON re.team_driver_id = td.id
# MAGIC LEFT JOIN workspace.jolpica.driver AS d
# MAGIC   ON td.driver_id = d.id
# MAGIC LEFT JOIN workspace.jolpica.team AS t
# MAGIC   ON td.team_id = t.id
# MAGIC WHERE ABS(se.points - FLOOR(se.points)) > 0.000001
# MAGIC   AND ABS((se.points - FLOOR(se.points)) - 0.5) > 0.000001
# MAGIC ORDER BY sn.year, grand_prix, se.position;

# COMMAND ----------

# DBTITLE 1,Fastest-lap coverage by season
# MAGIC %sql
# MAGIC -- Fastest-lap coverage by season. The coverage percentage is the share of result rows with a populated rank. Treat pre-1958 missingness as a source-coverage boundary, not automatically as a defect.
# MAGIC SELECT
# MAGIC   sn.year,
# MAGIC   COUNT(*) AS result_rows,
# MAGIC   COUNT(se.fastest_lap_rank) AS rows_with_fastest_lap_rank,
# MAGIC   ROUND(
# MAGIC     100.0 * COUNT(se.fastest_lap_rank) / COUNT(*),
# MAGIC     1
# MAGIC   ) AS coverage_pct
# MAGIC FROM workspace.jolpica.session_entry AS se
# MAGIC JOIN workspace.jolpica.`session` AS s
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC WHERE s.type = 'R'
# MAGIC GROUP BY sn.year
# MAGIC ORDER BY sn.year;

# COMMAND ----------

# DBTITLE 1,Positive Points, Ineligible Flag
# MAGIC %sql
# MAGIC -- Positive points with an ineligible flag. Useful as an inspection table; some such values may represent a notional share rather than points actually awarded.
# MAGIC SELECT
# MAGIC   sn.year,
# MAGIC   r.name AS grand_prix,
# MAGIC   d.forename,
# MAGIC   d.surname,
# MAGIC   t.name AS team,
# MAGIC   se.position,
# MAGIC   se.points,
# MAGIC   se.is_eligible_for_points,
# MAGIC   se.detail,
# MAGIC   se.laps_completed
# MAGIC FROM workspace.jolpica.session_entry AS se
# MAGIC JOIN workspace.jolpica.`session` AS s
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC LEFT JOIN workspace.jolpica.roundentry AS re
# MAGIC   ON se.round_entry_id = re.id
# MAGIC LEFT JOIN workspace.jolpica.team_driver AS td
# MAGIC   ON re.team_driver_id = td.id
# MAGIC LEFT JOIN workspace.jolpica.driver AS d
# MAGIC   ON td.driver_id = d.id
# MAGIC LEFT JOIN workspace.jolpica.team AS t
# MAGIC   ON td.team_id = t.id
# MAGIC WHERE se.points > 0
# MAGIC   AND LOWER(CAST(se.is_eligible_for_points AS STRING)) IN ('false', 'f', '0')
# MAGIC ORDER BY sn.year, grand_prix;

# COMMAND ----------

# DBTITLE 1,Ferrari Results - Monaco GP 1956
# MAGIC %sql
# MAGIC -- Full Ferrari race results for the 1956 Monaco Grand Prix (includes shared drives).
# MAGIC SELECT
# MAGIC   se.position AS position,
# MAGIC   re.car_number AS car_number,
# MAGIC   CONCAT(d.forename, ' ', d.surname) AS driver_name,
# MAGIC   se.grid AS grid,
# MAGIC   se.laps_completed AS laps_completed,
# MAGIC   se.points AS points,
# MAGIC   se.time AS time,
# MAGIC   se.status AS status,
# MAGIC   se.detail AS detail
# MAGIC FROM workspace.jolpica.season AS sn
# MAGIC JOIN workspace.jolpica.round AS r
# MAGIC   ON r.season_id = sn.id
# MAGIC JOIN workspace.jolpica.session AS s
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.session_entry AS se
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.roundentry AS re
# MAGIC   ON se.round_entry_id = re.id
# MAGIC JOIN workspace.jolpica.team_driver AS td
# MAGIC   ON re.team_driver_id = td.id
# MAGIC JOIN workspace.jolpica.team AS t
# MAGIC   ON td.team_id = t.id
# MAGIC JOIN workspace.jolpica.driver AS d
# MAGIC   ON td.driver_id = d.id
# MAGIC WHERE sn.year = 1956
# MAGIC   AND r.name ILIKE '%monaco%'
# MAGIC   AND s.type = 'R'
# MAGIC   AND t.name ILIKE '%ferrari%'
# MAGIC ORDER BY se.position NULLS LAST, re.car_number;

# COMMAND ----------

# DBTITLE 1,Constructors With More Than Ten Cars
# MAGIC %sql
# MAGIC -- Constructors fielding more than ten cars in a single Grand Prix.
# MAGIC -- Dominated by the pre-1961 era (and the Indianapolis 500, a championship
# MAGIC -- round from 1950–1960), before entries consolidated to two-car teams.
# MAGIC SELECT
# MAGIC   CONCAT(sn.year, ' ', r.name, ' — ', t.name) AS entry,
# MAGIC   sn.year,
# MAGIC   r.name AS grand_prix,
# MAGIC   t.name AS constructor,
# MAGIC   COUNT(DISTINCT re.car_number) AS cars
# MAGIC FROM workspace.jolpica.roundentry AS re
# MAGIC JOIN workspace.jolpica.team_driver AS td
# MAGIC   ON re.team_driver_id = td.id
# MAGIC JOIN workspace.jolpica.team AS t
# MAGIC   ON td.team_id = t.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON re.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC GROUP BY sn.year, r.name, t.name
# MAGIC HAVING COUNT(DISTINCT re.car_number) > 10
# MAGIC ORDER BY cars DESC, sn.year, grand_prix, constructor;

# COMMAND ----------

# DBTITLE 1,Average Cars Per Team By Season
# MAGIC %sql
# MAGIC
# MAGIC -- Average cars fielded per constructor per race, by season.
# MAGIC -- Counts only cars that actually took part in the race session (type 'R'),
# MAGIC -- so FP1-only rookie entries are excluded.
# MAGIC -- Peaks in the mid-1950s (multi-car entries, plus the Indianapolis 500
# MAGIC -- rounds) and collapses toward the modern two-car norm.
# MAGIC SELECT
# MAGIC   sn.year,
# MAGIC   ROUND(AVG(cars_per_team), 2) AS avg_cars
# MAGIC FROM (
# MAGIC   SELECT r.season_id, re.round_id, td.team_id,
# MAGIC          COUNT(DISTINCT re.car_number) AS cars_per_team
# MAGIC   FROM workspace.jolpica.roundentry AS re
# MAGIC   JOIN workspace.jolpica.team_driver AS td ON re.team_driver_id = td.id
# MAGIC   JOIN workspace.jolpica.`round` AS r ON re.round_id = r.id
# MAGIC   JOIN workspace.jolpica.session_entry AS se ON se.round_entry_id = re.id
# MAGIC   JOIN workspace.jolpica.`session` AS s ON se.session_id = s.id AND s.type = 'R'
# MAGIC   GROUP BY r.season_id, re.round_id, td.team_id
# MAGIC ) x
# MAGIC JOIN workspace.jolpica.season AS sn ON x.season_id = sn.id
# MAGIC GROUP BY sn.year
# MAGIC ORDER BY sn.year;

# COMMAND ----------

# DBTITLE 1,Constructors With More Than 2 Cars
# MAGIC %sql
# MAGIC
# MAGIC -- Constructors that fielded more than two cars in a single race:
# MAGIC -- one row per constructor showing their largest race field, with the
# MAGIC -- season and circuit where it happened. Race sessions only (type 'R'),
# MAGIC -- so practice-only entries are excluded.
# MAGIC WITH team_race AS (
# MAGIC   SELECT
# MAGIC     sn.year,
# MAGIC     r.name AS grand_prix,
# MAGIC     r.number AS round_number,
# MAGIC     ci.name AS circuit,
# MAGIC     t.id AS team_id,
# MAGIC     t.name AS constructor,
# MAGIC     lc.country AS nationality,
# MAGIC     COUNT(DISTINCT re.car_number) AS cars
# MAGIC   FROM workspace.jolpica.roundentry AS re
# MAGIC   JOIN workspace.jolpica.team_driver AS td ON re.team_driver_id = td.id
# MAGIC   JOIN workspace.jolpica.team AS t ON td.team_id = t.id
# MAGIC   JOIN workspace.jolpica.`round` AS r ON re.round_id = r.id
# MAGIC   JOIN workspace.jolpica.season AS sn ON r.season_id = sn.id
# MAGIC   JOIN workspace.jolpica.circuit AS ci ON ci.id = r.circuit_id
# MAGIC   LEFT JOIN workspace.jmr_lab.season_team AS st
# MAGIC     ON st.team_id = t.id AND st.season_id = r.season_id
# MAGIC   LEFT JOIN workspace.resources.countries_lookup AS lc
# MAGIC     ON lc.country_code = st.country_code
# MAGIC   JOIN workspace.jolpica.session_entry AS se ON se.round_entry_id = re.id
# MAGIC   JOIN workspace.jolpica.`session` AS s ON se.session_id = s.id AND s.type = 'R'
# MAGIC   GROUP BY sn.year, r.name, r.number, ci.name, t.id, t.name, st.country_code, lc.country
# MAGIC ),
# MAGIC ranked AS (
# MAGIC   SELECT
# MAGIC     year, grand_prix, round_number, circuit, constructor, nationality, cars,
# MAGIC     ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY cars DESC, year, round_number) AS rn
# MAGIC   FROM team_race
# MAGIC )
# MAGIC SELECT
# MAGIC   year,
# MAGIC   grand_prix,
# MAGIC   round_number AS `round`,
# MAGIC   circuit,
# MAGIC   constructor,
# MAGIC   nationality,
# MAGIC   cars
# MAGIC FROM ranked
# MAGIC WHERE cars > 2 AND rn = 1
# MAGIC ORDER BY year, grand_prix, cars DESC;

# COMMAND ----------

# DBTITLE 1,Unclassified with Positive Points
# MAGIC %sql
# MAGIC -- Unclassified rows with positive points.
# MAGIC SELECT
# MAGIC   sn.year,
# MAGIC   r.name AS grand_prix,
# MAGIC   d.forename,
# MAGIC   d.surname,
# MAGIC   t.name AS team,
# MAGIC   se.position,
# MAGIC   se.points,
# MAGIC   se.is_classified,
# MAGIC   se.fastest_lap_rank,
# MAGIC   se.detail
# MAGIC FROM workspace.jolpica.session_entry AS se
# MAGIC JOIN workspace.jolpica.`session` AS s
# MAGIC   ON se.session_id = s.id
# MAGIC JOIN workspace.jolpica.`round` AS r
# MAGIC   ON s.round_id = r.id
# MAGIC JOIN workspace.jolpica.season AS sn
# MAGIC   ON r.season_id = sn.id
# MAGIC LEFT JOIN workspace.jolpica.roundentry AS re
# MAGIC   ON se.round_entry_id = re.id
# MAGIC LEFT JOIN workspace.jolpica.team_driver AS td
# MAGIC   ON re.team_driver_id = td.id
# MAGIC LEFT JOIN workspace.jolpica.driver AS d
# MAGIC   ON td.driver_id = d.id
# MAGIC LEFT JOIN workspace.jolpica.team AS t
# MAGIC   ON td.team_id = t.id
# MAGIC WHERE se.points > 0
# MAGIC   AND LOWER(CAST(se.is_classified AS STRING)) IN ('false', 'f', '0')
# MAGIC ORDER BY sn.year, grand_prix;

# COMMAND ----------

# DBTITLE 1,Raw Team Nationality Example
# MAGIC %sql
# MAGIC -- Raw team nationality example. This shows the current nationality attribute in the source table. It does not resolve nationality by season.
# MAGIC SELECT id, name, nationality
# MAGIC FROM workspace.jolpica.team
# MAGIC WHERE LOWER(name) LIKE '%alfa romeo%'
# MAGIC    OR LOWER(name) LIKE '%renault%'
# MAGIC ORDER BY name;

# COMMAND ----------

# DBTITLE 1,Gachot — Raw Nationality
# MAGIC %sql
# MAGIC -- Bertrand Gachot: nationality as recorded in the raw Jolpica driver table.
# MAGIC SELECT
# MAGIC   d.id AS driver_id,
# MAGIC   d.forename,
# MAGIC   d.surname,
# MAGIC   d.nationality,
# MAGIC   d.country_code
# MAGIC FROM workspace.jolpica.driver AS d
# MAGIC WHERE UPPER(d.surname) = 'GACHOT';

# COMMAND ----------

# DBTITLE 1,Section 4 Header
# MAGIC %md
# MAGIC ## Corrections & enrichments
# MAGIC
# MAGIC Manual correction tables (and the countries lookup) in `workspace.resources` that override raw Jolpica nationalities (and, for teams, display names) over specific season ranges — plus the corrected Alfa Romeo nationality for the 1950s.

# COMMAND ----------

# DBTITLE 1,Driver Nationality Corrections
# MAGIC %sql
# MAGIC -- The driver nationality corrections table, enriched with driver names and season years.
# MAGIC SELECT
# MAGIC   c.driver_id,
# MAGIC   d.forename || ' ' || d.surname AS driver,
# MAGIC   c.season_id_start, s1.year AS start_year,
# MAGIC   c.season_id_end, s2.year AS end_year,
# MAGIC   c.country_code, co.country AS nationality
# MAGIC FROM workspace.resources.driver_nationality_corrections AS c
# MAGIC JOIN workspace.jolpica.driver AS d ON d.id = c.driver_id
# MAGIC JOIN workspace.jolpica.season AS s1 ON s1.id = c.season_id_start
# MAGIC JOIN workspace.jolpica.season AS s2 ON s2.id = c.season_id_end
# MAGIC LEFT JOIN workspace.resources.countries_lookup AS co ON co.country_code = c.country_code
# MAGIC ORDER BY d.surname;

# COMMAND ----------

# DBTITLE 1,Team Nationality Corrections
# MAGIC %sql
# MAGIC -- The team nationality and name corrections table, enriched with team names and season years.
# MAGIC SELECT
# MAGIC   c.team_id, t.name,
# MAGIC   c.season_id_start, s1.year AS start_year,
# MAGIC   c.season_id_end, s2.year AS end_year,
# MAGIC   c.country_code, co.country AS nationality,
# MAGIC   c.name AS corrected_name
# MAGIC FROM workspace.resources.team_nationality_corrections AS c
# MAGIC JOIN workspace.jolpica.team AS t ON t.id = c.team_id
# MAGIC JOIN workspace.jolpica.season AS s1 ON s1.id = c.season_id_start
# MAGIC JOIN workspace.jolpica.season AS s2 ON s2.id = c.season_id_end
# MAGIC LEFT JOIN workspace.resources.countries_lookup AS co ON co.country_code = c.country_code
# MAGIC ORDER BY s1.year;

# COMMAND ----------

# DBTITLE 1,Alfa Romeo 1950s — Corrected Nationality
# MAGIC %sql
# MAGIC -- Alfa Romeo (team_id 1) in the 1950s: the raw jolpica nationality ("Swiss") vs the corrected value from the transformation layer.
# MAGIC SELECT
# MAGIC   t.id AS team_id,
# MAGIC   t.name,
# MAGIC   s.year,
# MAGIC   jt.nationality AS raw_nationality,
# MAGIC   tc.country_code AS corrected_country_code,
# MAGIC   co.country AS corrected_nationality
# MAGIC FROM workspace.jmr_lab.team AS t
# MAGIC JOIN workspace.jolpica.team AS jt ON jt.id = t.id
# MAGIC JOIN workspace.resources.team_nationality_corrections AS tc ON tc.team_id = t.id
# MAGIC JOIN workspace.jolpica.season AS s ON s.id BETWEEN tc.season_id_start AND tc.season_id_end
# MAGIC LEFT JOIN workspace.resources.countries_lookup AS co ON co.country_code = tc.country_code
# MAGIC WHERE t.id = 1
# MAGIC   AND s.year BETWEEN 1950 AND 1959
# MAGIC ORDER BY s.year;

# COMMAND ----------

# DBTITLE 1,Gachot — Corrected Nationality
# MAGIC %sql
# MAGIC -- Bertrand Gachot: initial nationality in raw jolpica vs the corrected nationality from the resources correction table, per season in the correction range.
# MAGIC SELECT
# MAGIC   d.id AS driver_id,
# MAGIC   d.forename || ' ' || d.surname AS driver,
# MAGIC   s.year,
# MAGIC   d.nationality AS initial_nationality,
# MAGIC   c.country_code AS corrected_country_code,
# MAGIC   co.country AS corrected_nationality
# MAGIC FROM workspace.jolpica.driver AS d
# MAGIC JOIN workspace.resources.driver_nationality_corrections AS c
# MAGIC   ON c.driver_id = d.id
# MAGIC JOIN workspace.jolpica.season AS s
# MAGIC   ON s.id BETWEEN c.season_id_start AND c.season_id_end
# MAGIC LEFT JOIN workspace.resources.countries_lookup AS co
# MAGIC   ON co.country_code = c.country_code
# MAGIC WHERE UPPER(d.surname) = 'GACHOT'
# MAGIC ORDER BY s.year;

# COMMAND ----------

# DBTITLE 1,Fastest Laps by Season (Transformed)
# MAGIC %sql
# MAGIC -- Fastest laps identified in the transformation layer by season, via the is_fastest_lap flag on jmr_lab.roundentry
# MAGIC -- (enriched from the workspace.resources.fastestlaps_lookup reference table). This is the transformed counterpart
# MAGIC -- of the raw jolpica coverage check earlier in the dashboard: one entry is flagged per championship race, so the
# MAGIC -- count per season equals races with an identified fastest-lap driver/car.
# MAGIC SELECT
# MAGIC   s.year,
# MAGIC   COUNT(*) AS fastest_laps_identified
# MAGIC FROM workspace.jmr_lab.roundentry re
# MAGIC JOIN workspace.jmr_lab.round r
# MAGIC   ON re.round_id = r.id
# MAGIC JOIN workspace.jmr_lab.season s
# MAGIC   ON r.season_id = s.id
# MAGIC WHERE re.is_fastest_lap
# MAGIC GROUP BY s.year
# MAGIC ORDER BY s.year;

# COMMAND ----------

# DBTITLE 1,Section 5 Header
# MAGIC %md
# MAGIC ## The analytical schema
# MAGIC
# MAGIC Small samples of the `f1_result_summary`, `f1_driver_summary` and `f1_season_summary` views to demonstrate the display-ready output of the transformation layer.

# COMMAND ----------

# DBTITLE 1,Result Summary Sample (1950)
# MAGIC %sql
# MAGIC -- Use a small sample of the f1_result_summary view to demonstrate the display-ready output. The column names below follow the report’s description.
# MAGIC SELECT
# MAGIC   year,
# MAGIC   round,
# MAGIC   circuit,
# MAGIC   driverName,
# MAGIC   constructorName,
# MAGIC   positionOrder,
# MAGIC   points,
# MAGIC   driverAge,
# MAGIC   status
# MAGIC FROM workspace.jmr_lab.f1_result_summary
# MAGIC WHERE year = 1950
# MAGIC ORDER BY round, positionOrder
# MAGIC LIMIT 20;

# COMMAND ----------

# DBTITLE 1,Driver Summary Sample
# MAGIC %sql
# MAGIC -- A sample of the f1_driver_summary view: the most decorated drivers (one row per driver, career totals and titles).
# MAGIC SELECT
# MAGIC   driverCountry,
# MAGIC   driverName,
# MAGIC   titles,
# MAGIC   title_first,
# MAGIC   title_last,
# MAGIC   wins,
# MAGIC   races,
# MAGIC   seasons,
# MAGIC   points,
# MAGIC   career_start,
# MAGIC   career_end
# MAGIC FROM workspace.jmr_lab.f1_driver_summary
# MAGIC ORDER BY titles DESC, wins DESC
# MAGIC LIMIT 15;

# COMMAND ----------

# DBTITLE 1,Season Summary Sample (1950)
# MAGIC %sql
# MAGIC -- A sample of the f1_season_summary view: the 1950 season standings (one row per driver-season, ordered by final championship position).
# MAGIC SELECT
# MAGIC   season,
# MAGIC   driverName,
# MAGIC   driverCountry,
# MAGIC   driverAge,
# MAGIC   constructorName,
# MAGIC   constructorCountry,
# MAGIC   total_points,
# MAGIC   wins,
# MAGIC   podiums,
# MAGIC   max_cumul_points,
# MAGIC   position
# MAGIC FROM workspace.jmr_lab.f1_season_summary
# MAGIC WHERE season = 1950
# MAGIC ORDER BY position
# MAGIC LIMIT 20;
