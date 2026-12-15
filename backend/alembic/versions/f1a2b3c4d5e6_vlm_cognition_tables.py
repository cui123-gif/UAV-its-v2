"""VLM cognition tables: ai_judgements, ai_judgement_candidates, hard_examples.

Revision ID: f1a2b3c4d5e6
Revises: a62df6c4bd95
"""
from alembic import op
import sqlalchemy as sa

revision = "f1a2b3c4d5e6"
down_revision = "a62df6c4bd95"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_judgement_candidates",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("image_id", sa.BigInteger, nullable=False),
        sa.Column("detection_id", sa.BigInteger, nullable=True),
        sa.Column("video_job_id", sa.BigInteger, nullable=True),
        sa.Column("frame_index", sa.Integer, nullable=True),
        sa.Column("conf_low", sa.DECIMAL(5, 4), nullable=True),
        sa.Column("conf_high", sa.DECIMAL(5, 4), nullable=True),
        sa.Column("sample_interval_seconds", sa.DECIMAL(6, 2), nullable=True),
        sa.Column("roi_bbox", sa.String(100), nullable=True),
        sa.Column("roi_checksum", sa.String(64), nullable=False),
        sa.Column("context_json", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["image_id"], ["images.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["detection_id"], ["detections.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["video_job_id"], ["video_inspection_jobs.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_ai_judgement_candidates_source", "ai_judgement_candidates", ["source"])
    op.create_index("ix_ai_judgement_candidates_image_id", "ai_judgement_candidates", ["image_id"])
    op.create_index("uq_ai_judgement_candidates_roi_checksum", "ai_judgement_candidates",
                    ["roi_checksum"], unique=True)

    op.create_table(
        "ai_judgements",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("image_id", sa.BigInteger, nullable=False),
        sa.Column("detection_id", sa.BigInteger, nullable=True),
        sa.Column("candidate_id", sa.BigInteger, nullable=True),
        sa.Column("model_id", sa.String(80), nullable=True),
        sa.Column("model_version_id", sa.BigInteger, nullable=True),
        sa.Column("prompt_version", sa.String(20), nullable=True),
        sa.Column("is_disease", sa.Boolean, nullable=True),
        sa.Column("cls", sa.String(30), nullable=True),
        sa.Column("severity_hint", sa.String(50), nullable=True),
        sa.Column("evidence", sa.Text, nullable=True),
        sa.Column("confidence", sa.DECIMAL(5, 4), nullable=True),
        sa.Column("is_decidable", sa.Boolean, nullable=False, server_default=sa.text("1")),
        sa.Column("status", sa.String(20), nullable=False, server_default="judged"),
        sa.Column("latency_ms", sa.Integer, nullable=True),
        sa.Column("token_usage", sa.Integer, nullable=True),
        sa.Column("audit_trail", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["image_id"], ["images.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["detection_id"], ["detections.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["candidate_id"], ["ai_judgement_candidates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_ai_judgements_image_id", "ai_judgements", ["image_id"])
    op.create_index("ix_ai_judgements_detection_id", "ai_judgements", ["detection_id"])
    op.create_index("ix_ai_judgements_model_id", "ai_judgements", ["model_id"])
    op.create_index("ix_ai_judgements_status", "ai_judgements", ["status"])
    op.create_index("ix_ai_judgements_created_at", "ai_judgements", ["created_at"])

    op.create_table(
        "hard_examples",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("detection_id", sa.BigInteger, nullable=True),
        sa.Column("vlm_judgement_id", sa.BigInteger, nullable=True),
        sa.Column("vlm_cls", sa.String(30), nullable=True),
        sa.Column("vlm_level", sa.Integer, nullable=True),
        sa.Column("human_cls", sa.String(30), nullable=True),
        sa.Column("human_level", sa.Integer, nullable=True),
        sa.Column("diff_type", sa.String(20), nullable=False, server_default="class_diff"),
        sa.Column("annotate_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("reviewer_id", sa.BigInteger, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["detection_id"], ["detections.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vlm_judgement_id"], ["ai_judgements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_hard_examples_detection_id", "hard_examples", ["detection_id"])
    op.create_index("ix_hard_examples_annotate_status", "hard_examples", ["annotate_status"])
    op.create_index("ix_hard_examples_diff_type", "hard_examples", ["diff_type"])

    op.add_column("model_versions",
                  sa.Column("long_tail_classes", sa.Text, nullable=True))

    with op.batch_alter_table("assessments") as batch_op:
        batch_op.alter_column("source",
                              existing_type=sa.String(10), type_=sa.String(20),
                              existing_nullable=True, existing_server_default="auto")


def downgrade() -> None:
    with op.batch_alter_table("assessments") as batch_op:
        batch_op.alter_column("source",
                              existing_type=sa.String(20), type_=sa.String(10),
                              existing_nullable=True, existing_server_default="auto")
    op.drop_column("model_versions", "long_tail_classes")

    op.drop_index("ix_hard_examples_diff_type", table_name="hard_examples")
    op.drop_index("ix_hard_examples_annotate_status", table_name="hard_examples")
    op.drop_index("ix_hard_examples_detection_id", table_name="hard_examples")
    op.drop_table("hard_examples")

    op.drop_index("ix_ai_judgements_created_at", table_name="ai_judgements")
    op.drop_index("ix_ai_judgements_status", table_name="ai_judgements")
    op.drop_index("ix_ai_judgements_model_id", table_name="ai_judgements")
    op.drop_index("ix_ai_judgements_detection_id", table_name="ai_judgements")
    op.drop_index("ix_ai_judgements_image_id", table_name="ai_judgements")
    op.drop_table("ai_judgements")

    op.drop_index("uq_ai_judgement_candidates_roi_checksum", table_name="ai_judgement_candidates")
    op.drop_index("ix_ai_judgement_candidates_image_id", table_name="ai_judgement_candidates")
    op.drop_index("ix_ai_judgement_candidates_source", table_name="ai_judgement_candidates")
    op.drop_table("ai_judgement_candidates")