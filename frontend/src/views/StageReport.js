/**
 * 阶段性课程报告页（P5）
 * 选班级 → 生成阶段评价初稿 → 编辑 → 预览 / 导出一页 A4 PDF。
 */
const StageReportView = {
  template: `
    <div>
      <h2 style="margin-bottom:16px;">📋 阶段性课程报告</h2>
      <div class="workbench-teacher-bar">
        <span class="workbench-teacher-label">当前教师</span>
        <el-select :model-value="currentTeacherId" placeholder="全部班级（未指定教师）" clearable
          style="width:180px" @change="onTeacherChange">
          <el-option v-for="t in teacherList" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <span class="workbench-teacher-hint">只显示该教师的班级，切换后即时刷新</span>
      </div>
      <el-alert
        title="以班级为单位：先选教师与班级，按班级最近 N 节课为每位学生汇总；未参加或无评价的课会占位显示，保证每份都列满。"
        type="info" :closable="false" show-icon style="margin-bottom:16px;"
      />

      <el-card class="section-card" style="margin-bottom:16px;">
        <template #header>生成阶段报告</template>
        <div style="display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap;">
          <div>
            <div class="sidebar-field-label">班级</div>
            <el-select v-model="classId" filterable placeholder="选择班级" style="width:240px;" @change="onClassChange">
              <el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </div>
          <div>
            <div class="sidebar-field-label">阶段名称</div>
            <el-input v-model="periodLabel" placeholder="例如：2026 春季阶段回顾" style="width:240px;" />
          </div>
          <div>
            <div class="sidebar-field-label">基准课程数</div>
            <el-input-number v-model="limit" :min="1" :max="30" controls-position="right" style="width:120px;" />
          </div>
          <div>
            <div class="sidebar-field-label">AI 初稿</div>
            <el-switch v-model="useAi" />
          </div>
          <div>
            <div class="sidebar-field-label">报告模板</div>
            <el-select v-model="templateId" placeholder="阶段报告模板" style="width:180px;">
              <el-option v-for="t in stageTemplates" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </div>
          <el-button type="primary" :loading="generating" :disabled="!classId" @click="generateReports">
            生成阶段报告
          </el-button>
          <el-button :disabled="!classId || !reports.length" :loading="exportingClass" @click="exportClass">
            导出全班
          </el-button>
        </div>
      </el-card>

      <el-card class="section-card" shadow="never">
        <template #header>
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <span>
              <template v-if="selectedClass">
                {{ selectedClass.name }} · 阶段报告
                <el-tag size="small" effect="plain">{{ reports.length }} 份</el-tag>
              </template>
              <template v-else>报告列表（{{ reports.length }}）</template>
            </span>
            <span style="font-size:12px;color:#909399;">修改后自动保存评价</span>
          </div>
        </template>

        <div v-if="!classId" style="padding:40px;text-align:center;color:#909399;">请先选择班级</div>
        <div v-else-if="!reports.length" style="padding:40px;text-align:center;color:#909399;">
          暂无阶段报告，点上方「生成阶段报告」开始
        </div>

        <div v-for="r in reports" :key="r.id" class="stage-report-row">
          <div class="stage-row-head">
            <div style="display:flex;align-items:center;gap:10px;">
              <strong style="font-size:15px;">{{ r.student_name }}</strong>
              <el-tag size="small" effect="plain">{{ r.lesson_count }} 节课</el-tag>
              <el-tag v-if="r.missing_count" size="small" type="warning" effect="plain">{{ r.missing_count }} 节无记录</el-tag>
              <el-tag v-if="r.error" type="warning" size="small" effect="plain">{{ r.error }}</el-tag>
              <el-tag v-else-if="r.evaluation" type="success" size="small" effect="plain">已有初稿</el-tag>
              <el-tag v-else type="info" size="small" effect="plain">待填写评价</el-tag>
            </div>
            <div style="display:flex;gap:8px;">
              <el-button size="small" @click="previewReport(r)">预览</el-button>
              <el-button size="small" :loading="r.regenerating" @click="regenerate(r)">重生成评价</el-button>
              <el-button size="small" type="primary" :loading="r.exporting" @click="exportOne(r)">导出 PDF</el-button>
            </div>
          </div>
          <div class="stage-lessons">
            <span v-for="(ls, idx) in r.lessons_snapshot" :key="idx" class="stage-lesson-chip"
              :class="{ 'is-missing': ls.status === 'missing' }">
              {{ ls.course_date }} {{ ls.lesson_name }}<template v-if="ls.status === 'missing'">（未参加）</template>
            </span>
            <span v-if="!r.lessons_snapshot.length" style="color:#909399;font-size:12px;">暂无课程记录</span>
          </div>
          <el-input
            v-model="r.evaluation" type="textarea" :rows="4" maxlength="1200"
            show-word-limit placeholder="请输入阶段性教师评价（150-250 字为宜）"
            @blur="saveEvaluation(r)"
          />
        </div>
      </el-card>

      <el-dialog title="阶段报告预览" v-model="showPreview" width="900px" top="3vh"
        :close-on-click-modal="false" @closed="previewHtml = ''">
        <div v-if="previewLoading" style="text-align:center;padding:40px;">正在生成预览...</div>
        <div v-else-if="previewError" style="color:#f56c6c;padding:30px;text-align:center;">{{ previewError }}</div>
        <iframe v-else-if="previewHtml" :srcdoc="previewHtml"
          style="width:100%;height:75vh;border:1px solid #dcdfe6;border-radius:4px;" />
      </el-dialog>
    </div>
  `,

  data() {
    return {
      teacherList: [],
      classes: [],
      classId: null,
      periodLabel: '',
      activePeriod: null,  // 当前正在查看的阶段（从报告记录跳转时锁定）
      limit: 10,
      useAi: true,
      templateId: 'stage_default',
      stageTemplates: [],
      reports: [],
      generating: false,
      exportingClass: false,
      showPreview: false,
      previewHtml: '',
      previewLoading: false,
      previewError: '',
    };
  },

  computed: {
    currentTeacherId() {
      return this.$root ? this.$root.currentTeacherId : null;
    },
    selectedClass() {
      return this.classes.find(c => c.id === this.classId) || null;
    },
  },

  methods: {
    async loadStageTemplates() {
      try {
        const result = await API.stageReports.templates();
        this.stageTemplates = result.items || [];
        const ids = this.stageTemplates.map(t => t.id);
        if (ids.length && !ids.includes(this.templateId)) {
          this.templateId = ids[0];
        }
      } catch (e) {
        console.error('加载阶段报告模板失败:', e);
      }
    },

    async loadTeachers() {
      try {
        const result = await API.teachers.list();
        this.teacherList = result.items || [];
      } catch (e) {
        console.warn('加载教师列表失败:', e);
      }
    },

    async loadClasses() {
      try {
        // 按当前教师过滤：未指定教师时显示全部班级
        const result = await API.classes.list(this.currentTeacherId || undefined);
        this.classes = result.items || [];
        // 已选班级若不在当前教师名下，则清空，避免串班
        if (this.classId && !this.classes.some(c => c.id === this.classId)) {
          this.classId = null;
          this.reports = [];
        }
      } catch (e) {
        this.$message.error('加载班级失败: ' + e.message);
      }
    },

    async onTeacherChange(val) {
      const tid = val || null;
      try {
        await API.settings.save({ current_teacher_id: tid });
        if (this.$root) this.$root.currentTeacherId = tid;
        this.classId = null;
        this.activePeriod = null;
        this.reports = [];
        await this.loadClasses();
      } catch (e) {
        this.$message.error('切换教师失败: ' + e.message);
      }
    },

    async onClassChange() {
      // 用户手动换班级时解除阶段锁定，展示该班全部阶段报告
      this.activePeriod = null;
      await this.loadReports();
    },

    async loadReports() {
      if (!this.classId) { this.reports = []; return; }
      try {
        const result = await API.stageReports.list(this.classId, null, this.activePeriod || null);
        this.reports = (result.items || []).map(r => ({ ...r, exporting: false, regenerating: false }));
      } catch (e) {
        this.$message.error('加载阶段报告失败: ' + e.message);
      }
    },

    async generateReports() {
      this.generating = true;
      try {
        // 生成新报告后不再锁定旧阶段，保证新生成的报告可见
        this.activePeriod = null;
        const result = await API.stageReports.generate({
          class_id: this.classId,
          period_label: this.periodLabel,
          limit: this.limit,
          use_ai: this.useAi,
          template_id: this.templateId,
        });
        const failed = (result.items || []).filter(i => i.error).length;
        await this.loadReports();
        if (failed) {
          this.$message.warning(`已生成 ${result.total} 份，其中 ${failed} 份评价需手动填写`);
        } else {
          this.$message.success(`已生成 ${result.total} 份阶段报告`);
        }
      } catch (e) {
        this.$message.error('生成失败: ' + e.message);
      } finally {
        this.generating = false;
      }
    },

    async saveEvaluation(r) {
      try {
        await API.stageReports.update(r.id, { evaluation: r.evaluation });
      } catch (e) {
        this.$message.error('保存评价失败: ' + e.message);
      }
    },

    async regenerate(r) {
      r.regenerating = true;
      try {
        const result = await API.stageReports.regenerate(r.id);
        if (result.evaluation) r.evaluation = result.evaluation;
        if (result.error) this.$message.warning('重生成失败，可手动填写：' + result.error);
        else this.$message.success('评价已重生成');
      } catch (e) {
        this.$message.error('重生成失败: ' + e.message);
      } finally {
        r.regenerating = false;
      }
    },

    async previewReport(r) {
      await this.saveEvaluation(r);
      this.showPreview = true;
      this.previewHtml = '';
      this.previewError = '';
      this.previewLoading = true;
      try {
        this.previewHtml = await API.stageReports.preview(r.id);
      } catch (e) {
        this.previewError = '预览失败: ' + e.message;
      } finally {
        this.previewLoading = false;
      }
    },

    async exportOne(r) {
      await this.saveEvaluation(r);
      r.exporting = true;
      try {
        const result = await API.stageReports.exportOne(r.id, {});
        const location = result.output_dir || result.path || '';
        this.$message.success('已导出：' + result.filename + (location ? '（' + location + '）' : ''));
      } catch (e) {
        this.$message.error('导出失败: ' + e.message);
      } finally {
        r.exporting = false;
      }
    },

    async exportClass() {
      this.exportingClass = true;
      try {
        const result = await API.stageReports.exportClass(this.classId);
        if (result.failed) {
          this.$message.warning(`导出 ${result.success} 份，失败 ${result.failed} 份`);
        } else {
          const first = (result.items || [])[0];
          const location = first && (first.output_dir || first.path) ? `（${first.output_dir || first.path}）` : '';
          this.$message.success(`全班 ${result.success} 份阶段报告已导出${location}`);
        }
      } catch (e) {
        this.$message.error('批量导出失败: ' + e.message);
      } finally {
        this.exportingClass = false;
      }
    },
  },

  async mounted() {
    await Promise.all([this.loadTeachers(), this.loadClasses(), this.loadStageTemplates()]);
    // 从「报告记录」的班级批次跳转过来：带 class_id + period，锁定到该班该阶段
    const params = Router.getParams();
    if (params.class_id) {
      const cid = Number(params.class_id);
      if (cid && this.classes.some(c => c.id === cid)) {
        this.classId = cid;
        this.activePeriod = params.period ? decodeURIComponent(params.period) : null;
        if (this.activePeriod) this.periodLabel = this.activePeriod;
        await this.loadReports();
      }
    }
  },
};

window.StageReportView = StageReportView;
