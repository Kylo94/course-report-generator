"""
Models 模块

注意：`class` 是 Python 关键字，因此 ORM 模型 Class 在 klass.py 中定义。
"""
from backend.models.batch_report import BatchReport
from backend.models.course import CourseChapter, CourseLesson, CourseStage
from backend.models.course_record import CourseRecord
from backend.models.dimension import Dimension
from backend.models.export_preset import ExportPreset
from backend.models.klass import Class
from backend.models.score_record import ScoreRecord
from backend.models.stage_report import StageReport
from backend.models.student import Student
from backend.models.student_class import StudentClass
from backend.models.teacher import Teacher

__all__ = [
    "Class", "Student", "CourseRecord", "BatchReport", "Teacher", "StudentClass",
    "Dimension", "ScoreRecord", "CourseStage", "CourseChapter", "CourseLesson",
    "ExportPreset", "StageReport",
]
