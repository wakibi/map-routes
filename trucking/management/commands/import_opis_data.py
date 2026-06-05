import csv
from argparse import ArgumentParser
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from trucking.models import TruckStopPrice


class Command(BaseCommand):
    help = """
    Import truck stop prices from a CSV file
    python manage.py import_opis_data trucking/data/fuel-prices-for-be-assessment.csv
    
    """

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "csv_file",
            type=str,
            help="Path to CSV file",
        )

        parser.add_argument(
            "--truncate",
            action="store_true",
            help="Delete existing records before import",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        csv_file = options["csv_file"]

        if options["truncate"]:
            self.stdout.write("Deleting existing records...")
            TruckStopPrice.objects.all().delete()

        created = 0
        updated = 0

        try:
            with open(csv_file, newline="", encoding="utf-8") as f:
                reader = csv.reader(f)

                # Skip header row.
                next(reader, None)

                for row_num, row in enumerate(reader, start=2):
                    if len(row) < 7:
                        self.stderr.write(
                            f"Skipping row {row_num}: insufficient columns"
                        )
                        continue

                    (
                        truckstop_id,
                        truckstop_name,
                        address,
                        city,
                        state,
                        rack_id,
                        retail_price,
                    ) = row[:7]

                    obj, was_created = (
                        TruckStopPrice.objects.update_or_create(
                            truckstop_id=truckstop_id.strip(),
                            rack_id=rack_id.strip(),
                            defaults={
                                "truckstop_name": truckstop_name.strip(),
                                "address": address.strip(),
                                "city": city.strip(),
                                "state": state.strip().upper(),
                                "retail_price": Decimal(retail_price),
                            },
                        )
                    )

                    if was_created:
                        created += 1
                    else:
                        updated += 1

        except FileNotFoundError:
            raise CommandError(
                f"File does not exist: {csv_file}"
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Import complete. "
                f"Created: {created}, "
                f"Updated: {updated}"
            )
        )