"""
Pydantic validation tests for project schemas.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestProjectCreate:
    def test_valid_create(self):
        from app.schemas.project import ProjectCreate
        req = ProjectCreate(name="My Campaign", description="A test project")
        assert req.name == "My Campaign"
        assert req.description == "A test project"

    def test_description_is_optional(self):
        from app.schemas.project import ProjectCreate
        req = ProjectCreate(name="Minimal Project")
        assert req.description is None

    def test_name_cannot_be_empty(self):
        from app.schemas.project import ProjectCreate
        with pytest.raises(ValidationError):
            ProjectCreate(name="")

    def test_name_max_255_chars(self):
        from app.schemas.project import ProjectCreate
        with pytest.raises(ValidationError):
            ProjectCreate(name="X" * 256)

    def test_name_exactly_255_chars_allowed(self):
        from app.schemas.project import ProjectCreate
        req = ProjectCreate(name="A" * 255)
        assert len(req.name) == 255


class TestProjectUpdate:
    def test_all_fields_optional(self):
        from app.schemas.project import ProjectUpdate
        req = ProjectUpdate()
        assert req.name is None
        assert req.description is None
        assert req.status is None
        assert req.canvas_data is None
        assert req.current_stage is None

    def test_partial_update_name_only(self):
        from app.schemas.project import ProjectUpdate
        req = ProjectUpdate(name="New Name")
        assert req.name == "New Name"
        assert req.status is None

    def test_name_cannot_be_empty_string_when_provided(self):
        from app.schemas.project import ProjectUpdate
        with pytest.raises(ValidationError):
            ProjectUpdate(name="")

    def test_canvas_data_is_dict(self):
        from app.schemas.project import ProjectUpdate
        req = ProjectUpdate(canvas_data={"topic": "AI", "tone": "professional"})
        assert req.canvas_data["topic"] == "AI"

    def test_current_stage_is_int(self):
        from app.schemas.project import ProjectUpdate
        req = ProjectUpdate(current_stage=3)
        assert req.current_stage == 3


class TestProjectResponse:
    def test_from_attributes_config(self):
        from app.schemas.project import ProjectResponse
        assert ProjectResponse.model_config.get("from_attributes") is True
