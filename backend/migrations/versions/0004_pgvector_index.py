"""Add PostgreSQL pgvector storage for indexed document chunks."""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0004_pgvector_index"
down_revision = "0003_document_chunks"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column(
        "document_chunks",
        sa.Column("embedding_vector", sa.JSON().with_variant(Vector(256), "postgresql"), nullable=True),
    )


def downgrade():
    op.drop_column("document_chunks", "embedding_vector")
