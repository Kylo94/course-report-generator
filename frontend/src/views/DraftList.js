/**
 * 报告记录列表页面
 * 展示 BatchReport（课程报告）和 StageReport（阶段报告），统一筛选与分页
 */
const DraftListView = {
  template: `
    <div>
      <h2 style="margin-bottom: 16px;">📄 报告记录</h2>

      <!-- 筛选栏 -->
      <el-card style="margin-bottom: 16px;">
        <el-form :inline="true" :model="filters" size="default" label-width="76px">
          <el-form-item label="班级">
            <el-select v-model="filters.class_id" placeholder="全部班级" clearable style="width:150px"
              @change="search">
              <el-option v-for="c in classList" :key="c.id"
                :label="c.name" :value="c.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="报告类型">
            <el-select v-model="filters.report_type" placeholder="全部" clearable style="width:130px">
              <el-option label="课程报告" value="course" />
              <el-option label="阶段报告" value="stage" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" placeholder="全部" clearable style="width:120px">
              <el-option label="草稿" value="draft" />
              <el-option label="已导出" value="finalized" />
              <el-option label="已归档" value="archived" />
            </el-select>
          </el-form-item>
          <el-form-item label="模板">
            <el-select v-model="filters.template_id" placeholder="全部" clearable style="width:160px">
              <el-option v-for="t in templateList" :key="t.id"
                :label="t.name" :value="t.id" />
              <el-option v-for="t in stageTemplateList" :key="'stage-' + t.id"
                :label="'[阶段] ' + t.name" :value="t.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="课程名">
            <el-input v-model="filters.keyword" placeholder="搜索课程/班级" clearable style="width:200px" />
          </el-form-item>
          <el-form-item label="上课日期">
            <el-date-picker
              v-model="filters.dateRange" type="daterange" range-separator="至"
              start-placeholder="起" end-placeholder="止"
              value-format="YYYY-MM-DD" style="width:240px" />
          </el-form-item>
          <el-form-item>
            <div class="btn-group">
              <el-button type="primary" @click="search">查询</el-button>
              <el-button @click="resetFilters">重置</el-button>
            </div>
          </el-form-item>
        </el-form>
        <!-- 排序条 -->
        <div class="sort-bar">
          <span class="sort-bar-label">排序：</span>
          <el-radio-group v-model="sortBy" size="small" @change="onSortChange">
            <el-radio-button value="updated_at">最后修改</el-radio-button>
            <el-radio-button value="created_at">创建时间</el-radio-button>
            <el-radio-button value="course_date">上课日期</el-radio-button>
            <el-radio-button value="student_count">学生数</el-radio-button>
          </el-radio-group>
          <el-button size="small" link class="sort-dir-btn" @click="toggleSortDir">
            <el-icon><component :is="sortDir === 'desc' ? 'SortDown' : 'SortUp'" /></el-icon>
            {{ sortDir === 'desc' ? '降序' : '升序' }}
          </el-button>
        </div>
      </el-card>

      <!-- 数据表格 -->
      <el-card>
        <div v-if="loading" style="text-align:center;padding:40px">
          <el-icon class="is-loading" :size="24"><Loading /></el-icon>
          <p>加载中...</p>
        </div>
        <div v-else-if="items.length === 0" class="empty-state">
          <el-icon><folder-delete /></el-icon>
          <p>暂无记录</p>
        </div>
        <template v-else>
          <!-- 批量操作栏 -->
          <div style="margin-bottom:12px;display:flex;align-items:center;gap:12px;">
            <el-checkbox v-model="selectAll" :indeterminate="isIndeterminate" @change="onSelectAllChange">
              全选
            </el-checkbox>
            <span style="color:#909399;font-size:13px;">已选 {{ selectedIds.length }} 项</span>
            <el-button
              size="small" type="primary" :disabled="!canBatchExport"
              @click="showBatchExportDialog"
              :loading="batchExporting"
            >
              📤 导出报告
            </el-button>
            <el-button
              size="small" type="danger" :disabled="selectedIds.length === 0"
              @click="confirmBatchDelete"
              :loading="batchDeleting"
            >
              批量删除
            </el-button>
            <span v-if="selectedRecordIds.length > 0 && (selectedBatchIds.length > 0 || selectedStageIds.length > 0)"
              style="color:#E6A23C;font-size:12px;">
              提示：导出报告仅支持「班级批次」（课程 / 阶段），个人报告请单独操作
            </span>
          </div>
          <el-table
            ref="tableRef"
            :data="items" stripe style="width:100%"
            @selection-change="onSelectionChange"
            @sort-change="onTableSortChange"
            row-key="rowKey"
          >
            <el-table-column type="selection" width="40" />
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column label="类型" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row._type === 'stage' ? 'warning' : 'primary'" effect="plain">
                {{ row._type === 'stage' ? '阶段报告' : '课程报告' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="course_topic" label="课程/报告名称" min-width="200" />
          <el-table-column label="班级" width="120">
            <template #default="{ row }">
              <span v-if="row._type === 'batch' || row._type === 'stage'">{{ row.class_name || '-' }}</span>
              <span v-else style="color:#909399;">-</span>
            </template>
          </el-table-column>
          <el-table-column label="模板" width="130">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ templateName(row.template_id) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="学生数" width="80" prop="student_count" sortable="custom">
            <template #default="{ row }">
              <span>{{ row.student_count ?? 0 }}</span>
              <el-icon v-if="row.showcase_count > 0" title="已上传展示图"
                style="margin-left:4px;color:#e6a23c;vertical-align:middle;"><Picture /></el-icon>
            </template>
          </el-table-column>
          <el-table-column label="课程日期" width="120" prop="course_date" sortable="custom" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最后修改" width="170" prop="updated_at" sortable="custom">
            <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <div class="draft-actions">
                <el-button size="small" type="primary" link @click="openDraft(row)">
                  {{ row._type === 'stage' ? '查看' : '编辑' }}
                </el-button>
                <el-button
                  v-if="row.status === 'draft'"
                  size="small" type="success" link @click="finalizeDraft(row)"
                >
                  标记已导出
                </el-button>
                <el-button size="small" type="danger" link @click="confirmDelete(row)">
                  删除
                </el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
          </template>

        <!-- 分页 -->
        <div style="margin-top:16px;text-align:right;">
          <el-pagination
            v-model:current-page="page"
            v-model:page-size="pageSize"
            :total="total"
            :page-sizes="[20, 50, 100]"
            layout="total, sizes, prev, pager, next"
            @current-change="loadList"
            @size-change="loadList"
          />
        </div>
      </el-card>
    </div>

    <!-- PR2: 批量导出弹窗 -->
    <el-dialog
      v-model="batchExportDialog"
      title="📤 导出报告"
      width="640px"
      :close-on-click-modal="false"
      @close="onBatchExportDialogClose"
    >
      <div v-if="batchStudentsLoading" style="text-align:center;padding:24px;">
        <el-icon class="is-loading"><Loading /></el-icon>
        加载学生列表中...
      </div>
      <template v-else-if="selectedBatchItems.length > 0">
        <el-form label-width="100px" size="small">
          <el-form-item label="已选班级批次">
            <div style="line-height:1.8;">
              <div v-for="b in selectedBatchItems" :key="b.rowKey || b.id" style="margin-bottom:4px;">
                <el-tag size="small" :type="b._type === 'stage' ? 'warning' : 'success'">
                  {{ b._type === 'stage' ? '阶段' : '课程' }}
                </el-tag>
                <strong style="margin-left:6px;">{{ b.course_topic || '(无名称)' }}</strong>
                <span style="color:#909399;margin-left:6px;">
                  {{ b.class_name || '-' }} · {{ b.course_date || '-' }} · {{ b.student_count || 0 }} 人
                </span>
              </div>
            </div>
          </el-form-item>

          <el-form-item label="学生选择">
            <div
              v-for="b in selectedBatchItems"
              :key="'stu-' + (b.rowKey || b.id)"
              style="margin-bottom:8px;padding:8px;border:1px solid #ebeef5;border-radius:4px;"
            >
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                <strong>{{ b.course_topic || '' }}</strong>
                <el-button
                  size="small" type="text"
                  @click="selectAllStudentsInBatch(b.rowKey || b.id)"
                >全选</el-button>
                <el-button
                  size="small" type="text"
                  @click="deselectAllStudentsInBatch(b.rowKey || b.id)"
                >清空</el-button>
                <span style="color:#909399;font-size:12px;">
                  已选 {{ (batchStudentSelection[b.rowKey || b.id] || []).length }} / {{ (batchStudents[b.rowKey || b.id] || []).length }}
                </span>
              </div>
              <el-checkbox-group v-model="batchStudentSelection[b.rowKey || b.id]">
                <el-checkbox
                  v-for="s in (batchStudents[b.rowKey || b.id] || [])"
                  :key="s.id"
                  :value="s.id"
                >{{ s.name }}</el-checkbox>
              </el-checkbox-group>
              <div v-if="(batchStudents[b.rowKey || b.id] || []).length === 0" style="color:#909399;font-size:12px;">
                该班级批次暂无学生
              </div>
            </div>
          </el-form-item>

        </el-form>

        <!-- 导出结果展示 -->
        <div v-if="batchExportResults" style="margin-top:12px;padding:12px;border:1px solid #ebeef5;border-radius:4px;">
          <div style="margin-bottom:8px;">
            <el-tag type="success" size="small">成功 {{ batchExportResults.success }}</el-tag>
            <el-tag v-if="batchExportResults.failed > 0" type="danger" size="small" style="margin-left:6px;">
              失败 {{ batchExportResults.failed }}
            </el-tag>
          </div>
          <div v-if="batchExportResults.results.length > 0" style="max-height:180px;overflow:auto;font-size:12px;">
            <div v-for="r in batchExportResults.results" :key="r.batch_id + '-' + r.student_id" style="padding:2px 0;">
              <span style="color:#67C23A;">✓</span>
              #{{ r.batch_id }} {{ r.name }}
              <a v-if="r.pdf_path" :href="r.pdf_path" target="_blank" style="margin-left:6px;">PDF</a>
              <a v-if="r.docx_path" :href="r.docx_path" target="_blank" style="margin-left:6px;">Word</a>
              <span v-if="r.custom_path" style="color:#909399;margin-left:6px;">已存 {{ r.custom_path }}</span>
            </div>
          </div>
          <div v-if="batchExportResults.errors.length > 0" style="max-height:120px;overflow:auto;font-size:12px;margin-top:6px;">
            <div v-for="(e, idx) in batchExportResults.errors" :key="'err-' + idx" style="color:#F56C6C;padding:2px 0;">
              ✗ #{{ e.batch_id }} 学生{{ e.student_id || '-' }}: {{ e.error }}
            </div>
          </div>
        </div>
      </template>

      <template #footer>
        <el-button @click="batchExportDialog = false">关闭</el-button>
        <el-button
          v-if="!batchExportResults"
          type="primary" :loading="batchExporting"
          :disabled="totalSelectedStudents === 0"
          @click="executeBatchExport"
        >
          开始导出报告（合计 {{ totalSelectedStudents }} 份）
        </el-button>
      </template>
    </el-dialog>
  `,

  data() {
    return {
      items: [],
      total: 0,
      page: 1,
      pageSize: 20,
      loading: false,
      filters: { class_id: null, status: '', keyword: '', template_id: '', report_type: '', dateRange: [] },
      sortBy: 'updated_at',
      sortDir: 'desc',
      templateList: [],
      stageTemplateList: [],
      selectedIds: [],
      selectAll: false,
      isIndeterminate: false,
      batchDeleting: false,
      classList: [],
      // PR2: 报告中心批量导出
      batchExportDialog: false,
      batchExporting: false,
      batchExportResults: null,  // {success, failed, results, errors}
      // 每个选中批量报告的学生列表（弹窗内多选用）
      // 结构: {batchId: [{id, name}], ...}
      batchStudents: {},
      batchStudentsLoading: false,
      // 弹窗里每个批量报告勾选了哪些学生
      // 结构: {batchId: [student_id, ...]}
      batchStudentSelection: {},
    };
  },

  computed: {
    /** 仅课程报告批次 ID（用于批量导出） */
    selectedBatchIds() {
      return this.selectedIds.filter(s => s.type === 'batch').map(s => s.id);
    },
    /** 仅阶段报告批次 ID（用于批量导出） */
    selectedStageIds() {
      return this.selectedIds.filter(s => s.type === 'stage').map(s => s.id);
    },
    /** 仅个人报告 ID（批量导出暂不支持） */
    selectedRecordIds() {
      return this.selectedIds.filter(s => s.type === 'record').map(s => s.id);
    },
    /** 是否可启用"批量导出"：至少选 1 个班级批次（课程/阶段），且不混着个人报告 */
    canBatchExport() {
      return (this.selectedBatchIds.length + this.selectedStageIds.length) >= 1
        && this.selectedRecordIds.length === 0;
    },
    /** 弹窗里展示的班级批次条目（课程 batch + 阶段 stage）。
     *  用 items 里的详情补全；若选中项已不在当前页（跨页勾选），
     *  仍保留只带 id 的占位对象，让弹窗不会空白。 */
    selectedBatchItems() {
      const map = new Map(this.items.map(it => [it.rowKey, it]));
      return this.selectedIds
        .filter(s => s.type === 'batch' || s.type === 'stage')
        .map(s => {
          const found = map.get(s.rowKey);
          if (found) return found;
          return { id: s.id, _type: s.type, course_topic: '（请回到对应页查看详情）' };
        });
    },
    /** 弹窗里所有批量报告合计选了的学生数 */
    totalSelectedStudents() {
      return Object.values(this.batchStudentSelection)
        .reduce((sum, arr) => sum + (Array.isArray(arr) ? arr.length : 0), 0);
    },
  },

  mounted() {
    this.loadClassList();
    this.loadTemplateList();
    this.loadList();
  },

  methods: {
    async loadClassList() {
      try {
        // 按当前教师过滤，与工作台/阶段报告保持一致
        const tid = this.$root ? this.$root.currentTeacherId : null;
        const result = await API.classes.list(tid || undefined);
        this.classList = result.items || [];
      } catch (e) {
        console.warn('加载班级列表失败:', e);
      }
    },

    async loadList() {
      this.loading = true;
      try {
        const params = {
          page: this.page,
          page_size: this.pageSize,
          sort_by: this.sortBy,
          sort_dir: this.sortDir,
        };
        if (this.filters.class_id) params.class_id = this.filters.class_id;
        if (this.filters.report_type) params.report_type = this.filters.report_type;
        if (this.filters.status) params.status = this.filters.status;
        if (this.filters.keyword) params.keyword = this.filters.keyword;
        if (this.filters.template_id) params.template_id = this.filters.template_id;
        if (this.filters.dateRange && this.filters.dateRange.length === 2) {
          params.date_from = this.filters.dateRange[0];
          params.date_to = this.filters.dateRange[1];
        }

        // —— 统一接口：后端合并个人报告 + 批量报告，全局排序分页 ——
        const result = await API.reports.drafts(params);

        this.items = result.items || [];
        this.total = result.total || this.items.length;
      } catch (e) {
        this.$message.error('加载失败: ' + e.message);
      } finally {
        this.loading = false;
      }
    },

    // 表头点击排序：走后端全局排序（sortable="custom"），与排序条联动
    onTableSortChange({ prop, order }) {
      // syncTableSort 触发的事件：仅消费掉标志，不重复请求
      if (this._syncingSort) {
        this._syncingSort = false;
        return;
      }
      if (!order) return; // 取消排序：保持当前排序
      if (!['updated_at', 'created_at', 'course_date', 'student_count'].includes(prop)) return;
      // 数据重载会重置 el-table 内部排序态，Element 每次都报 ascending；
      // 这里自行据 sortBy 是否变化决定方向：同列翻转，换列默认降序。
      if (this.sortBy === prop) {
        this.sortDir = this.sortDir === 'desc' ? 'asc' : 'desc';
      } else {
        this.sortBy = prop;
        this.sortDir = 'desc';
      }
      this.page = 1;
      this.loadList();
    },

    // radio 切换后把 sortBy/sortDir 同步到表头箭头
    syncTableSort() {
      const table = this.$refs.tableRef;
      if (!table) return;
      if (['updated_at', 'course_date', 'student_count'].includes(this.sortBy)) {
        this._syncingSort = true;
        table.sort(this.sortBy, this.sortDir === 'asc' ? 'ascending' : 'descending');
        // 若该列本次无状态变化不会触发 sort-change，兜底清零
        this.$nextTick(() => { this._syncingSort = false; });
      } else {
        table.clearSort();
      }
    },

    search() {
      this.page = 1;
      this.loadList();
    },

    resetFilters() {
      this.filters = { class_id: null, status: '', keyword: '', template_id: '', report_type: '', dateRange: [] };
      this.sortBy = 'updated_at';
      this.sortDir = 'desc';
      this.page = 1;
      this.loadList();
    },

    onSortChange() {
      this.page = 1;
      this.loadList();
      this.syncTableSort();
    },

    toggleSortDir() {
      this.sortDir = this.sortDir === 'desc' ? 'asc' : 'desc';
      this.page = 1;
      this.loadList();
      this.syncTableSort();
    },

    templateName(id) {
      const t = this.templateList.find(x => x.id === id)
        || this.stageTemplateList.find(x => x.id === id);
      return t ? t.name : (id || '-');
    },

    async loadTemplateList() {
      try {
        const [all, stage] = await Promise.all([
          API.templates.list(),
          API.stageReports.templates(),
        ]);
        this.templateList = all;
        this.stageTemplateList = stage.items || [];
      } catch (e) {
        console.error('加载模板列表失败:', e);
      }
    },

    onSelectionChange(selection) {
      this.selectedIds = selection.map(r => ({ id: r.id, type: r._type, rowKey: r.rowKey }));
      this.selectAll = selection.length === this.items.length && this.items.length > 0;
      this.isIndeterminate = selection.length > 0 && selection.length < this.items.length;
    },

    onSelectAllChange(val) {
      if (this.$refs.tableRef) {
        this.$refs.tableRef.clearSelection();
        if (val) {
          this.$nextTick(() => {
            this.items.forEach(r => this.$refs.tableRef.toggleRowSelection(r, true));
          });
        }
      }
    },

    confirmBatchDelete() {
      const count = this.selectedIds.length;
      this.$confirm(`确定删除选中的 ${count} 条记录？此操作不可撤销。`, '批量删除', {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
      }).then(async () => {
        this.batchDeleting = true;
        try {
          // 按类型分开删除
          const recordIds = this.selectedIds.filter(s => s.type === 'record').map(s => s.id);
          const batchIds = this.selectedIds.filter(s => s.type === 'batch').map(s => s.id);
          const itemMap = new Map(this.items.map(it => [it.rowKey, it]));
          let deleted = 0;
          if (recordIds.length > 0) {
            const res = await API.reports.batchDelete(recordIds);
            deleted += res.deleted || 0;
          }
          if (batchIds.length > 0) {
            const res = await API.batchReports.batchDelete(batchIds);
            deleted += res.deleted || 0;
          }
          // 阶段报告：每个选中批次删除其下所有 report_ids
          for (const sel of this.selectedIds.filter(s => s.type === 'stage')) {
            const row = itemMap.get(sel.rowKey) || {};
            const rids = row.report_ids || [sel.id];
            for (const rid of rids) {
              await API.stageReports.delete(rid);
              deleted += 1;
            }
          }
          this.$message.success(`成功删除 ${deleted} 条记录`);
          this.selectedIds = [];
          this.selectAll = false;
          this.isIndeterminate = false;
          this.loadList();
        } catch (e) {
          this.$message.error('批量删除失败: ' + e.message);
        } finally {
          this.batchDeleting = false;
        }
      }).catch(() => {});
    },

    openDraft(row) {
      if (row._type === 'batch') {
        // 批量报告 → 跳转到报告工作台，带上 batch_id
        window.location.hash = '#batch?id=' + row.id;
      } else if (row._type === 'stage') {
        // 阶段报告班级批次 → 跳到阶段报告页，定位到该班该阶段（能看到班里每个人）
        const cid = row.class_id || '';
        const period = row.period_label ? '&period=' + encodeURIComponent(row.period_label) : '';
        window.location.hash = '#stage?class_id=' + cid + period;
      } else {
        // 个人报告编辑已下线，统一引导至报告工作台
        this.$message.info('个人报告编辑已下线，请使用「报告工作台」生成报告');
        this.Router.navigate('batch');
      }
    },

    async finalizeDraft(row) {
      try {
        if (row._type === 'batch') {
          await API.batchReports.updateStatus(row.id, 'finalized');
        } else if (row._type === 'stage') {
          // 阶段报告整批标记（班级批次下所有学生）
          for (const rid of (row.report_ids || [row.id])) {
            await API.stageReports.update(rid, { status: 'finalized' });
          }
        } else {
          await API.reports.updateStatus(row.id, 'finalized');
        }
        this.$message.success('已标记为已导出');
        this.loadList();
      } catch (e) {
        this.$message.error('操作失败: ' + e.message);
      }
    },

    confirmDelete(row) {
      this.$confirm('确定删除此记录？此操作不可撤销。', '确认删除', {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
      }).then(async () => {
        try {
          if (row._type === 'batch') {
            await API.batchReports.delete(row.id);
          } else if (row._type === 'stage') {
            // 阶段报告批次 → 删除该班该阶段下所有学生报告
            let n = 0;
            for (const rid of (row.report_ids || [row.id])) {
              await API.stageReports.delete(rid);
              n += 1;
            }
            this.$message.success(`已删除 ${n} 份阶段报告`);
            this.loadList();
            return;
          } else {
            await API.reports.delete(row.id);
          }
          this.$message.success('已删除');
          this.loadList();
        } catch (e) {
          this.$message.error('删除失败: ' + e.message);
        }
      }).catch(() => {});
    },

    statusType(s) {
      return { draft: 'warning', finalized: 'success', archived: 'info' }[s] || 'info';
    },

    statusLabel(s) {
      return { draft: '草稿', finalized: '已导出', archived: '已归档' }[s] || s;
    },

    formatDate(d) {
      if (!d) return '-';
      return new Date(d).toLocaleString('zh-CN');
    },

    // =========================
    // PR2: 报告中心批量导出
    // =========================
    async showBatchExportDialog() {
      this.batchExportDialog = true;
      this.batchExportResults = null;
      this.batchStudents = {};
      this.batchStudentSelection = {};
      await this.loadBatchStudents();
    },

    async loadBatchStudents() {
      if (this.selectedBatchItems.length === 0) return;
      this.batchStudentsLoading = true;
      try {
        // 分两类处理：
        // - 课程批次(batch)：拉详情，从 evaluations JSON 抽学生
        // - 阶段批次(stage)：行内已带 students 明细（含 report_id），直接用
        const courseItems = this.selectedBatchItems.filter(b => b._type !== 'stage');
        const stageItems = this.selectedBatchItems.filter(b => b._type === 'stage');

        // 课程批次：并行拉详情
        const results = await Promise.allSettled(
          courseItems.map(b => API.batchReports.get(b.id))
        );
        for (let i = 0; i < courseItems.length; i++) {
          const row = courseItems[i];
          const key = row.rowKey || row.id;
          const r = results[i];
          if (r.status !== 'fulfilled' || !r.value) {
            this.batchStudents[key] = [];
            this.batchStudentSelection[key] = [];
            continue;
          }
          const evals = r.value.evaluations || {};
          let students = [];
          if (Array.isArray(evals)) {
            students = evals.map(e => ({ id: e.student_id, name: e.name })).filter(s => s.id);
          } else if (typeof evals === 'object' && evals !== null) {
            students = Object.entries(evals)
              .map(([sid, v]) => ({
                id: Number(sid),
                name: (v && typeof v === 'object' && v.name) || `学生${sid}`,
              }))
              .filter(s => s.id);
          }
          this.batchStudents[key] = students;
          this.batchStudentSelection[key] = students.map(s => s.id);
        }

        // 阶段批次：直接用行内 students（id=student_id, report_id 供导出映射）
        for (const row of stageItems) {
          const key = row.rowKey || row.id;
          const students = (row.students || []).map(s => ({
            id: s.id,
            name: s.name,
            report_id: s.report_id,
          }));
          this.batchStudents[key] = students;
          this.batchStudentSelection[key] = students.map(s => s.id);
        }
      } catch (e) {
        console.error('加载学生列表失败', e);
        this.$message.error('加载学生列表失败: ' + e.message);
      } finally {
        this.batchStudentsLoading = false;
      }
    },

    selectAllStudentsInBatch(batchId) {
      const all = (this.batchStudents[batchId] || []).map(s => s.id);
      this.batchStudentSelection[batchId] = [...all];
    },

    deselectAllStudentsInBatch(batchId) {
      this.batchStudentSelection[batchId] = [];
    },

    async executeBatchExport() {
      if (this.totalSelectedStudents === 0) {
        this.$message.warning('请至少选择 1 名学生');
        return;
      }
      this.batchExporting = true;
      try {
        // ---- 课程批次：exportMulti ----
        const courseItems = [];
        for (const row of this.selectedBatchItems) {
          if (row._type === 'stage' || !row.id) continue;
          const key = row.rowKey || row.id;
          const sel = this.batchStudentSelection[key] || [];
          if (sel.length > 0) courseItems.push({ batch_id: row.id, student_ids: sel });
        }

        // ---- 阶段批次：按 class_id 分组，report_ids 传后端过滤 ----
        const stageGroups = {};  // class_id -> {class_name, report_ids:[]}
        for (const row of this.selectedBatchItems) {
          if (row._type !== 'stage') continue;
          const key = row.rowKey || row.id;
          const selStudentIds = this.batchStudentSelection[key] || [];
          const stuList = this.batchStudents[key] || [];
          const reportIds = stuList
            .filter(s => selStudentIds.includes(s.id))
            .map(s => s.report_id)
            .filter(Boolean);
          if (!reportIds.length) continue;
          const cid = row.class_id;
          if (!stageGroups[cid]) stageGroups[cid] = { class_name: row.class_name, report_ids: [] };
          stageGroups[cid].report_ids.push(...reportIds);
        }

        let totalSuccess = 0;
        let totalFailed = 0;
        let firstOutputDir = '';

        if (courseItems.length > 0) {
          const result = await API.batchReports.exportMulti(courseItems, 'both');
          totalSuccess += result.success || 0;
          totalFailed += result.failed || 0;
          for (const it of (result.results || [])) {
            if (it.custom_path && !firstOutputDir) firstOutputDir = it.custom_path;
          }
        }

        for (const [cid, grp] of Object.entries(stageGroups)) {
          const result = await API.stageReports.exportClass(Number(cid), grp.report_ids);
          totalSuccess += result.success || 0;
          totalFailed += result.failed || 0;
          const first = (result.items || [])[0];
          if (first && first.output_dir && !firstOutputDir) firstOutputDir = first.output_dir;
        }

        this.batchExportResults = {
          success: totalSuccess,
          failed: totalFailed,
          results: [],
          errors: [],
          output_dir: firstOutputDir,
        };
        if (totalFailed === 0) {
          this.$message.success(`成功导出 ${totalSuccess} 份报告${firstOutputDir ? '（' + firstOutputDir + '）' : ''}`);
        } else if (totalSuccess === 0) {
          this.$message.error(`全部失败（${totalFailed}）`);
        } else {
          this.$message.warning(`部分成功：${totalSuccess} 成功，${totalFailed} 失败`);
        }
      } catch (e) {
        console.error('批量导出失败', e);
        this.$message.error('批量导出失败: ' + (e.message || e));
      } finally {
        this.batchExporting = false;
      }
    },

    onBatchExportDialogClose() {
      // 关闭后清掉结果，下次打开重新加载
      this.batchExportResults = null;
    },
  },
};
