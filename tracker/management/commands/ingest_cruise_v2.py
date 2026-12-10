import json
import time
from datetime import datetime, timezone

import psycopg
import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.text import slugify

API_BASE = "https://cruisepricecheck.com/api/v1"

# ### Usage Examples
# ```bash
# # Ingest all cabin fares + day-by-day ports for Celebrity (1 page = 25 sailings)
# python manage.py ingest_cruise_v2 --line celebrity --max-pages 1

# # Force refresh day-by-day itinerary ports for existing sailings
# python manage.py ingest_cruise_v2 --line celebrity --max-pages 5 --refresh-days

# # Ingest all 4 supported cruise lines in one loop
# for line in celebrity royal ncl msc; do
#     python manage.py ingest_cruise_v2 --line "\$line" --max-pages 1
# done
# ```

class Command(BaseCommand):
    help = "Fetch cruise ships, refurbishments, fares, and itineraries from Cruise Price Check API and upsert into PostgreSQL"

    def add_arguments(self, parser):
        parser.add_argument(
            "--line",
            type=str,
            default="celebrity",
            help="Cruise line ID (celebrity, royal, ncl, msc)",
        )
        parser.add_argument(
            "--max-pages",
            type=int,
            default=5,
            help="Maximum pages to fetch per run (25 sailings per page)",
        )
        parser.add_argument(
            "--refresh-days",
            action="store_true",
            help="Re-fetch day-by-day itineraries even for sailings that already have them",
        )
        parser.add_argument(
            "--ships-only",
            action="store_true",
            help="Only sync ships and refurbishment details without fetching sailings",
        )

    def handle(self, *args, **options):
        db_cfg = settings.DATABASES["default"]
        conninfo = (
            f"dbname={db_cfg['NAME']} user={db_cfg['USER']} "
            f"password={db_cfg['PASSWORD']} host={db_cfg['HOST']} port={db_cfg['PORT']}"
        )

        headers = {
            "User-Agent": "CruiseTracker/1.0",
            "Accept": "application/json",
        }

        # 1. Sync ships & refurbishments (HTTP fetched before opening DB connection)
        self._sync_ships(conninfo, options["line"], headers)

        if options["ships_only"]:
            self.stdout.write(self.style.SUCCESS("Finished syncing ships only."))
            return

        # 2. Fetch and upsert sailings page by page
        params = {
            "line": options["line"],
            "limit": 25,
        }
        next_url = f"{API_BASE}/cruises"
        pages_fetched = 0

        while next_url and pages_fetched < options["max_pages"]:
            resp = requests.get(
                next_url,
                params=params if pages_fetched == 0 else None,
                headers=headers,
                timeout=15,
            )
            content_type = resp.headers.get("Content-Type", "")
            if resp.status_code != 200 or "application/json" not in content_type:
                self.stderr.write(
                    f"Stopping on HTTP {resp.status_code} ({content_type}): {resp.text[:250]}"
                )
                break

            payload = resp.json()
            items = payload.get("data") or []
            if not items:
                break

            # Pre-fetch sailing details BEFORE opening PostgreSQL connection
            details_by_id = {}
            for item in items:
                ext_id = item.get("id")
                if ext_id:
                    details_by_id[ext_id] = self._fetch_sailing_detail(ext_id, headers)

            with psycopg.connect(conninfo) as conn:
                self._upsert_batch(
                    conn,
                    items,
                    details_by_id=details_by_id,
                    refresh_days=options["refresh_days"],
                )
                conn.commit()

            pages_fetched += 1
            next_url = (payload.get("links") or {}).get("next")
            time.sleep(0.5)

        self.stdout.write(self.style.SUCCESS(f"Ingested {pages_fetched} page(s) into PostgreSQL."))

    # ==========================================
    # SHIP & REFURBISHMENT SYNC
    # ==========================================

    def _extract_fact(self, data: dict, *keys):
        """Extract a value from direct keys or nested {'value': x, 'status': y} dicts."""
        if not isinstance(data, dict):
            return None
        for key in keys:
            val = data.get(key)
            if isinstance(val, dict):
                val = val.get("value")
            if val is not None and val != "":
                return val
        return None

    def _extract_last_refurbished(self, detail: dict, ship: dict, facts: dict):
        """Extract the most recent refurbishment date/year from ship detail payload."""
        refurbs = (
            detail.get("refurbishments")
            or ship.get("refurbishments")
            or self._extract_fact(facts, "lastRefurbished", "refurbished")
        )
        if isinstance(refurbs, list) and refurbs:
            # Sort or pick the latest entry if dates/years are present
            dated_entries = []
            for entry in refurbs:
                if isinstance(entry, dict):
                    val = (
                        entry.get("date")
                        or entry.get("completed")
                        or entry.get("year")
                        or entry.get("endDate")
                        or entry.get("startDate")
                    )
                    if val is not None and str(val).strip():
                        dated_entries.append(str(val).strip())
                elif entry is not None and str(entry).strip():
                    dated_entries.append(str(entry).strip())

            if dated_entries:
                return sorted(dated_entries)[-1][:20]
        elif refurbs is not None and str(refurbs).strip():
            return str(refurbs).strip()[:20]

        return None

    def _fetch_ship_detail(self, ship_slug: str, headers: dict) -> dict:
        resp = requests.get(
            f"{API_BASE}/ships/{ship_slug}",
            headers=headers,
            timeout=15,
        )
        time.sleep(0.25)  # Stay well below 500 req / 10 min limit
        if resp.status_code != 200 or "application/json" not in resp.headers.get("Content-Type", ""):
            return {}
        return resp.json().get("data") or {}

    def _sync_ships(self, conninfo: str, line_slug: str, headers: dict):
        resp = requests.get(
            f"{API_BASE}/ships",
            params={"line": line_slug},
            headers=headers,
            timeout=15,
        )
        time.sleep(0.25)
        if resp.status_code != 200 or "application/json" not in resp.headers.get("Content-Type", ""):
            self.stderr.write(f"Ship sync failed for {line_slug}: HTTP {resp.status_code}")
            return

        ships = resp.json().get("data") or []
        if not ships:
            return

        # Pre-fetch /api/v1/ships/{slug} for every ship to get refurbishments
        ship_details_map = {}
        for ship in ships:
            s_slug = ship.get("slug") or slugify(ship.get("name") or "")
            if s_slug:
                ship_details_map[s_slug] = self._fetch_ship_detail(s_slug, headers)

        now = datetime.now(timezone.utc)

        with psycopg.connect(conninfo) as conn:
            with conn.cursor() as cur:
                for ship in ships:
                    ship_name = ship.get("name") or "Unknown"
                    ship_slug = ship.get("slug") or slugify(ship_name)
                    line_info = ship.get("cruiseLine") or {}
                    actual_line_slug = line_info.get("id") or line_slug
                    actual_line_name = line_info.get("name") or actual_line_slug.title()

                    cur.execute(
                        """
                        INSERT INTO tracker_cruiseline (slug, name)
                        VALUES (%s, %s)
                        ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name;
                        """,
                        (actual_line_slug, actual_line_name),
                    )

                    detail = ship_details_map.get(ship_slug) or {}
                    facts = detail.get("facts") or ship.get("facts") or detail or ship

                    gross_tonnage = self._extract_fact(facts, "grossTonnage", "tonnage")
                    passengers_double = self._extract_fact(facts, "passengersDouble", "passengers")
                    passengers_max = self._extract_fact(facts, "passengersMax", "maxPassengers")
                    crew = self._extract_fact(facts, "crew")
                    cabins = self._extract_fact(facts, "cabins")
                    length_metres = self._extract_fact(facts, "lengthMetres", "length")
                    beam_metres = self._extract_fact(facts, "beamMetres", "beam")
                    space_ratio = self._extract_fact(facts, "spaceRatio")
                    imo = str(self._extract_fact(facts, "imo") or "")[:7]
                    ship_class = str(
                        detail.get("shipClass")
                        or ship.get("shipClass")
                        or self._extract_fact(facts, "shipClass")
                        or ""
                    )[:50]
                    entered_service = str(
                        detail.get("enteredService")
                        or ship.get("enteredService")
                        or self._extract_fact(facts, "enteredService")
                        or ""
                    )[:20]
                    last_refurbished = self._extract_last_refurbished(detail, ship, facts)

                    cur.execute(
                        """
                        INSERT INTO tracker_ship (
                            slug, cruise_line_id, name, official_name, imo, ship_class, entered_service,
                            gross_tonnage, passengers_double, passengers_max, crew, cabins,
                            length_metres, beam_metres, space_ratio, last_refurbished, researched_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (slug) DO UPDATE SET
                            name = EXCLUDED.name,
                            official_name = COALESCE(NULLIF(EXCLUDED.official_name, ''), tracker_ship.official_name),
                        imo = COALESCE(NULLIF(EXCLUDED.imo, ''), tracker_ship.imo),
                        ship_class = COALESCE(NULLIF(EXCLUDED.ship_class, ''), tracker_ship.ship_class),
                        entered_service = COALESCE(NULLIF(EXCLUDED.entered_service, ''), tracker_ship.entered_service),
                        gross_tonnage = COALESCE(EXCLUDED.gross_tonnage, tracker_ship.gross_tonnage),
                        passengers_double = COALESCE(EXCLUDED.passengers_double, tracker_ship.passengers_double),
                        passengers_max = COALESCE(EXCLUDED.passengers_max, tracker_ship.passengers_max),
                        crew = COALESCE(EXCLUDED.crew, tracker_ship.crew),
                        cabins = COALESCE(EXCLUDED.cabins, tracker_ship.cabins),
                        length_metres = COALESCE(EXCLUDED.length_metres, tracker_ship.length_metres),
                        beam_metres = COALESCE(EXCLUDED.beam_metres, tracker_ship.beam_metres),
                        space_ratio = COALESCE(EXCLUDED.space_ratio, tracker_ship.space_ratio),
                        last_refurbished = COALESCE(EXCLUDED.last_refurbished, tracker_ship.last_refurbished),
                        researched_at = EXCLUDED.researched_at;
                        """,
                        (
                        ship_slug,
                        actual_line_slug,
                        ship_name,
                        (detail.get("officialName") or ship.get("officialName") or ship_name)[:100],
                        imo,
                        ship_class,
                        entered_service,
                        gross_tonnage,
                        passengers_double,
                        passengers_max,
                        crew,
                        cabins,
                        length_metres,
                        beam_metres,
                        space_ratio,
                        last_refurbished,
                        now,
                        ),
                    )
                conn.commit()
                self.stdout.write(f"Synced {len(ships)} ship(s) for {line_slug}.")
                        # ==========================================
                        # SAILINGS, PORTS, ITINERARY DAYS & FARES
                        # ==========================================
    def _get_or_create_port(self, cur, port_name: str, region: str = "") -> int:
            cur.execute(
            """
            INSERT INTO tracker_port (name, region)
            VALUES (%s, %s)
            ON CONFLICT (name) DO UPDATE SET
                region = CASE
                    WHEN tracker_port.region = '' AND EXCLUDED.region <> '' THEN EXCLUDED.region
                    ELSE tracker_port.region
                END
            RETURNING id;
            """,
            (port_name.strip(), region),
            )
            return cur.fetchone()[0]

    def _infer_port_region(self, regions: list) -> str:
        if not regions:
            return ""
        specific = [r for r in regions if r != "europe"]
        candidates = specific or regions
        return candidates[0] if len(candidates) == 1 else ""

    def _fetch_sailing_detail(self, ext_id: int, headers: dict) -> dict:
        resp = requests.get(
            f"{API_BASE}/cruises/{ext_id}",
            headers=headers,
            timeout=15,
        )
        time.sleep(0.25)
        content_type = resp.headers.get("Content-Type", "")
        if resp.status_code != 200 or "application/json" not in content_type:
            self.stderr.write(f"Detail fetch failed for sailing {ext_id}: HTTP {resp.status_code}")
            return {}
        return resp.json().get("data") or {}

    def _upsert_itinerary_days(self, cur, sailing_id: int, days: list, port_region: str = ""):
        if not days:
            return
        cur.execute(
            """
            DELETE FROM tracker_itineraryday_ports
            WHERE itineraryday_id IN (
                SELECT id FROM tracker_itineraryday WHERE sailing_id = %s
            );
            """,
            (sailing_id,),
        )
        cur.execute(
            "DELETE FROM tracker_itineraryday WHERE sailing_id = %s;",
            (sailing_id,),
        )
        for day_obj in days:
            day_num = day_obj.get("day")
            if day_num is None:
                continue
            cur.execute(
                """
                INSERT INTO tracker_itineraryday (sailing_id, day_number)
                VALUES (%s, %s)
                ON CONFLICT (sailing_id, day_number)
                DO UPDATE SET day_number = EXCLUDED.day_number
                RETURNING id;
                """,
                (sailing_id, day_num),
            )
            itinerary_day_id = cur.fetchone()[0]
            for port_name in day_obj.get("ports") or []:
                if not port_name or port_name.strip().lower() in ("cruising", "at sea", "sea"):
                    continue
                port_id = self._get_or_create_port(cur, port_name, port_region)
                cur.execute(
                    """
                    INSERT INTO tracker_itineraryday_ports (itineraryday_id, port_id)
                    VALUES (%s, %s)
                    ON CONFLICT DO NOTHING;
                    """,
                    (itinerary_day_id, port_id),
                )

    def _upsert_batch(self, conn, sailings: list, details_by_id: dict, refresh_days: bool = False):
        now = datetime.now(timezone.utc)
        with conn.cursor() as cur:
            for item in sailings:
                # 1. Upsert CruiseLine
                line = item.get("cruiseLine") or {}
                line_slug = line.get("id") or "unknown"
                line_name = line.get("name") or line_slug.title()
                cur.execute(
                    """
                    INSERT INTO tracker_cruiseline (slug, name)
                    VALUES (%s, %s)
                    ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name;
                    """,
                    (line_slug, line_name),
                )

                # 2. Upsert Ship (preserving any detailed specs already synced)
                ship_name = item.get("ship") or "Unknown"
                ship_details = item.get("shipDetails") or {}
                ship_slug = ship_details.get("slug") or slugify(ship_name)
                cur.execute(
                    """
                    INSERT INTO tracker_ship (
                        slug, cruise_line_id, name, official_name, imo, ship_class, entered_service
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (slug) DO UPDATE SET
                        name = EXCLUDED.name,
                        ship_class = COALESCE(NULLIF(EXCLUDED.ship_class, ''), tracker_ship.ship_class),
                        entered_service = COALESCE(NULLIF(EXCLUDED.entered_service, ''), tracker_ship.entered_service);
                    """,
                    (
                        ship_slug,
                        line_slug,
                        ship_name,
                        ship_details.get("name") or ship_name,
                        "",
                        ship_details.get("shipClass") or "",
                        ship_details.get("enteredService") or "",
                    ),
                )

                # 3. Upsert Departure & End Ports
                port_region = self._infer_port_region(item.get("regions") or [])
                dep_port_name = item.get("departurePort") or "Unknown"
                dep_port_id = self._get_or_create_port(cur, dep_port_name, port_region)
                ports_list = item.get("ports") or []
                round_trip = item.get("roundTrip", True)
                end_port_name = item.get("endPort")
                if not end_port_name:
                    if round_trip:
                        end_port_name = dep_port_name
                    elif ports_list:
                        end_port_name = ports_list[-1]
                end_port_id = (
                    self._get_or_create_port(cur, end_port_name, port_region)
                    if end_port_name
                    else None
                )

                # 4. Upsert Sailing
                ext_id = item.get("id")
                dep_date = item.get("departureDate")
                ret_date = item.get("returnDate") or dep_date
                if not dep_date:
                    continue
                nights = item.get("nights") or 7
                regions_json = json.dumps(item.get("regions") or [])
                cur.execute(
                    """
                    INSERT INTO tracker_sailing (
                        external_id, cruise_line_id, ship_id, itinerary_name, nights,
                        departure_date, return_date, departure_port_id, end_port_id, round_trip,
                        destination_raw, regions, sea_days, port_days,
                        sea_day_percentage, max_consecutive_sea_days, taxes_included
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                    ON CONFLICT (external_id) DO UPDATE SET
                        itinerary_name = EXCLUDED.itinerary_name,
                        departure_date = EXCLUDED.departure_date,
                        return_date = EXCLUDED.return_date,
                        departure_port_id = EXCLUDED.departure_port_id,
                        end_port_id = EXCLUDED.end_port_id,
                        round_trip = EXCLUDED.round_trip,
                        regions = EXCLUDED.regions,
                        sea_days = EXCLUDED.sea_days,
                        port_days = EXCLUDED.port_days,
                        sea_day_percentage = EXCLUDED.sea_day_percentage,
                        max_consecutive_sea_days = EXCLUDED.max_consecutive_sea_days,
                        taxes_included = EXCLUDED.taxes_included
                    RETURNING id;
                    """,
                    (
                        ext_id,
                        line_slug,
                        ship_slug,
                        item.get("itinerary") or "",
                        nights,
                        dep_date,
                        ret_date,
                        dep_port_id,
                        end_port_id,
                        round_trip,
                        item.get("destination") or "",
                        regions_json,
                        item.get("seaDays") or 0,
                        item.get("portDays"),
                        item.get("seaDayPercentage"),
                        item.get("maxConsecutiveSeaDays"),
                        item.get("taxesIncluded", False),
                    ),
                )
                sailing_id = cur.fetchone()[0]

                # 4b. Insert flat Ports of Call into tracker_sailing_ports
                if ports_list:
                    cur.execute(
                        "DELETE FROM tracker_sailing_ports WHERE sailing_id = %s;",
                        (sailing_id,),
                    )
                    for port_name in ports_list:
                        if not port_name:
                            continue
                        port_id = self._get_or_create_port(cur, port_name, port_region)
                        cur.execute(
                            """
                            INSERT INTO tracker_sailing_ports (sailing_id, port_id)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING;
                            """,
                            (sailing_id, port_id),
                        )

                # 5. Use pre-fetched detail endpoint for cabin fares & day-by-day ports
                detail = details_by_id.get(ext_id) or {}
                fares_to_upsert = detail.get("fares") or item.get("fares") or []

                # 5b. Upsert ItineraryDay & tracker_itineraryday_ports
                if detail.get("days"):
                    if refresh_days:
                        self._upsert_itinerary_days(cur, sailing_id, detail["days"], port_region)
                    else:
                        cur.execute(
                                                        "SELECT 1 FROM tracker_itineraryday WHERE sailing_id = %s LIMIT 1;",
                            (sailing_id,),
                        )
                        if not cur.fetchone():
                            self._upsert_itinerary_days(cur, sailing_id, detail["days"], port_region)

                # 6. Upsert All Cabin Fares & Append Historical Observation
                for fare in fares_to_upsert:
                    price = fare.get("price")
                    if price is None:
                        continue
                    category = fare.get("cabin") or "inside"
                    grade = fare.get("name") or category.title()
                    currency = fare.get("currency") or "GBP"
                    ppn = fare.get("pricePerNight") or round(float(price) / max(nights, 1), 2)
                    history = fare.get("history") or {}
                    hist_low = history.get("low") if history.get("low") is not None else price
                    hist_median = history.get("median") if history.get("median") is not None else price
                    obs_count = history.get("observations") or 1
                    first_seen = history.get("since") or now
                    checked_at = fare.get("checkedAt") or now
                    changed_at = fare.get("priceChangedAt")

                    cur.execute(
                        """
                        INSERT INTO tracker_fare (
                            sailing_id, cabin_category, grade_name, currency,
                            current_price, current_price_per_night,
                            historical_low, historical_median,
                            observation_count, first_recorded_at, last_checked_at, last_price_changed_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (sailing_id, cabin_category, grade_name, currency)
                        DO UPDATE SET
                            current_price = EXCLUDED.current_price,
                            current_price_per_night = EXCLUDED.current_price_per_night,
                            historical_low = LEAST(tracker_fare.historical_low, EXCLUDED.historical_low),
                            historical_median = EXCLUDED.historical_median,
                            observation_count = GREATEST(tracker_fare.observation_count + 1, EXCLUDED.observation_count),
                            last_checked_at = EXCLUDED.last_checked_at,
                            last_price_changed_at = COALESCE(EXCLUDED.last_price_changed_at, tracker_fare.last_price_changed_at)
                        RETURNING id;
                        """,
                        (
                            sailing_id,
                            category,
                            grade,
                            currency,
                            price,
                            ppn,
                            hist_low,
                            hist_median,
                            obs_count,
                            first_seen,
                            checked_at,
                            changed_at,
                        ),
                    )
                    fare_id = cur.fetchone()[0]

                    cur.execute(
                        """
                        INSERT INTO trips_fare_observation (
                            fare_id, recorded_at, price, price_per_night
                        )
                        SELECT %s, %s, %s, %s
                        WHERE NOT EXISTS (
                            SELECT 1 FROM trips_fare_observation
                            WHERE fare_id = %s AND recorded_at = %s
                        );
                        """,
                        (fare_id, checked_at, price, ppn, fare_id, checked_at),
                    )

