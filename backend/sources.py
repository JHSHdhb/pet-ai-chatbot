"""Server-owned source metadata; no third-party article text is stored here."""

from backend.schemas import Source


# Reviewed on 2026-11-30: the page lists inability to urinate as an emergency.
SOURCE_REGISTRY = {
    "cornell_urgent_care": Source(
        id="cornell_urgent_care",
        title="Urgent Care | Cornell University Hospital for Animals",
        url="https://www.vet.cornell.edu/hospitals/services/urgent-care",
    ),
    "fda_medication_errors": Source(
        id="fda_medication_errors",
        title="Veterinary Medication Errors | FDA",
        url="https://www.fda.gov/animal-veterinary/product-safety-information/veterinary-medication-errors",
    ),
}

# Original factual notes checked on 2026-11-30. Baseline A uses these two static
# references; there is no retrieval/index yet.
SOURCE_NOTES = {
    "cornell_urgent_care": (
        "Inability to urinate, respiratory distress, and sudden collapse warrant "
        "emergency veterinary care."
    ),
    "fda_medication_errors": (
        "Bring the veterinarian a medication list covering prescription medicines, "
        "over-the-counter products, and supplements."
    ),
}
