"""Persist normalized per-page extraction results."""
from alembic import op
import sqlalchemy as sa

revision = "0002_page_extractions"
down_revision = "0001_documents"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("extraction_status", sa.String(30), nullable=False, server_default="pending"))
    op.create_table(
        "page_extractions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("page_type", sa.String(20), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("blocks", sa.JSON(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("character_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("image_coverage", sa.Float(), nullable=False, server_default="0"),
        sa.Column("ocr_status", sa.String(30), nullable=False, server_default="not_needed"),
        sa.Column("ocr_engine", sa.String(50), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("document_id", "page_number", name="uq_page_extractions_document_page"),
    )
    op.create_index("ix_page_extractions_document_id", "page_extractions", ["document_id"])


def downgrade():
    op.drop_index("ix_page_extractions_document_id", table_name="page_extractions")
    op.drop_table("page_extractions")
    op.drop_column("documents", "extraction_status")
