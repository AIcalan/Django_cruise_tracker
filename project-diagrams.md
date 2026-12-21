# Project diagrams

These diagrams reflect the Django models, URL routing, views, and management
commands currently in the project.

## UML class diagram

```mermaid
classDiagram
    class CruiseLine {
        +slug PK
        +name
        +booking_email
    }
    class Ship {
        +slug PK
        +name
        +official_name
        +ship_class
        +photo_ship
    }
    class Port {
        +id PK
        +name
        +region
    }
    class Sailing {
        +id PK
        +external_id
        +itinerary_name
        +nights
        +departure_date
        +return_date
        +destination_raw
        +regions
        +sea_days
        +taxes_included
    }
    class ItineraryDay {
        +id PK
        +day_number
    }
    class Fare {
        +id PK
        +cabin_category
        +grade_name
        +currency
        +current_price
        +current_price_per_night
        +historical_low
        +historical_median
        +observation_count
    }
    class FareObservation {
        +id PK
        +recorded_at
        +price
        +price_per_night
    }
    class CustomUser {
        +id PK
        +email
        +plan
        +stripe_customer_id
        +stripe_subscription_id
    }
    class UserCruisePreference {
        +id PK
        +departure_month: CharField(7, blank, default="")
        +cruise_line
        +preferred_ships
        +departure_port
        +destination_port
        +must_pass_ports
        +currency
        +target_min
        +target_max
    }
    class Booking {
        +id PK
        +booking_reference
        +guests_count
        +price_per_person
        +total_amount
        +currency
        +status
    }
    class PriceAlert {
        +id PK
        +target_price
        +currency
        +is_active
        +last_notified_price
        +last_notified_at
    }
    class PreferenceAlertLog {
        +id PK
        +notified_price
        +currency
        +sent_at
    }

    CruiseLine "1" --> "0..*" Ship : operates
    CruiseLine "1" --> "0..*" Sailing : offers
    Ship "1" --> "0..*" Sailing : sails
    Port "1" --> "0..*" Sailing : departure port
    Port "0..1" --> "0..*" Sailing : end port
    Sailing "0..*" --> "0..*" Port : ports of call
    Sailing "1" *-- "0..*" ItineraryDay : has days
    ItineraryDay "0..*" --> "0..*" Port : visits
    Sailing "1" *-- "0..*" Fare : has fares
    Fare "1" *-- "0..*" FareObservation : price history
    CustomUser "1" --> "0..1" UserCruisePreference : preferences
    CustomUser "1" --> "0..*" Booking : makes
    Fare "1" --> "0..*" Booking : booked fare
    CustomUser "1" --> "0..*" PriceAlert : creates
    Sailing "1" --> "0..*" PriceAlert : watched sailing
    Fare "0..1" --> "0..*" PriceAlert : optional watched fare
    CustomUser "1" --> "0..*" PreferenceAlertLog : receives
    Sailing "1" --> "0..*" PreferenceAlertLog : matched sailing
```

`CustomUser` extends Django's `AbstractUser`. Fare and itinerary day children
are deleted with their parent; bookings protect their fare, and sailing ports
are many-to-many associations.

New user preferences have no preselected departure month. The dashboard applies
that filter only when the user has set one.

## Request and user flow

```mermaid
flowchart TD
    visitor[Visitor or signed-in user] --> browser[Browser request]
    browser --> router[config URL router]
    router -->|/tracker/| tracker[Tracker views]
    router -->|/trips/| trips[Trip views]
    router -->|/users/ or /accounts/| users[User and allauth views]

    tracker --> search[Search, filter, compare, or view sailing]
    trips --> drops[View price drops]
    users --> auth{Authenticated?}
    auth -->|No| sign_in[Sign in or register]
    sign_in --> auth
    auth -->|Yes| account[Dashboard, preferences, bookings, alerts]
    account --> dashboard[Filter future sailings by saved preferences]
    dashboard -->|Matches found| show_matches[Show up to five matching sailings]
    dashboard -->|No matches| fallback[Show up to five upcoming sailings without preference filters]

    search --> db[(PostgreSQL)]
    drops --> db
    account --> db
    dashboard --> db
    fallback --> db
    show_matches --> db
    db --> response[Render template or return JSON]
    response --> browser

    search --> choose{Choose fare?}
    choose -->|Book| create_booking[Create confirmed Booking]
    create_booking --> db
    create_booking --> cruise_email[Email cruise line booking contact]
    cruise_email --> account
    choose -->|Track price| create_alert[Create or update PriceAlert]
    create_alert --> db

    account -->|Upgrade to Pro| stripe[Stripe Checkout]
    stripe -->|checkout.session.completed webhook| update_plan[Set user plan to PRO]
    update_plan --> db
```

## Data ingestion and alert flow

```mermaid
flowchart LR
    ingest[Run ingest_cruise_v2 command] --> api[Cruise Price Check API]
    api -->|ships, sailings, fares, itinerary details| upsert[Upsert catalog and current fares]
    upsert --> db[(PostgreSQL)]

    alert_cmd[Run send_price_alerts command] --> read[Read active alerts and saved preferences]
    db --> read
    read --> evaluate{Current price meets<br/>alert or preference target?}
    evaluate -->|No| done[No notification]
    evaluate -->|Yes| email[Send email]
    email -->|Specific alert| update_alert[Update last notified price and time]
    email -->|Preference match| write_log[Create or update preference alert log]
    update_alert --> db
    write_log --> db
```

The management commands do not configure a scheduler; invoke them manually or
schedule them through the deployment environment.
