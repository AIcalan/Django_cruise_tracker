# featuresDashboard — Branch Notes for Reviewers

> This document describes the work on the `featuresDashboard` branch so
> groupmates can review and merge it. Overview of the whole project's models /
> URLs / views lives in [`project-diagrams.md`](../project-diagrams.md).

## TL;DR

- Fixed the dashboard page and every page that returned **HTTP 500**.
- Added 4 brand-new pages, all tested against the live database.
- Added a static demo of the dashboard design for feedback.

## 1. Dashboard fixes (users app)

**`users/views.py`**
- "Matched for you" query now filters `departure_date >= today`, so
  already-departed sailings never appear on the dashboard.
- Price-alert views repaired:
  - `@login_required` added to `manage_price_alerts`, `create_price_alert`,
    `cancel_price_alert`.
  - `create_price_alert` GET no longer renders a missing template (it
    redirects to the alerts page), and the POST redirect now points at a real
    URL name (`users:alerts`) instead of the nonexistent `tracker:price-alerts`.
  - `cancel_price_alert` redirect fixed from invalid `users:alert` to
    `users:alerts`.
  - `manage_price_alerts` now renders the same full page as the main alerts
    view (correct template + context).
- PRO analytics view now passes upcoming sailings so the template has data.

**`templates/base.html` + `templates/partials/_topbar.html`**
- `_topbar.html` was a complete HTML document included inside `base.html`,
  producing two `<html>/<head>/<title>` sections and a stray "Upgrade to Pro"
  link. All `<head>` content now lives in `base.html`; `_topbar.html` is a
  proper fragment (the top plan strip).

**`trips/urls.py`**
- Registered the previously orphaned `sailing_price_history_json` view at
  `/trips/sailing/<external_id>/history/` (used by the PRO analytics page).

## 2. New pages (previously returned 500)

| URL | Template | What it does |
|---|---|---|
| `/users/bookings/` | `templates/users/booking_history.html` | Full booking history with live countdown badges per confirmed booking |
| `/users/bookings/book/<fare_id>/` | `templates/tracker/book_fare.html` | Confirm-booking form (fare summary, guests, notes) |
| `/users/pro_itinerary_analytics` | `templates/tracker/pro_analytics.html` | PRO-only: pick a sailing, see its price-history chart (fetches the JSON endpoint) |
| `/trips/` | `templates/trips/trip.html` | Trips landing page linking Price Drops / Search / Analytics |

## 3. Design demo (no Django needed)

- `docs/dashboard-demo.html` — a standalone HTML preview of the dashboard
  layout: cruise countdown (driven by confirmed bookings), "Matched for You"
  (future sailings only), "My Cruise Preferences" (right side),
  "Preference Checklist" (3 items, icons and meter share one state), and
  Booking History as the bottom bar.
- Open it directly in a browser to review the layout before merging.

## 4. How to test

```bash
python manage.py check                # expect: no issues
python manage.py runserver
# log in, then visit:
#   /users/dashboard/   /users/bookings/   /users/alerts/
#   /trips/             /trips/price-drops/
# PRO users only:       /users/pro_itinerary_analytics
```

## 5. Notes for the merge

- **New dependencies** (already merged from the other branch):
  `django-dbbackup`, `django-crontab` — run `pip install -r requirements.txt`.
- `tracker/models.py` and migration `0006` were synced to the canonical remote
  versions; nothing was changed there by this branch.
- The merge commit `4df1b77` combines this branch with the groupmates'
  `featuresDashboard` commits (sailing detail page, photo field, UML diagram).
