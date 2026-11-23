"""Seed simulated residents for the JiraniNet demonstration."""

from sqlalchemy.orm import Session

from backend.models.resident import Resident


DEMO_RESIDENTS = [
    {
        "resident_session_id": "demo_resident_001",
        "display_name": "Demo Resident 1",
    },
    {
        "resident_session_id": "demo_resident_002",
        "display_name": "Demo Resident 2",
    },
    {
        "resident_session_id": "demo_resident_003",
        "display_name": "Demo Resident 3",
    },
    {
        "resident_session_id": "demo_resident_004",
        "display_name": "Demo Resident 4",
    },
    {
        "resident_session_id": "demo_resident_005",
        "display_name": "Demo Resident 5",
    },
    {
        "resident_session_id": "demo_resident_006",
        "display_name": "Demo Resident 6",
    },
]


def seed_residents(db: Session) -> list[Resident]:
    """
    Create demo residents if they do not already exist.

    Existing residents are preserved to avoid duplicate identities.
    """

    residents = []

    for data in DEMO_RESIDENTS:
        resident = (
            db.query(Resident)
            .filter(
                Resident.resident_session_id
                == data["resident_session_id"]
            )
            .first()
        )

        if resident is None:
            resident = Resident(
                resident_session_id=data["resident_session_id"],
                display_name=data["display_name"],
                is_demo=True,
            )
            db.add(resident)
            db.flush()

        residents.append(resident)

    return residents
