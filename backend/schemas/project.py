"""项目扫描相关 Pydantic schemas。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class FileInfoSchema(BaseModel):
    """文件信息。"""
    path: str
    name: str
    is_python: bool
    size_bytes: int
    is_code: bool = False
    language: str | None = None


class PyStructureSchema(BaseModel):
    """代码文件结构（Python / C / C++ 共用）。"""
    path: str
    language: str = "python"
    imports: list[str] = Field(default_factory=list)
    from_imports: list[dict] = Field(default_factory=list)
    function_names: list[str] = Field(default_factory=list)
    class_names: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    top_comment: str | None = None
    course_title: str | None = None
    homework_guidance: str | None = None
    line_count: int = 0
    has_main_function: bool = False


class ProjectMetaSchema(BaseModel):
    """项目元信息响应。"""
    folder: str
    entry_file: str | None
    project_type: str
    language: str = "python"
    course_title: str | None
    all_files: list[FileInfoSchema]
    py_files: list[PyStructureSchema]
    all_imports: list[str]
    total_lines: int
    warnings: list[str]

    @classmethod
    def no_code_stub(cls, course_topic: str = "") -> ProjectMetaSchema:
        """创建纯图文课程的空白项目元信息（无代码文件）。"""
        return cls(
            folder="",
            entry_file="",
            project_type="图文",
            language="text",
            course_title=course_topic,
            all_files=[],
            py_files=[],
            all_imports=[],
            total_lines=0,
            warnings=["纯图文课程，无代码文件"],
        )


class ProjectScanRequest(BaseModel):
    """项目扫描请求。"""
    folder: str = Field(..., min_length=1, description="项目文件夹绝对路径")
    class_id: int | None = Field(None, description="班级 ID；绑定后按分支快照读取")


class GitObjectivesRequest(BaseModel):
    """根据 Git 提交差异生成课程目标预览的请求。"""
    folder: str = Field(..., min_length=1, description="课程文件夹绝对路径")
    class_id: int | None = Field(None, description="班级 ID；绑定后按该分支历史分析")


class CommitInfoSchema(BaseModel):
    """提交摘要。"""
    sha: str
    short_sha: str
    message: str
    date: str
    author: str


class FileChangeSchema(BaseModel):
    """单个文件的变更摘要。"""
    path: str
    status: str
    added_lines: int


class GitObjectivesResponse(BaseModel):
    """课程目标预览结果（不写回任何文件）。"""
    course_title: str
    objectives: list[str]
    comment_block: str
    branch: str
    last_commit: CommitInfoSchema
    previous_commit: CommitInfoSchema | None
    skipped_commits: list[CommitInfoSchema]
    changed_files: list[FileChangeSchema]
    added_line_count: int
    lesson_folder: str | None = None
    lesson_folder_exists: bool = False
    warnings: list[str]


class WriteHeaderCommentRequest(BaseModel):
    """把编辑后的知识点注释写入代码头部的请求。"""
    folder: str = Field(..., min_length=1, description="课程文件夹绝对路径")
    comment: str = Field(..., min_length=1, description="编辑后的注释文本")
    entry_file: str | None = Field(None, description="可选：目标代码文件（相对文件夹）；默认自动识别入口文件")
    class_id: int | None = Field(None, description="班级 ID，仅用于校验绑定关系")
    auto_commit: bool = Field(
        False, description="写入后是否用 git commit --amend 并入上次提交（不新增提交记录）"
    )


class HeaderCommitSchema(BaseModel):
    """写入后自动 amend 上次提交的结果。"""
    previous_sha: str
    new_sha: str
    message: str
    branch: str | None = None
    needs_force_push: bool = False
    warning: str | None = None


class WriteHeaderCommentResponse(BaseModel):
    """写入结果。"""
    file: str
    language: str
    previous_comment: str
    comment_block: str
    backup_path: str
    warning: str | None = None
    commit: HeaderCommitSchema | None = None
