/**
 * 阶段性课程报告页（P5）
 * 选班级 → 生成阶段评价初稿 → 编辑 → 预览 / 导出一页 A4 PDF。
 */
const StageReportView = {
  template: `
    <div>
      <h2 style="margin-bottom:16px;">📋 阶段性课程报告</h2>
      <el-alert
        title="按班级汇总每位学生近 10 节课与知识点，生成一页 A4 表格；家长反馈区只保留引导问题。"
        type="info" :closable="false" show-icon style="margin-bottom:16px;"
      />

      <el-card class="section-card" style="margin-bottom:16px;">
        <template #header>生成阶段报告</template>
        <div style="display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap;">
          <div>
            <div class="sidebar-field-label">班级</div>
            <el-select v-model="classId" filterable placeholder="选择班级" style="width:240px;" @change="loadReports">
              <el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </div>
          <div>
            <div class="sidebar-field-label">阶段名称</div>
            <el-input v-model="periodLabel" placeholder="例如：2026 春季阶段回顾" style="width:240px;" />
          </div>
          <div>
            <div class="sidebar-field-label">每人课程数</div>
            <el-input-number v-model="limit" :min="1" :max="30" controls-position="right" style="width:120px;" />
          </div>
          <div>
            <div class="sidebar-field-label">AI 初稿</div>
            <el-switch v-model="useAi" />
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
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span>报告列表（{{ reports.length }}）</span>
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
            <span v-for="(ls, idx) in r.lessons_snapshot" :key="idx" class="stage-lesson-chip">
              {{ ls.course_date }} {{ ls.lesson_name }}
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
      classes: [],
      classId: null,
      periodLabel: '',
      limit: 10,
      useAi: true,
      reports: [],
      generating: false,
      exportingClass: false,
      showPreview: false,
      previewHtml: '',
      previewLoading: false,
      previewError: '',
    };
  },

  methods: {
    async loadClasses() {
      try {
        const result = await API.classes.list();
        this.classes = result.items || [];
      } catch (e) {
        this.$message.error('加载班级失败: ' + e.message);
      }
    },

    async loadReports() {
      if (!this.classId) { this.reports = []; return; }
      try {
        const result = await API.stageReports.list(this.classId);
        this.reports = (result.items || []).map(r => ({ ...r, exporting: false, regenerating: false }));
      } catch (e) {
        this.$message.error('加载阶段报告失败: ' + e.message);
      }
    },

    async generateReports() {
      this.generating = true;
      try {
        const result = await API.stageReports.generate({
          class_id: this.classId,
          period_label: this.periodLabel,
          limit: this.limit,
          use_ai: this.useAi,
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
        this.$message.success('已导出：' + result.filename);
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
          this.$message.success(`全班 ${result.success} 份阶段报告已导出`);
        }
      } catch (e) {
        this.$message.error('批量导出失败: ' + e.message);
      } finally {
        this.exportingClass = false;
      }
    },
  },

  async mounted() {
    await this.loadClasses();
  },
};

window.StageReportView = StageReportView;
