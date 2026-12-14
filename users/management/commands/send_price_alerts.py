from decimal import Decimal
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db.models import Min, Q
from django.utils import timezone
from tracker.models import Sailing
from users.currency_utils import CURRENCY_SYMBOLS, convert_price
from users.models import PreferenceAlertLog, PriceAlert, UserCruisePreference


class Command(BaseCommand):
    help = "Sends emails for triggered PriceAlerts and matching UserCruisePreferences."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview emails without sending or updating the database.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        today = timezone.now().date()

        alert_emails = self._process_price_alerts(today, dry_run)
        pref_emails = self._process_preference_matches(today, dry_run)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. PriceAlert emails: {alert_emails} | Preference match emails: {pref_emails}"
            )
        )

    # ------------------------------------------------------------------
    # 1. Specific Sailing PriceAlerts (PriceAlert.target_price)
    # ------------------------------------------------------------------
    def _process_price_alerts(self, today, dry_run):
        active_alerts = (
            PriceAlert.objects.filter(
                is_active=True,
                sailing__departure_date__gte=today,
            )
            .select_related("user", "sailing", "sailing__ship", "sailing__cruise_line", "fare")
            .prefetch_related("sailing__fares")
        )

        sent = 0
        for alert in active_alerts:
            if not alert.user.email:
                continue

            if alert.fare and alert.fare.current_price is not None:
                current_price = alert.fare.current_price
                fare_currency = alert.fare.currency
                cabin_label = f"{alert.fare.get_cabin_category_display()} ({alert.fare.grade_name})"
            else:
                lowest = (
                    alert.sailing.fares.filter(current_price__isnull=False)
                    .order_by("current_price")
                    .first()
                )
                current_price = lowest.current_price if lowest else None
                fare_currency = lowest.currency if lowest else alert.currency
                cabin_label = (
                    f"Any Cabin (Lowest: {lowest.get_cabin_category_display()})"
                    if lowest
                    else "Any Cabin"
                )

            if current_price is None:
                continue

            # Ensure current_price is in alert.currency before comparing to alert.target_price
            comparable_price = convert_price(
                current_price, from_currency=fare_currency, to_currency=alert.currency
            )

            if comparable_price > alert.target_price:
                continue

            # Skip if already notified at this price or lower
            if (
                alert.last_notified_price is not None
                and comparable_price >= alert.last_notified_price
            ):
                continue

            prefs = UserCruisePreference.objects.filter(user=alert.user).first()
            user_currency = prefs.currency if prefs and prefs.currency else alert.currency
            symbol = CURRENCY_SYMBOLS.get(user_currency, f"{user_currency} ")

            display_current = convert_price(
                comparable_price, from_currency=alert.currency, to_currency=user_currency
            )
            display_target = convert_price(
                alert.target_price, from_currency=alert.currency, to_currency=user_currency
            )

            sailing = alert.sailing
            subject = f"Price Drop Alert: {sailing.ship.name} is now {symbol}{display_current:,.2f}!"
            body = (
                f"Hi {alert.user.first_name or alert.user.username},\n\n"
                f"A cruise you're tracking has hit your target price:\n\n"
                f"Ship: {sailing.ship.name} ({sailing.cruise_line.name})\n"
                f"Itinerary: {sailing.nights}-Night {sailing.itinerary_name or sailing.destination_raw}\n"
                f"Departure: {sailing.departure_date:%b %d, %Y}\n"
                f"Cabin: {cabin_label}\n"
                f"Current Price: {symbol}{display_current:,.2f}\n"
                f"Your Target: {symbol}{display_target:,.2f}\n"
            )

            if dry_run:
                self.stdout.write(f"[DRY RUN] PriceAlert -> {alert.user.email}: {subject}")
                sent += 1
                continue

            send_mail(
                subject=subject,
                message=body,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", settings.EMAIL_HOST_USER),
                recipient_list=[alert.user.email],
                fail_silently=False,
            )
            alert.last_notified_price = comparable_price
            alert.last_notified_at = timezone.now()
            alert.save(update_fields=["last_notified_price", "last_notified_at"])
            sent += 1

        return sent

    # ------------------------------------------------------------------
    # 2. Dashboard Preference Matches (target_min / target_max)
    # ------------------------------------------------------------------
    def _process_preference_matches(self, today, dry_run):
        # Only check users who set a target_max (or target_min)
        prefs_qs = UserCruisePreference.objects.filter(
            Q(target_max__isnull=False) | Q(target_min__isnull=False),
            user__is_active=True,
        ).select_related("user")

        sent = 0
        for prefs in prefs_qs:
            if not prefs.user.email:
                continue

            qs = (
                Sailing.objects.filter(departure_date__gte=today)
                .select_related("cruise_line", "ship", "departure_port")
                .prefetch_related("fares")
            )

            if prefs.departure_month and "-" in prefs.departure_month:
                try:
                    y_str, m_str = prefs.departure_month.split("-", 1)
                    qs = qs.filter(
                        departure_date__year=int(y_str),
                        departure_date__month=int(m_str),
                    )
                except ValueError:
                    pass

            if prefs.cruise_line and prefs.cruise_line != "All Cruise Lines":
                qs = qs.filter(
                    Q(cruise_line__slug__iexact=prefs.cruise_line)
                    | Q(cruise_line__name__icontains=prefs.cruise_line)
                )

            if prefs.preferred_ships:
                ship_q = Q()
                for term in [s.strip() for s in prefs.preferred_ships.split(",") if s.strip()]:
                    ship_q |= Q(ship__name__icontains=term)
                if ship_q:
                    qs = qs.filter(ship_q)

            if prefs.departure_port:
                qs = qs.filter(departure_port__name__icontains=prefs.departure_port)

            if prefs.destination_port:
                qs = qs.filter(
                    Q(destination_raw__icontains=prefs.destination_port)
                    | Q(itinerary_name__icontains=prefs.destination_port)
                    | Q(ports__name__icontains=prefs.destination_port)
                )

            if prefs.must_pass_ports:
                for waypoint in [p.strip() for p in prefs.must_pass_ports.split(",") if p.strip()]:
                    qs = qs.filter(ports__name__icontains=waypoint)

            # Evaluate prices in the user's preferred currency (prefs.currency)
            new_matches = []
            symbol = CURRENCY_SYMBOLS.get(prefs.currency, f"{prefs.currency} ")

            for sailing in qs.distinct()[:50]:
                lowest_fare = (
                    sailing.fares.filter(current_price__isnull=False)
                    .order_by("current_price")
                    .first()
                )
                if not lowest_fare:
                    continue

                converted_price = convert_price(
                    lowest_fare.current_price,
                    from_currency=lowest_fare.currency,
                    to_currency=prefs.currency,
                )

                if prefs.target_min is not None and converted_price < prefs.target_min:
                    continue
                if prefs.target_max is not None and converted_price > prefs.target_max:
                    continue

                # Check if already notified for this sailing (unless price dropped lower)
                log = PreferenceAlertLog.objects.filter(user=prefs.user, sailing=sailing).first()
                if log and converted_price >= log.notified_price:
                    continue

                new_matches.append((sailing, converted_price))

            if not new_matches:
                continue

            # Send one digest email per user for all newly matched sailings
            lines = []
            for sailing, price in new_matches:
                lines.append(
                    f"- {sailing.ship.name} ({sailing.cruise_line.name}) | "
                    f"{sailing.nights}-Night {sailing.itinerary_name or sailing.destination_raw} | "
                    f"Departs {sailing.departure_date:%b %d, %Y} | "
                    f"From {symbol}{price:,.2f}"
                )

            target_desc = []
            if prefs.target_max is not None:
                target_desc.append(f"Max: {symbol}{prefs.target_max:,.2f}")

            subject = f"Bussola Alert: {len(new_matches)} Cruise(s) Match Your Target Price"
            body = (
                f"Hi {prefs.user.first_name or prefs.user.username},\n\n"
                f"We found {len(new_matches)} cruise(s) matching your dashboard preferences "
                f"({', '.join(target_desc)}):\n\n"
                + "\n".join(lines)
                + "\n\nLog in to your Bussola dashboard to view full cabin pricing and book.\n"
            )

            if dry_run:
                self.stdout.write(f"[DRY RUN] PrefMatch -> {prefs.user.email}: {subject}\n{body}")
                sent += 1
                continue

            send_mail(
                subject=subject,
                message=body,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", settings.EMAIL_HOST_USER),
                recipient_list=[prefs.user.email],
                fail_silently=False,
            )

            for sailing, price in new_matches:
                PreferenceAlertLog.objects.update_or_create(
                    user=prefs.user,
                    sailing=sailing,
                    defaults={"notified_price": price, "currency": prefs.currency},
                )

            sent += 1  # Outdented: 1 per email sent, not per sailing

        return sent  # Outdented: runs after the entire prefs_qs loop finishes
