"""API 路由模块。"""
from fastapi import APIRouter

from backend.api import (
    ai,
    batch_reports,
    classes,
    course_library,
    dimensions,
    export_presets,
    growth,
    import_export,
    logs,
    projects,
    reports,
    scores,
    stage_reports,
    students,
    teachers,
)
from backend.api import settings as settings_api
from backend.api import templates as templates_api

api_router = APIRouter()
api_router.include_router(course_library.router)
api_router.include_router(dimensions.router)
api_router.include_router(export_presets.router)
api_router.include_router(growth.router)
api_router.include_router(scores.router)
api_router.include_router(stage_reports.router)
api_router.include_router(students.router)
api_router.include_router(teachers.router)
api_router.include_router(classes.router)
api_router.include_router(import_export.router)
api_router.include_router(projects.router)
api_router.include_router(ai.router)
api_router.include_router(reports.router)
api_router.include_router(reports.assets_router)
api_router.include_router(batch_reports.router)
api_router.include_router(templates_api.router)
api_router.include_router(settings_api.router)
api_router.include_router(logs.router)

__all__ = ["api_router"]
