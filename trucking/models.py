from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

# Create your models here.
class AuditModel(models.Model):
    """
    Abstract base model for auditing.
    """

    id = models.AutoField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(class)s_created",
    )

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(class)s_updated",
    )

    class Meta:
        abstract = True


class TruckStopPrice(AuditModel):
    truckstop_id = models.CharField(
        max_length=50,
        db_index=True,
    )

    truckstop_name = models.CharField(
        max_length=255,
    )

    address = models.CharField(
        max_length=255,
    )

    city = models.CharField(
        max_length=100,
    )

    state = models.CharField(
        max_length=2,
        help_text="Two-letter US state abbreviation",
    )

    rack_id = models.CharField(
        max_length=50,
        db_index=True,
    )

    retail_price = models.DecimalField(
        max_digits=10,
        decimal_places=8,
        validators=[MinValueValidator(Decimal("0.000"))],
    )

    class Meta:
        db_table = "truckstop_prices"
        indexes = [
            models.Index(fields=["truckstop_id"]),
            models.Index(fields=["state", "city"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["truckstop_id"],
                name="unique_truckstop_id",
            )
        ]

    def __str__(self):
        return (
            f"{self.truckstop_name} "
            f"({self.city}, {self.state}) - "
            f"{self.retail_price}"
        )
