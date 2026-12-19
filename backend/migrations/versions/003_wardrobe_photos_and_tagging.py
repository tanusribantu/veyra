"""Add image_path, image_thumb_path, secondary_color, and tagging metadata to wardrobe_items table.

Revision ID: 003_wardrobe_photos_and_tagging
Revises: 002_add_styling_lane
Create Date: 2026-10-15 12:00:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '003_wardrobe_photos_and_tagging'
down_revision: Union[str, Sequence[str], None] = '002_add_styling_lane'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade database schema idempotently without data loss."""
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if 'wardrobe_items' in insp.get_table_names():
        existing_cols = [c['name'] for c in insp.get_columns('wardrobe_items')]
        with op.batch_alter_table('wardrobe_items', schema=None) as batch_op:
            if 'image_path' not in existing_cols:
                batch_op.add_column(sa.Column('image_path', sa.String(length=256), nullable=True))
            if 'image_thumb_path' not in existing_cols:
                batch_op.add_column(sa.Column('image_thumb_path', sa.String(length=256), nullable=True))
            if 'secondary_color' not in existing_cols:
                batch_op.add_column(sa.Column('secondary_color', sa.String(length=32), nullable=True))
            if 'suggested_tags' not in existing_cols:
                batch_op.add_column(sa.Column('suggested_tags', sa.JSON(), nullable=True))
            if 'confirmed_tags' not in existing_cols:
                batch_op.add_column(sa.Column('confirmed_tags', sa.JSON(), nullable=True))
            if 'tagging_metadata' not in existing_cols:
                batch_op.add_column(sa.Column('tagging_metadata', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema safely."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if 'wardrobe_items' in insp.get_table_names():
        existing_cols = [c['name'] for c in insp.get_columns('wardrobe_items')]
        with op.batch_alter_table('wardrobe_items', schema=None) as batch_op:
            for col in ['tagging_metadata', 'confirmed_tags', 'suggested_tags', 'secondary_color', 'image_thumb_path', 'image_path']:
                if col in existing_cols:
                    batch_op.drop_column(col)
