"""Restated assessments: drop the agents' citizen summary written for the old numbers.

Restatements made before this change kept the Reporter's summary (``field_brief``), which quotes the
superseded result. An assessment whose current narrative came from a restatement
(``model_id = 'deterministic-restatement'``) and that has a restatement row gets the deterministic
summary of its new numbers instead. An assessment the agents explained again after its restatement
has another model id and is left as it is. Data only; the agents' trace is never touched.
"""

from __future__ import annotations

from alembic import op

revision: str = "0014_restated_summaries"
down_revision: str | None = "0013_evidence_verified"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE risk_assessments SET field_brief = NULL "
        "WHERE model_id = 'deterministic-restatement' "
        "AND session_id IN (SELECT session_id FROM restatements)"
    )


def downgrade() -> None:
    pass  # the superseded summaries are not kept anywhere to restore
