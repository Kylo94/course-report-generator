/**
 * 教师与班级归属页面（P0）
 * - 运行模式：个人 / 校区（安装时选定，提示）
 * - 教师 CRUD + 设为当前教师
 * - 每位教师显示名下班级数，可「管理班级」进入该教师专属班级页
 */
const TeachersView = {
  template: `
    <div>
      <el-tabs v-model="activeTab" class="teacher-tabs">
        <el-tab-pane label="教师" name="teachers">
      <!-- 模式卡 -->
      <el-card shadow="never" style="margin-bottom:16px;">
        <template #header><span>运行模式</span><span style="color:#909399;font-size:12px;margin-left:8px;">建议安装时确定，之后固定</span></template>
        <el-radio-group v-model="appMode" @change="onModeChange">
          <el-radio-button value="personal">个人版</el-radio-button>
          <el-radio-button value="campus">校区版（多教师）</el-radio-button>
        </el-radio-group>
        <div style="color:#909399;font-size:13px;margin-top:10px;">
          {{ appMode === 'personal' ? '个人版：不区分教师，所有班级可见。' : '校区版：班级归属教师，可按当前教师过滤课评列表。' }}
        </div>
      </el-card>

      <!-- 当前教师 -->
      <el-card shadow="never" style="margin-bottom:16px;">
        <template #header>当前教师</template>
        <div style="display:flex;align-items:center;gap:12px;">
          <template v-if="currentTeacher">
            <el-tag type="success" size="large">{{ currentTeacher.name }}</el-tag>
            <el-button size="small" @click="clearCurrentTeacher">清除（不指定）</el-button>
          </template>
          <template v-else>
            <span style="color:#909399;">未指定（个人版通常无需指定）</span>
          </template>
        </div>
      </el-card>

      <!-- 教师表格 -->
      <div class="toolbar">
        <el-button type="success" @click="showCreateDialog">+ 新建教师</el-button>
        <span style="color:#909399;font-size:13px;">共 {{ teachers.length }} 位教师</span>
      </div>
      <el-table :data="teachers" v-loading="loading" stripe style="width:100%">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="name" label="姓名" min-width="140" />
        <el-table-column label="名下班级" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="classCount(row.id) ? 'primary' : 'info'">{{ classCount(row.id) }} 个</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="300" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" @click="setCurrent(row)">设为当前</el-button>
            <el-button size="small" @click="manageClasses(row)">管理班级</el-button>
            <el-button size="small" @click="editTeacher(row)">改名</el-button>
            <el-button size="small" type="danger" @click="deleteTeacher(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-dialog v-model="dialogVisible" :title="isEditing ? '编辑教师' : '新建教师'" width="420px">
        <el-form size="small" label-width="80px">
          <el-form-item label="姓名" required>
            <el-input v-model="form.name" maxlength="64" @keyup.enter="saveTeacher" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" @click="saveTeacher" :loading="saving">保存</el-button>
        </template>
      </el-dialog>
        </el-tab-pane>

        <el-tab-pane label="班级" name="classes">
          <view-classes :preset-teacher-id="classPresetTeacherId" embedded />
        </el-tab-pane>
      </el-tabs>
    </div>
  `,

  data() {
    return {
      teachers: [],
      allClasses: [],
      loading: false,
      saving: false,
      dialogVisible: false,
      isEditing: false,
      editingId: null,
      form: { name: '' },
      appMode: 'personal',
      currentTeacherId: null,
      activeTab: 'teachers',
      classPresetTeacherId: null,
    };
  },

  computed: {
    currentTeacher() {
      return this.teachers.find(t => t.id === this.currentTeacherId) || null;
    },
  },

  async mounted() {
    await this.loadAll();
    this.applyClassesRoute();
    window.addEventListener('hashchange', this._onHashChange);
  },

  beforeUnmount() {
    window.removeEventListener('hashchange', this._onHashChange);
  },

  _onHashChange() {
    this.applyClassesRoute();
  },

  applyClassesRoute() {
    // 兼容旧路由 #classes?teacher_id=X：落到教师页的班级 tab
    if (Router.getHash() === 'classes') {
      const tid = Router.getParams().teacher_id;
      this.classPresetTeacherId = tid ? Number(tid) : null;
      this.activeTab = 'classes';
    }
  },

  methods: {
    async loadAll() {
      this.loading = true;
      try {
        const [teachers, settings, classes] = await Promise.all([
          API.teachers.list(),
          API.settings.get(),
          API.classes.list(),
        ]);
        this.teachers = teachers.items || [];
        this.allClasses = classes.items || [];
        this.appMode = settings.app_mode || 'personal';
        this.currentTeacherId = settings.current_teacher_id || null;
        // 同步到全局，供其他视图过滤
        if (this.$root) this.$root.currentTeacherId = this.currentTeacherId;
      } catch (e) {
        this.$message.error('加载教师信息失败: ' + e.message);
      } finally {
        this.loading = false;
      }
    },

    classCount(teacherId) {
      return this.allClasses.filter(c => c.teacher_id === teacherId).length;
    },

    manageClasses(row) {
      // 切到班级 tab，并预选该教师（同一页内完成，不再跳路由）
      this.classPresetTeacherId = row.id;
      this.activeTab = 'classes';
    },

    async onModeChange(val) {
      try {
        await API.settings.save({ app_mode: val });
        this.$message.success('运行模式已切换为' + (val === 'campus' ? '校区版' : '个人版'));
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      }
    },

    async setCurrent(row) {
      try {
        await API.settings.save({ current_teacher_id: row.id });
        this.currentTeacherId = row.id;
        if (this.$root) this.$root.currentTeacherId = row.id;
        this.$message.success(`当前教师：${row.name}`);
      } catch (e) {
        this.$message.error('设置失败: ' + e.message);
      }
    },

    async clearCurrentTeacher() {
      try {
        await API.settings.save({ current_teacher_id: null });
        this.currentTeacherId = null;
        if (this.$root) this.$root.currentTeacherId = null;
        this.$message.success('已清除当前教师');
      } catch (e) {
        this.$message.error('清除失败: ' + e.message);
      }
    },

    showCreateDialog() {
      this.isEditing = false;
      this.editingId = null;
      this.form = { name: '' };
      this.dialogVisible = true;
    },

    editTeacher(row) {
      this.isEditing = true;
      this.editingId = row.id;
      this.form = { name: row.name };
      this.dialogVisible = true;
    },

    async saveTeacher() {
      const name = (this.form.name || '').trim();
      if (!name) { this.$message.warning('请输入姓名'); return; }
      this.saving = true;
      try {
        if (this.isEditing) {
          await API.teachers.update(this.editingId, { name });
          this.$message.success('已更新');
        } else {
          await API.teachers.create({ name });
          this.$message.success('已新建');
        }
        this.dialogVisible = false;
        await this.loadAll();
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },

    async deleteTeacher(row) {
      try {
        await this.$confirm(
          `确定删除教师「${row.name}」？其名下班级将变为未分配，不会被删除。`,
          '提示', { type: 'warning' }
        );
      } catch { return; }
      try {
        await API.teachers.delete(row.id);
        if (this.currentTeacherId === row.id) {
          this.currentTeacherId = null;
          if (this.$root) this.$root.currentTeacherId = null;
        }
        this.$message.success('已删除');
        await this.loadAll();
      } catch (e) {
        this.$message.error('删除失败: ' + e.message);
      }
    },
  },
};
