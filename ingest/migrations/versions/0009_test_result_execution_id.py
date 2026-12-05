"""add execution_id to test_results for idempotent result uploads

Revises: 0008_incident_details
Create Date: 2026-12-05

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_test_result_execution_id"
down_revision: Union[str, None] = "0008_incident_details"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "test_results",
        sa.Column("execution_id", sa.String(length=128), nullable=True),
    )
    op.create_unique_constraint(
        "uq_test_results_case_execution",
        "test_results",
        ["case_id", "execution_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_test_results_case_execution", "test_results", type_="unique")
    op.drop_column("test_results", "execution_id")
