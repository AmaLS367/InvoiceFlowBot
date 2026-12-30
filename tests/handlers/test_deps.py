from __future__ import annotations

import pytest

from backend.core.container import AppContainer
from backend.handlers.deps import get_container, get_draft_service, get_invoice_service
from backend.services.draft_service import DraftService
from backend.services.invoice_service import InvoiceService


def test_get_invoice_service():
    """Test get_invoice_service function."""
    from backend.config import Settings
    from tests.fakes.fake_ocr import FakeOcr, make_fake_ocr_extractor
    from tests.fakes.fake_storage import (
        FakeStorage,
        make_fake_delete_draft_func,
        make_fake_fetch_invoices_func,
        make_fake_load_draft_func,
        make_fake_save_draft_func,
        make_fake_save_invoice_func,
    )

    container = AppContainer(
        config=Settings(),  # type: ignore[call-arg]
        ocr_extractor=make_fake_ocr_extractor(fake_ocr=FakeOcr()),
        save_invoice_func=make_fake_save_invoice_func(fake_storage=FakeStorage()),
        fetch_invoices_func=make_fake_fetch_invoices_func(fake_storage=FakeStorage()),
        load_draft_func=make_fake_load_draft_func(fake_storage=FakeStorage()),
        save_draft_func=make_fake_save_draft_func(fake_storage=FakeStorage()),
        delete_draft_func=make_fake_delete_draft_func(fake_storage=FakeStorage()),
    )

    service = get_invoice_service(container)
    assert isinstance(service, InvoiceService)


def test_get_draft_service():
    """Test get_draft_service function."""
    from backend.config import Settings
    from tests.fakes.fake_ocr import FakeOcr, make_fake_ocr_extractor
    from tests.fakes.fake_storage import (
        FakeStorage,
        make_fake_delete_draft_func,
        make_fake_fetch_invoices_func,
        make_fake_load_draft_func,
        make_fake_save_draft_func,
        make_fake_save_invoice_func,
    )

    container = AppContainer(
        config=Settings(),  # type: ignore[call-arg]
        ocr_extractor=make_fake_ocr_extractor(fake_ocr=FakeOcr()),
        save_invoice_func=make_fake_save_invoice_func(fake_storage=FakeStorage()),
        fetch_invoices_func=make_fake_fetch_invoices_func(fake_storage=FakeStorage()),
        load_draft_func=make_fake_load_draft_func(fake_storage=FakeStorage()),
        save_draft_func=make_fake_save_draft_func(fake_storage=FakeStorage()),
        delete_draft_func=make_fake_delete_draft_func(fake_storage=FakeStorage()),
    )

    service = get_draft_service(container)
    assert isinstance(service, DraftService)


def test_get_container():
    """Test get_container function."""
    from backend.config import Settings

    container = AppContainer(config=Settings())  # type: ignore[call-arg]
    data = {"container": container}

    result = get_container(data)
    assert result is container
    assert isinstance(result, AppContainer)


def test_get_container_rejects_wrong_type():
    """A wrong object under the container key fails with a clear error."""
    with pytest.raises(TypeError, match="Expected AppContainer, got str"):
        get_container({"container": "not a container"})
