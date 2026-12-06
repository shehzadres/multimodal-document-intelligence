"""Persist page-aware retrieval chunks and local feature vectors."""
from alembic import op
import sqlalchemy as sa

revision = "0003_document_chunks"
down_revision = "0002_page_extractions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_extraction_id", sa.Uuid(as_uuid=True), sa.ForeignKey("page_extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("end_char", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_type", sa.String(30), nullable=False, server_default="native"),
        sa.Column("bbox", sa.JSON(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_document_index"),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.create_index("ix_document_chunks_page_extraction_id", "document_chunks", ["page_extraction_id"])
    op.create_index("ix_document_chunks_page_number", "document_chunks", ["page_number"])


def downgrade():
    op.drop_index("ix_document_chunks_page_number", table_name="document_chunks")
    op.drop_index("ix_document_chunks_page_extraction_id", table_name="document_chunks")
    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.drop_table("document_chunks")
