/**
 * 首页组件
 * 显示概览统计 + 快捷操作 + 最近草稿
 */
const DashboardView = {
  template: `
    <div>
      <h2 style="margin-bottom: 20px;">👋 欢迎使用课程报告生成工具</h2>

      <!-- 统计卡片 -->
      <div class="dashboard-stats">
        <el-card class="stat-card" shadow="hover">
          <div class="stat-icon">
            <el-icon :size="28" color="#409eff"><document-copy /></el-icon>
          </div>
          <div class="stat-number">{{ draftCount }}</div>
          <div class="stat-label">草稿数量</div>
        </el-card>
        <el-card class="stat-card" shadow="hover">
          <div class="stat-icon">
            <el-icon :size="28" color="#67c23a"><User /></el-icon>
          </div>
          <div class="stat-number">{{ studentCount }}</div>
          <div class="stat-label">学生总数</div>
        </el-card>
        <el-card class="stat-card" shadow="hover">
          <div class="stat-icon">
            <el-icon :size="28" color="#e6a23c"><circle-check-filled /></el-icon>
          </div>
          <div class="stat-number">{{ finalizedCount }}</div>
          <div class="stat-label">已导出报告</div>
        </el-card>
      </div>

      <!-- 快捷操作 -->
      <el-row :gutter="16" style="margin-bottom: 20px;">
        <el-col :span="8">
          <el-card class="dashboard-card dashboard-card-primary" shadow="hover" @click="Router.navigate('batch')">
            <el-icon :size="36" color="#fff" style="background:linear-gradient(135deg,#409eff,#667eea);padding:12px;border-radius:12px;"><Plus /></el-icon>
            <h3>生成报告</h3>
            <p>选择班级 → AI 生成 → 编辑 → 导出</p>
          </el-card>
        </el-col>
        <el-col :span="8">
          <el-card class="dashboard-card" shadow="hover" @click="Router.navigate('drafts')">
            <el-icon :size="36" color="#67c23a" style="background:rgba(103,194,58,0.1);padding:12px;border-radius:12px;"><Document /></el-icon>
            <h3>报告记录</h3>
            <p>查看课程报告与阶段报告，按类型筛选</p>
          </el-card>
        </el-col>
        <el-col :span="8">
          <el-card class="dashboard-card" shadow="hover" @click="Router.navigate('templates')">
            <el-icon :size="36" color="#e6a23c" style="background:rgba(230,162,60,0.1);padding:12px;border-radius:12px;"><Edit /></el-icon>
            <h3>模板管理</h3>
            <p>选择和预览报告模板</p>
          </el-card>
        </el-col>
      </el-row>

      <!-- 最近草稿 -->
      <el-card>
        <template #header>
          <span>📄 最近草稿</span>
        </template>
        <div v-if="recentDrafts.length === 0" class="empty-state">
          <p>暂无草稿，点击上方"新建报告"开始</p>
        </div>
        <el-table v-else :data="recentDrafts" stripe style="width: 100%">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="course_topic" label="课程名称" min-width="150" />
          <el-table-column label="类型" width="70">
            <template #default="{ row }">
              <el-tag v-if="row.record_type === 'batch_report'" size="small" type="primary">批量</el-tag>
              <el-tag v-else size="small" type="info">单份</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="180">
            <template #default="{ row }">
              {{ formatDate(row.updated_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openDraft(row)">
                打开
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>
  `,

  data() {
    return {
      draftCount: 0,
      studentCount: 0,
      finalizedCount: 0,
      recentDrafts: [],
    };
  },

  async mounted() {
    await this.loadStats();
    await this.loadRecentDrafts();
  },

  methods: {
    async loadStats() {
      try {
        const [drafts, students, batchDrafts, finalized, batchFinalized] = await Promise.all([
          API.reports.list({ page_size: 1 }),
          API.students.list({ page_size: 1 }),
          API.batchReports.listAll({ status: 'draft', page_size: 1 }),
          API.reports.list({ status: 'finalized', page_size: 1 }),
          API.batchReports.listAll({ status: 'finalized', page_size: 1 }),
        ]);
        this.draftCount = (drafts.total || 0) + (batchDrafts.total || 0);
        this.studentCount = students.total;
        this.finalizedCount = (finalized.total || 0) + (batchFinalized.total || 0);
      } catch (e) {
        console.error('加载统计失败:', e);
      }
    },

    async loadRecentDrafts() {
      try {
        const [records, batchRecords] = await Promise.all([
          API.reports.list({ page_size: 5 }),
          API.batchReports.listAll({ page_size: 5 }),
        ]);
        // 合并两种记录，标记类型，按 updated_at 排序取前 5
        const a = (records.items || []).map(r => ({ ...r, record_type: 'course_record' }));
        const b = (batchRecords.items || []).map(r => ({ ...r, record_type: 'batch_report' }));
        const merged = [...a, ...b].sort((x, y) => {
          const dx = new Date(x.updated_at || 0).getTime();
          const dy = new Date(y.updated_at || 0).getTime();
          return dy - dx;
        });
        this.recentDrafts = merged.slice(0, 5);
      } catch (e) {
        console.error('加载草稿列表失败:', e);
      }
    },

    openDraft(row) {
      if (row.record_type === 'batch_report') {
        this.Router.navigate('batch?id=' + row.id);
      } else {
        // 个人报告编辑已下线，统一引导至报告工作台
        this.$message.info('个人报告编辑已下线，请使用「报告工作台」生成报告');
        this.Router.navigate('batch');
      }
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
  },
};
