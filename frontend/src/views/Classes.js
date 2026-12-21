/**
 * 班级管理页面
 * CRUD 表格
 */
const ClassesView = {
  // 作为独立路由使用时无 prop；内嵌到「教师与班级」页时由父组件传预选教师
  props: {
    presetTeacherId: { type: [Number, String], default: null },
    embedded: { type: Boolean, default: false },
  },
  template: `
    <div>
      <!-- 工具栏：默认只显示当前教师的班级 -->
      <div class="toolbar">
        <el-button type="success" @click="showCreateDialog">+ 新建班级</el-button>
        <span style="color:#606266;font-size:13px;">当前教师</span>
        <el-select v-model="filterTeacherId" placeholder="全部班级（未指定教师）" clearable style="width:180px"
          @change="onFilterTeacherChange">
          <el-option v-for="t in teacherList" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <span style="color:#909399;font-size:12px;">只显示该教师的班级；清除则显示全部</span>
      </div>

      <!-- 数据表格 -->
      <el-table :data="classes" v-loading="loading" stripe style="width:100%">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="班级名称" min-width="150" />
        <el-table-column label="归属教师" width="120">
          <template #default="{ row }">
            <span v-if="row.teacher_id">{{ teacherName(row.teacher_id) }}</span>
            <span v-else style="color:#c0c4cc">未分配</span>
          </template>
        </el-table-column>
        <el-table-column prop="schedule_day" label="上课日" width="120">
          <template #default="{ row }">{{ row.schedule_day || '-' }}</template>
        </el-table-column>
        <el-table-column prop="schedule_time" label="上课时间" width="120">
          <template #default="{ row }">{{ row.schedule_time || '-' }}</template>
        </el-table-column>
        <el-table-column prop="student_count" label="学生数" width="80" />
        <el-table-column label="课程仓库 / 分支" min-width="200">
          <template #default="{ row }">
            <span v-if="row.repo_path" style="color:#409eff">{{ shortRepoName(row.repo_path) }} · {{ row.branch }}</span>
            <span v-else style="color:#c0c4cc">未绑定</span>
          </template>
        </el-table-column>
        <el-table-column label="预设模板" width="150">
          <template #default="{ row }">
            <span v-if="row.preset_template_id" style="color:#67c23a">{{ presetTemplateName(row.preset_template_id) }}</span>
            <span v-else style="color:#c0c4cc">未设置</span>
          </template>
        </el-table-column>
        <el-table-column label="排序" width="90">
          <template #default="{ row, $index }">
            <el-button size="small" :disabled="$index === 0" @click="moveUp(row, $index)">▲</el-button>
            <el-button size="small" :disabled="$index === classes.length - 1" @click="moveDown(row, $index)">▼</el-button>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="viewStudents(row)">学生</el-button>
            <el-button size="small" @click="editClass(row)">编辑</el-button>
            <el-button size="small" type="danger" @click="deleteClass(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 创建/编辑对话框 -->
      <el-dialog v-model="dialogVisible" :title="isEditing ? '编辑班级' : '新建班级'" width="560px">
        <el-form :model="form" label-width="100px" size="small">
          <el-form-item label="班级名称" required>
            <el-input v-model="form.name" maxlength="30" />
          </el-form-item>
          <el-form-item label="归属教师">
            <el-select v-model="form.teacher_id" placeholder="未分配" clearable style="width:200px">
              <el-option v-for="t in teacherList" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="上课日">
            <el-select v-model="form.schedule_day" placeholder="选择" style="width:140px">
              <el-option label="周一" value="周一" />
              <el-option label="周二" value="周二" />
              <el-option label="周三" value="周三" />
              <el-option label="周四" value="周四" />
              <el-option label="周五" value="周五" />
              <el-option label="周六" value="周六" />
              <el-option label="周日" value="周日" />
            </el-select>
          </el-form-item>
          <el-form-item label="上课时间">
            <el-time-picker v-model="scheduleTime" placeholder="选择时间" format="HH:mm" style="width:140px"
              @change="v => form.schedule_time = v ? v.toTimeString().slice(0,5) : ''" />
          </el-form-item>
          <el-divider content-position="left">报告预设模板</el-divider>
          <el-form-item label="预设模板">
            <el-select v-model="form.preset_template_id" placeholder="未设置（用最近使用的模板）" style="width:100%" clearable>
              <el-option v-for="t in courseTemplates" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </el-form-item>
          <div style="font-size:12px;color:#909399;line-height:1.6;margin:-4px 0 8px 100px;">
            设置后，为该班级生成课程报告时会<b>自动采用此模板</b>，无需每次手动选择；留空则使用最近一次使用的模板。
          </div>
          <el-divider content-position="left">课程数据绑定</el-divider>
          <el-form-item label="课程仓库">
            <el-select v-model="form.repo_path" placeholder="不绑定（读取当前工作区）" style="width:100%" clearable
              @change="onRepoChange">
              <el-option v-for="r in repoList" :key="r.path" :label="r.name + ' — ' + r.path" :value="r.path" />
            </el-select>
          </el-form-item>
          <el-form-item label="课程分支">
            <el-select v-model="form.branch" placeholder="先选择课程仓库" style="width:100%"
              :disabled="!form.repo_path" filterable>
              <el-option v-for="b in branchOptions" :key="b" :label="b" :value="b" />
            </el-select>
          </el-form-item>
          <div style="font-size:12px;color:#909399;line-height:1.6;margin:-4px 0 8px 100px;">
            绑定后，生成报告时只读取该仓库此分支<b>已提交</b>的课程文件；不会切换分支、不影响 PyCharm / CLI 工作区。绑定随时可改。
          </div>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" @click="saveClass" :loading="saving">保存</el-button>
        </template>
      </el-dialog>
    </div>
  `,

  data() {
    return {
      classes: [],
      loading: false,

      dialogVisible: false,
      isEditing: false,
      editingId: null,
      saving: false,
      form: { name: '', schedule_day: '', schedule_time: '', repo_path: '', branch: '', preset_template_id: null, teacher_id: null },
      scheduleTime: null,
      repoList: [],
      branchOptions: [],
      teacherList: [],
      templateList: [],
      filterTeacherId: null,
    };
  },

  async mounted() {
    await this.loadTeachers();
    // 默认聚焦当前教师；若从教师页带 teacher_id 跳转，则预选该教师
    this.applyRouteTeacher();
    this.applyCurrentTeacher();
    await Promise.all([this.loadClasses(), this.loadRepos(), this.loadTemplates()]);
    // 独立路由下监听 hashchange；内嵌到教师页时由 prop 驱动，无需监听
    if (!this.embedded) window.addEventListener('hashchange', this._onHashChange);
  },

  computed: {
    /** 课程报告模板（阶段模板不可用于课程报告） */
    courseTemplates() {
      return (this.templateList || []).filter(t => (t.category || 'course') !== 'stage');
    },
  },

  watch: {
    presetTeacherId(val) {
      if (val) {
        this.applyRouteTeacher();
        this.loadClasses();
      }
    },
  },

  beforeUnmount() {
    if (!this.embedded) window.removeEventListener('hashchange', this._onHashChange);
  },

  methods: {
    _onHashChange() {
      if (Router.getHash() === 'classes') {
        this.applyRouteTeacher();
        this.loadClasses();
      }
    },

    applyRouteTeacher() {
      const params = Router.getParams();
      const raw = this.presetTeacherId || params.teacher_id;
      if (raw) {
        const tid = Number(raw);
        if (tid && this.teacherList.some(t => t.id === tid)) this.filterTeacherId = tid;
      }
    },

    applyCurrentTeacher() {
      // 若 URL 未指定教师，则默认用全局当前教师
      if (!this.filterTeacherId && this.$root && this.$root.currentTeacherId) {
        this.filterTeacherId = this.$root.currentTeacherId;
      }
    },

    async onFilterTeacherChange(val) {
      // 过滤切换同步到全局当前教师，工作台等页面保持一致
      const tid = val || null;
      try {
        await API.settings.save({ current_teacher_id: tid });
        if (this.$root) this.$root.currentTeacherId = tid;
      } catch (e) {
        this.$message.error('同步当前教师失败: ' + e.message);
      }
      await this.loadClasses();
    },

    async loadTeachers() {
      try {
        const result = await API.teachers.list();
        this.teacherList = result.items || [];
      } catch (e) {
        this.$message.error('加载教师列表失败: ' + e.message);
      }
    },

    teacherName(id) {
      const t = this.teacherList.find(x => x.id === id);
      return t ? t.name : '未知';
    },

    presetTemplateName(id) {
      const t = this.templateList.find(x => x.id === id);
      return t ? t.name : id;
    },

    async loadTemplates() {
      try {
        this.templateList = await API.templates.list();
      } catch (e) {
        console.error('加载模板列表失败:', e);
      }
    },

    async loadClasses() {
      this.loading = true;
      try {
        const result = await API.classes.list(this.filterTeacherId || undefined);
        this.classes = result.items || [];
      } catch (e) {
        this.$message.error('加载班级列表失败: ' + e.message);
      } finally {
        this.loading = false;
      }
    },

    async loadRepos() {
      try {
        const result = await API.classes.repos();
        this.repoList = result.items || [];
      } catch (e) {
        this.$message.error('加载课程仓库失败: ' + e.message);
      }
    },

    shortRepoName(path) {
      return String(path || '').split('/').filter(Boolean).pop() || path;
    },

    onRepoChange(path) {
      const repo = this.repoList.find(r => r.path === path);
      this.branchOptions = repo ? (repo.branches || []) : [];
      if (!repo) {
        this.form.branch = '';
        return;
      }
      if (!this.branchOptions.includes(this.form.branch)) {
        this.form.branch = repo.current_branch || this.branchOptions[0] || '';
      }
    },

    showCreateDialog() {
      this.isEditing = false;
      this.editingId = null;
      // 默认归属当前聚焦的教师（含从教师页预选跳转的场景）
      this.form = {
        name: '', schedule_day: '', schedule_time: '', repo_path: '', branch: '',
        preset_template_id: null, teacher_id: this.filterTeacherId || null,
      };
      this.branchOptions = [];
      this.scheduleTime = null;
      this.dialogVisible = true;
    },

    viewStudents(row) {
      Router.navigate('students');
    },

    editClass(row) {
      this.isEditing = true;
      this.editingId = row.id;
      this.form = {
        name: row.name,
        schedule_day: row.schedule_day || '',
        schedule_time: row.schedule_time || '',
        repo_path: row.repo_path || '',
        branch: row.branch || '',
        preset_template_id: row.preset_template_id || null,
        teacher_id: row.teacher_id || null,
      };
      this.onRepoChange(this.form.repo_path);
      if (row.schedule_time) {
        const [h, m] = row.schedule_time.split(':');
        const d = new Date();
        d.setHours(parseInt(h), parseInt(m), 0, 0);
        this.scheduleTime = d;
      }
      this.dialogVisible = true;
    },

    async saveClass() {
      if (!this.form.name) {
        this.$message.warning('班级名称不能为空');
        return;
      }
      if (!!this.form.repo_path !== !!this.form.branch) {
        this.$message.warning('课程仓库和分支需要同时选择，或同时留空');
        return;
      }
      this.saving = true;
      try {
        if (this.isEditing) {
          await API.classes.update(this.editingId, this.form);
          this.$message.success('班级已更新');
        } else {
          await API.classes.create(this.form);
          this.$message.success('班级已创建');
        }
        this.dialogVisible = false;
        await this.loadClasses();
      } catch (e) {
        this.$message.error('操作失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },

    async moveUp(row, index) {
      if (index === 0) return;
      const items = [...this.classes];
      // 交换数组中的位置
      [items[index - 1], items[index]] = [items[index], items[index - 1]];
      // 全部重新索引，确保顺序唯一
      const orders = items.map((item, i) => ({ id: item.id, sort_order: i }));
      try {
        await API.classes.reorder(orders);
        await this.loadClasses();
      } catch (e) {
        this.$message.error('上移失败: ' + e.message);
      }
    },

    async moveDown(row, index) {
      if (index === this.classes.length - 1) return;
      const items = [...this.classes];
      // 交换数组中的位置
      [items[index], items[index + 1]] = [items[index + 1], items[index]];
      // 全部重新索引，确保顺序唯一
      const orders = items.map((item, i) => ({ id: item.id, sort_order: i }));
      try {
        await API.classes.reorder(orders);
        await this.loadClasses();
      } catch (e) {
        this.$message.error('下移失败: ' + e.message);
      }
    },

    deleteClass(row) {
      this.$confirm(`确定删除班级「${row.name}」？`, '确认', {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
      }).then(async () => {
        try {
          await API.classes.delete(row.id);
          this.$message.success('已删除');
          await this.loadClasses();
        } catch (e) {
          this.$message.error('删除失败: ' + e.message);
        }
      }).catch(() => {});
    },
  },
};
