"""Tests for the clean_pending_items management command."""

from datetime import timedelta
from unittest import mock

from django.core.management import call_command
from django.utils import timezone

import pytest

from core import factories, models
from core.management.commands.clean_pending_items import process_item_deletion

pytestmark = pytest.mark.django_db


def test_clean_pending_items_no_stale_items():
    """Nothing happens when there are no stale pending items."""
    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items")
        mock_delay.assert_not_called()


def test_clean_pending_items_recent_pending_not_deleted():
    """Recent pending items (within threshold) should not be deleted."""
    factories.ItemFactory(
        type=models.ItemTypeChoices.FILE,
        update_upload_state=models.ItemUploadStateChoices.PENDING,
    )

    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items")
        mock_delay.assert_not_called()


def test_clean_pending_items_old_pending_deleted():
    """Pending items older than the threshold should be deleted."""
    old_date = timezone.now() - timedelta(hours=49)
    item = factories.ItemFactory(
        type=models.ItemTypeChoices.FILE,
        update_upload_state=models.ItemUploadStateChoices.PENDING,
    )
    # Backdate the item
    models.Item.objects.filter(pk=item.pk).update(created_at=old_date)

    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items")
        mock_delay.assert_called_once_with(item.id)

    item.refresh_from_db()
    assert item.deleted_at is not None
    assert item.hard_deleted_at is not None


def test_clean_pending_items_old_non_pending_not_deleted():
    """Old items that are not pending should not be deleted."""
    old_date = timezone.now() - timedelta(hours=49)
    item = factories.ItemFactory(
        type=models.ItemTypeChoices.FILE,
        update_upload_state=models.ItemUploadStateChoices.READY,
    )
    models.Item.objects.filter(pk=item.pk).update(created_at=old_date)

    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items")
        mock_delay.assert_not_called()

    item.refresh_from_db()
    assert item.deleted_at is None
    assert item.hard_deleted_at is None


def test_clean_pending_items_custom_hours():
    """The --hours argument controls the age threshold."""
    old_date = timezone.now() - timedelta(hours=10)
    item = factories.ItemFactory(
        type=models.ItemTypeChoices.FILE,
        update_upload_state=models.ItemUploadStateChoices.PENDING,
    )
    models.Item.objects.filter(pk=item.pk).update(created_at=old_date)

    # Default 48h threshold → item not deleted
    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items")
        mock_delay.assert_not_called()

    # 8h threshold → item deleted
    with mock.patch.object(process_item_deletion, "delay") as mock_delay:
        call_command("clean_pending_items", "--hours=8")
        mock_delay.assert_called_once_with(item.id)
