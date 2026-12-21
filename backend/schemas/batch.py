"""批量报告生成 Schema。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BatchGenerateRequest(BaseModel):
    """批量生成请求。"""
    class_id: int
    course_date: str = ""
    course_topic: str = ""
    course_description: str = ""       # 纯图文模式的课程详细描述
    is_no_code: bool = False            # 是否为纯图文课程（无代码文件）
    project_folder: str = ""
    teacher_observation: str = ""  # 全局观察（兜底）
    observations: dict[int, str] = {}  # 逐学生观察，key=student_id
    excluded_student_ids: list[int] = []  # 未到课学生 ID，不生成这些学生的报告
    template_id: str = "minimal"
    output_dir: str | None = None
    auto_export: bool = False
    screenshot_paths: list[str] = []
    # === 截图分类（截图/ 目录扫描后填充） ===
    run_screenshots: list[str] = []       # 运行效果/项目截图 URL
    code_screenshots: list[str] = []      # 代码截图 URL
    homework_screenshots: list[str] = []  # 作业截图 URL
    # === 用户已填写的内容（AI 应以此为准，不再生成） ===
    existing_content: dict | None = None  # 含 knowledge_points, content_items, homework, vocabulary 等
    # === AI 步骤开关 ===
    create_vocabulary: bool = True  # 是否生成单词卡
    skip_code_analysis: bool = False  # 是否有代码截图 → 跳过程序解析
    skip_homework_gen: bool = False  # 是否有作业截图 → 跳过作业生成
    # PR1：作业题型（qa 问答题 / fill 填空题 / fix 纠错题 / auto 自动）
    homework_type: str = "auto"
    # 课程阶段手动覆盖（auto/beginner/basic/advanced/comprehensive），留空则自动推断
    course_stage: str = "auto"
    # P3: 课程库来源（传了则用 lesson 的知识点与默认图作为兜底）
    course_lesson_id: int | None = None
    works_image: str | None = None   # 作品图①（覆盖默认）
    process_image: str | None = None  # 过程图②（覆盖默认）
    # 五维评分（生成前在第2步录入）：{student_id: {dimension_id: score(0-5)}}
    # 用于让课评参考评分生成（委婉鼓励性），生成成功后写入 score_records。
    scores: dict[int, dict[int, float]] = {}


class BatchStudentResult(BaseModel):
    """单个学生的批量生成结果（不再有逐学生 record_id，改为按班级整体保存）。"""
    student_id: int
    student_name: str
    evaluation: str = ""
    error: str | None = None


class BatchGenerateResponse(BaseModel):
    """批量生成响应。"""
    batch_id: int | None = None  # BatchReport 的 ID
    class_name: str = ""
    total: int = 0
    success: int = 0
    failed: int = 0
    results: list[BatchStudentResult] = []


class BatchReportRead(BaseModel):
    """BatchReport 读取响应。"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    class_id: int
    class_name: str
    course_date: str
    course_topic: str
    course_description: str = ""
    project_folder: str
    template_id: str
    knowledge_points: list[str] = Field(default_factory=list)
    ability_improvement: str = ""
    content_items: list[dict] = Field(default_factory=list)
    homework: dict = Field(default_factory=dict)
    vocabulary: dict = Field(default_factory=dict)
    evaluations: dict = Field(default_factory=dict)  # student_id → {name, evaluation}
    screenshot_paths: list[str] = Field(default_factory=list)
    run_screenshots: list[str] = Field(default_factory=list)
    code_screenshots: list[str] = Field(default_factory=list)
    homework_screenshots: list[str] = Field(default_factory=list)
    logo_config: dict = Field(default_factory=dict)
    teacher_observation: str = ""
    observations: dict = Field(default_factory=dict)
    ai_meta: dict = Field(default_factory=dict)
    generated_fields: dict = Field(default_factory=dict)
    # PR3: 每学生展示图
    student_showcase_photos: dict = Field(default_factory=dict)
    # P3: 课程库默认图 + 每学生覆盖图
    works_image: str | None = None
    process_image: str | None = None
    student_works_images: dict = Field(default_factory=dict)
    student_process_images: dict = Field(default_factory=dict)
    status: str = "draft"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BatchReportUpdate(BaseModel):
    """BatchReport 更新请求（所有字段可选）。"""
    evaluations: dict | None = None  # 更新 evaluations（批量保存评价时使用）
    status: str | None = None
    course_date: str | None = None
    course_topic: str | None = None
    course_description: str | None = None
    # 共享内容（用户手动编辑后保存）
    knowledge_points: list[str] | None = None
    ability_improvement: str | None = None
    content_items: list[dict] | None = None
    homework: dict | None = None
    vocabulary: dict | None = None
    teacher_observation: str | None = None
    observations: dict | None = None
    generated_fields: dict | None = None  # 模板驱动生成的字段
    template_id: str | None = None
    # P3/P4: 作品图① / 过程图②（默认图 + 每学生覆盖；传 null 可清除默认图）
    works_image: str | None = None
    process_image: str | None = None
    student_works_images: dict[str, str] | None = None
    student_process_images: dict[str, str] | None = None
    # 截图
    run_screenshots: list[str] | None = None
    code_screenshots: list[str] | None = None
    homework_screenshots: list[str] | None = None
    screenshot_paths: list[str] | None = None
