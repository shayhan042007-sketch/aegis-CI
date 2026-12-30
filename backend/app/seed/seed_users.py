"""Idempotent synthetic demo account seeder for AEGIS-CI Phase 2."""

import os
from pathlib import Path

from sqlalchemy import select

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.user import ComplainantProfile, User, UserRole

DEMO_ACCOUNTS = [
    {
        "full_name": "Meenakshi Sundaram (Demo Complainant 1)",
        "email": "complainant1@example.test",
        "role": UserRole.COMPLAINANT,
        "phone_number": "+91-90000-00001",
        "env_var": "SEED_COMPLAINANT1_PASSWORD",
        "default_pw": "AegisComp1!2026",
    },
    {
        "full_name": "Karthik Velu (Demo Complainant 2)",
        "email": "complainant2@example.test",
        "role": UserRole.COMPLAINANT,
        "phone_number": "+91-90000-00002",
        "env_var": "SEED_COMPLAINANT2_PASSWORD",
        "default_pw": "AegisComp2!2026",
    },
    {
        "full_name": "Inspector Aravindhan R (IO 1)",
        "email": "io1@example.test",
        "role": UserRole.IO,
        "phone_number": None,
        "env_var": "SEED_IO1_PASSWORD",
        "default_pw": "AegisIo1!2026",
    },
    {
        "full_name": "Sub-Inspector Divya K (IO 2)",
        "email": "io2@example.test",
        "role": UserRole.IO,
        "phone_number": None,
        "env_var": "SEED_IO2_PASSWORD",
        "default_pw": "AegisIo2!2026",
    },
    {
        "full_name": "System Administrator",
        "email": "admin@example.test",
        "role": UserRole.ADMIN,
        "phone_number": None,
        "env_var": "SEED_ADMIN_PASSWORD",
        "default_pw": "AegisAdmin!2026",
    },
]


def seed_demo_users() -> None:
    production = settings.ENVIRONMENT.lower() == "production"
    if production:
        missing_passwords = [
            acct["env_var"] for acct in DEMO_ACCOUNTS if not os.getenv(acct["env_var"])
        ]
        if missing_passwords:
            raise RuntimeError(
                "Production demo-account seeding requires explicit per-account secrets: "
                + ", ".join(missing_passwords)
            )
    db = SessionLocal()
    created_lines: list[str] = []
    try:
        for acct in DEMO_ACCOUNTS:
            existing = db.execute(
                select(User).where(User.email == acct["email"])
            ).scalar_one_or_none()
            if existing is not None:
                continue

            password = os.getenv(acct["env_var"], acct["default_pw"])
            user = User(
                full_name=acct["full_name"],
                email=acct["email"],
                password_hash=hash_password(password),
                role=acct["role"],
                is_active=True,
            )
            db.add(user)
            db.flush()

            if acct["role"] == UserRole.COMPLAINANT and acct["phone_number"]:
                db.add(
                    ComplainantProfile(
                        user_id=user.id,
                        phone_number=acct["phone_number"],
                    )
                )

            record_audit_event(
                db,
                actor_user_id=None,
                action="SEED_DEMO_USER",
                object_type="user",
                object_id=str(user.id),
            )
            if production:
                created_lines.append(f"{acct['role'].value:<12} | {acct['email']} | password supplied by deployment")
            else:
                created_lines.append(f"{acct['role'].value:<12} | {acct['email']} | {password}")

        db.commit()

        if created_lines and not production:
            cred_file = Path(__file__).resolve().parents[3] / "demo_credentials.local.txt"
            header = "# AEGIS-CI Local Synthetic Demo Credentials (DO NOT COMMIT)\n"
            cred_file.write_text(header + "\n".join(created_lines) + "\n", encoding="utf-8")
            print(f"Seeded {len(created_lines)} demo account(s). Credentials written to {cred_file.name}.")
        elif created_lines:
            print(f"Seeded {len(created_lines)} explicitly configured production account(s); secrets were not written to logs or files.")
        else:
            print("All demo accounts already exist. No changes made.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_users()
