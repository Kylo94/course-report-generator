"""
数据库模块

约定：
- 使用异步 SQLAlchemy 2.0 + aiosqlite
- 单一 engine 单例（基于配置中的 database.url）
- 通过 get_session 依赖注入获取 AsyncSession
- 测试可使用 init_db(create_all=True) 初始化内存库
"""
from __future__ import annotations

from collections.abc import AsyncIterator

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from backend.config import get_settings
from backend.utils.logger import get_logger

log = get_logger(__name__)


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类。"""
    pass


# =========================
# Engine & Session Factory
# =========================
_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine():
    """获取全局异步 engine（懒加载）。"""
    global _engine
    if _engine is None:
        settings = get_settings()
        url = settings.database.url
        log.info("初始化数据库引擎: %s", url)

        # SQLite 需要特殊配置
        connect_args = {}
        if "sqlite" in url:
            connect_args["check_same_thread"] = False

        _engine = create_async_engine(
            url,
            echo=settings.database.echo,
            connect_args=connect_args,
            future=True,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """获取全局 session factory。"""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_session() -> AsyncIterator[AsyncSession]:
    """
    FastAPI 依赖：提供一个 AsyncSession，结束自动关闭。

    用法：
        @router.get("/items")
        async def list_items(session: AsyncSession = Depends(get_session)):
            ...
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# =========================
# 初始化 / 销毁
# =========================
async def _migrate_schema() -> None:
    """执行增量 schema 迁移（新增列等）。

    SQLite 的 create_all 不会为已有表增加列，
    需要手动 ALTER TABLE ADD COLUMN。
    """
    from backend.utils.logger import get_logger as _get_logger

    _log = _get_logger(__name__)
    engine = get_engine()

    async with engine.begin() as conn:

        # 检查 course_records 是否已有 layout_config 列
        def _has_column(connection, table: str, column: str) -> bool:
            import sqlite3
            cursor = connection.connection.cursor()
            cursor.execute(f"PRAGMA table_info({table})")
            cols = [row[1] for row in cursor.fetchall()]
            return column in cols

        if not await conn.run_sync(_has_column, "course_records", "layout_config"):
            _log.info("迁移数据库: 添加 course_records.layout_config 列")
            await conn.execute(
                sa.text("ALTER TABLE course_records ADD COLUMN layout_config TEXT")
            )

        # 检查 classes 是否已有 sort_order 列
        if not await conn.run_sync(_has_column, "classes", "sort_order"):
            _log.info("迁移数据库: 添加 classes.sort_order 列")
            await conn.execute(
                sa.text("ALTER TABLE classes ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
            )

        # 班级绑定课程仓库 + 分支（用于按分支读取课程数据）
        if not await conn.run_sync(_has_column, "classes", "repo_path"):
            _log.info("迁移数据库: 添加 classes.repo_path 列")
            await conn.execute(
                sa.text("ALTER TABLE classes ADD COLUMN repo_path VARCHAR(512)")
            )
        if not await conn.run_sync(_has_column, "classes", "branch"):
            _log.info("迁移数据库: 添加 classes.branch 列")
            await conn.execute(
                sa.text("ALTER TABLE classes ADD COLUMN branch VARCHAR(128)")
            )

        # 检查 batch_reports 是否已有 course_description 列
        if not await conn.run_sync(_has_column, "batch_reports", "course_description"):
            _log.info("迁移数据库: 添加 batch_reports.course_description 列")
            await conn.execute(
                sa.text("ALTER TABLE batch_reports ADD COLUMN course_description VARCHAR(2000) NOT NULL DEFAULT ''")
            )

        # PR3: 检查 batch_reports 是否已有 student_showcase_photos 列
        if not await conn.run_sync(_has_column, "batch_reports", "student_showcase_photos"):
            _log.info("迁移数据库: 添加 batch_reports.student_showcase_photos 列")
            await conn.execute(
                sa.text("ALTER TABLE batch_reports ADD COLUMN student_showcase_photos TEXT")
            )

        # P3: 课程库默认图 + 每学生作品图/过程图覆盖
        for _col in (
            "works_image", "process_image",
            "student_works_images", "student_process_images",
        ):
            if not await conn.run_sync(_has_column, "batch_reports", _col):
                _log.info("迁移数据库: 添加 batch_reports.%s 列", _col)
                await conn.execute(
                    sa.text(f"ALTER TABLE batch_reports ADD COLUMN {_col} TEXT")
                )

        # ===== v2 改造（P0）: 教师 / 多班级 =====
        if not await conn.run_sync(_has_column, "classes", "teacher_id"):
            _log.info("迁移数据库: 添加 classes.teacher_id 列")
            await conn.execute(
                sa.text("ALTER TABLE classes ADD COLUMN teacher_id INTEGER")
            )

        # 模板驱动生成：batch_reports 增加 generated_fields 列（JSON dict）
        if not await conn.run_sync(_has_column, "batch_reports", "generated_fields"):
            _log.info("迁移数据库: 添加 batch_reports.generated_fields 列")
            await conn.execute(
                sa.text("ALTER TABLE batch_reports ADD COLUMN generated_fields TEXT")
            )

        # 阶段报告模板：为历史 stage_reports 增加 template_id 列
        if not await conn.run_sync(_has_column, "stage_reports", "template_id"):
            _log.info("迁移数据库: 添加 stage_reports.template_id 列")
            await conn.execute(
                sa.text("ALTER TABLE stage_reports ADD COLUMN template_id VARCHAR(64) NOT NULL DEFAULT 'stage_default'")
            )

        # 班级预设课程报告模板：生成课程报告时直接采用，无需每次手动选择
        if not await conn.run_sync(_has_column, "classes", "preset_template_id"):
            _log.info("迁移数据库: 添加 classes.preset_template_id 列")
            await conn.execute(
                sa.text("ALTER TABLE classes ADD COLUMN preset_template_id VARCHAR(64)")
            )

        # 课程库结构化教案字段（在线 PPT 讲义 AI 提炼）
        for _col, _ddl in (
            ("objectives", "TEXT NOT NULL DEFAULT '[]'"),
            ("process", "TEXT NOT NULL DEFAULT ''"),
            ("homework", "TEXT NOT NULL DEFAULT ''"),
            ("vocabulary", "TEXT NOT NULL DEFAULT '[]'"),
            ("exercises", "TEXT NOT NULL DEFAULT '[]'"),
            ("source_path", "VARCHAR(512)"),
        ):
            if not await conn.run_sync(_has_column, "course_lessons", _col):
                _log.info("迁移数据库: 添加 course_lessons.%s 列", _col)
                await conn.execute(
                    sa.text(f"ALTER TABLE course_lessons ADD COLUMN {_col} {_ddl}")
                )

        # 回填：老学生的主班进 student_classes（幂等）
        await conn.execute(sa.text("""
            INSERT INTO student_classes (student_id, class_id, is_primary, left_at)
            SELECT s.id, s.class_id, 1, NULL
            FROM students s
            WHERE s.class_id IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM student_classes sc
                  WHERE sc.student_id = s.id AND sc.class_id = s.class_id
              )
        """))


async def init_db(echo: bool = False) -> None:
    """
    初始化数据库：创建所有表。
    """
    # 确保所有 model 已导入（register tables）
    from backend.models import (  # noqa: F401
        batch_report,
        course,
        course_record,
        dimension,
        export_preset,
        klass,
        score_record,
        stage_report,
        student,
        student_class,
        teacher,
    )

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("数据库表已创建")

    # 执行增量迁移
    await _migrate_schema()


async def reset_db() -> None:
    """删除所有表（仅用于测试）。"""
    from backend.models import (  # noqa: F401
        batch_report,
        course,
        course_record,
        dimension,
        export_preset,
        klass,
        score_record,
        stage_report,
        student,
        student_class,
        teacher,
    )

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    log.info("数据库表已删除")


async def dispose_engine() -> None:
    """关闭 engine（应用退出时调用）。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        log.info("数据库引擎已关闭")
