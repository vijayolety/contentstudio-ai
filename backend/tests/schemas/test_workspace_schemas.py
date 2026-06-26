"""
Pydantic validation tests for workspace schemas.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestWorkspaceCreate:
    def test_valid_create(self):
        from app.schemas.workspace import WorkspaceCreate
        req = WorkspaceCreate(name="My Workspace", slug="my-workspace")
        assert req.name == "My Workspace"
        assert req.slug == "my-workspace"

    def test_name_cannot_be_empty(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="", slug="valid-slug")

    def test_slug_cannot_be_empty(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="Valid Name", slug="")

    def test_slug_must_be_lowercase_alphanumeric_hyphens(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="Test", slug="Has Spaces")

    def test_slug_with_underscores_invalid(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="Test", slug="has_underscores")

    def test_slug_with_uppercase_invalid(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="Test", slug="HasUppercase")

    def test_slug_numbers_allowed(self):
        from app.schemas.workspace import WorkspaceCreate
        req = WorkspaceCreate(name="Workspace 2", slug="workspace-2")
        assert req.slug == "workspace-2"

    def test_name_max_255_chars(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="A" * 256, slug="valid-slug")

    def test_slug_max_255_chars(self):
        from app.schemas.workspace import WorkspaceCreate
        with pytest.raises(ValidationError):
            WorkspaceCreate(name="Valid", slug="a" * 256)


class TestWorkspaceUpdate:
    def test_all_fields_optional(self):
        from app.schemas.workspace import WorkspaceUpdate
        req = WorkspaceUpdate()
        assert req.name is None
        assert req.settings is None

    def test_name_update(self):
        from app.schemas.workspace import WorkspaceUpdate
        req = WorkspaceUpdate(name="New Name")
        assert req.name == "New Name"

    def test_settings_update_dict(self):
        from app.schemas.workspace import WorkspaceUpdate
        req = WorkspaceUpdate(settings={"theme": "dark", "notifications": True})
        assert req.settings["theme"] == "dark"

    def test_name_cannot_be_empty_when_provided(self):
        from app.schemas.workspace import WorkspaceUpdate
        with pytest.raises(ValidationError):
            WorkspaceUpdate(name="")


class TestWorkspaceResponse:
    def test_from_attributes_config(self):
        from app.schemas.workspace import WorkspaceResponse
        assert WorkspaceResponse.model_config.get("from_attributes") is True

    def test_member_response_from_attributes(self):
        from app.schemas.workspace import WorkspaceMemberResponse
        assert WorkspaceMemberResponse.model_config.get("from_attributes") is True
