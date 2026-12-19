/**
 * 学生成长档案页面（P1）
 * - 顶部学生信息 + 统计块
 * - 中部五维成长曲线（内联 SVG，每维一条 polyline）
 * - 下部课程记录 / 掌握知识点 / 历次课评
 */
const GrowthView = {
  template: `
    <div v-loading="loading">
      <template v-if="!studentId">
        <el-empty description="请从学生管理页点击「成长档案」进入"></el-empty>
      </template>
      <template v-else-if="data">
        <!-- 学生信息 -->
        <el-card shadow="never" style="margin-bottom:16px;">
          <div style="display:flex;align-items:center;gap:14px;">
            <div style="width:48px;height:48px;border-radius:50%;background:linear-gradient(135deg,#3b6ef6,#66b1ff);color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:600;">
              {{ (data.student.name || '?').slice(0,1) }}
            </div>
            <div>
              <h2 style="margin:0;font-size:19px;">{{ data.student.name }}</h2>
              <div style="color:#909399;font-size:13px;margin-top:4px;">
                所属班级：{{ data.student.class_name || '未分配' }}
              </div>
            </div>
          </div>
        </el-card>

        <!-- 统计块 -->
        <el-row :gutter="14" style="margin-bottom:16px;">
          <el-col :span="6"><div style="background:#fff;border-radius:8px;padding:16px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,.06);"><div style="font-size:24px;font-weight:600;color:#3b6ef6;">{{ data.total_lessons }}</div><div style="font-size:12px;color:#909399;margin-top:4px;">已上课程</div></div></el-col>
          <el-col :span="6"><div style="background:#fff;border-radius:8px;padding:16px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,.06);"><div style="font-size:24px;font-weight:600;color:#3b6ef6;">{{ data.knowledge_points.length }}</div><div style="font-size:12px;color:#909399;margin-top:4px;">掌握知识点</div></div></el-col>
          <el-col :span="6"><div style="background:#fff;border-radius:8px;padding:16px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,.06);"><div style="font-size:24px;font-weight:600;color:#3b6ef6;">{{ avgScore }}</div><div style="font-size:12px;color:#909399;margin-top:4px;">当前平均五维</div></div></el-col>
          <el-col :span="6"><div style="background:#fff;border-radius:8px;padding:16px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,.06);"><div style="font-size:24px;font-weight:600;color:#3b6ef6;">{{ improvement }}</div><div style="font-size:12px;color:#909399;margin-top:4px;">较首课提升</div></div></el-col>
        </el-row>

        <!-- 五维成长曲线 -->
        <el-card shadow="never" style="margin-bottom:16px;">
          <template #header>
            <span>📈 五维成长曲线</span>
            <span style="color:#909399;font-size:12px;margin-left:10px;">横轴：课次　纵轴：0–5 分</span>
          </template>
          <template v-if="data.series.length && data.dimensions.length">
            <svg viewBox="0 0 640 260" width="100%" style="max-width:760px;display:block;margin:0 auto;">
              <!-- 网格 -->
              <g stroke="#e8edf4" stroke-width="1">
                <line v-for="i in 6" :key="'g'+i" x1="60" :y1="20 + (i-1)*40" x2="610" :y2="20 + (i-1)*40" />
              </g>
              <!-- Y 轴刻度 -->
              <g fill="#94a3b8" font-size="11" text-anchor="end">
                <text v-for="i in 6" :key="'y'+i" x="52" :y="24 + (i-1)*40">{{ 6 - i }}</text>
              </g>
              <!-- X 轴刻度 -->
              <g fill="#94a3b8" font-size="11" text-anchor="middle">
                <text v-for="(s, i) in data.series" :key="'x'+s.batch_id" v-show="showXLabel(i, data.series.length)" :x="xPos(i, data.series.length)" y="240">{{ i + 1 }}</text>
              </g>
              <!-- 每个维度一条折线 -->
              <polyline
                v-for="(dim, di) in data.dimensions" :key="'p'+dim.id"
                fill="none" :stroke="colors[di % colors.length]" stroke-width="2.5" stroke-linejoin="round"
                :points="linePoints(dim.id, data.series)"
              />
              <!-- 末端数据点 -->
              <g fill="#fff" stroke-width="2">
                <g v-for="(dim, di) in data.dimensions" :key="'c'+dim.id" :stroke="colors[di % colors.length]">
                  <circle v-if="data.series.length" :cx="xPos(data.series.length - 1, data.series.length)" :cy="yPos(scoreAt(data.series[data.series.length-1], dim.id))" r="3.5" />
                </g>
              </g>
            </svg>
            <div style="display:flex;flex-wrap:wrap;gap:14px;justify-content:center;margin-top:10px;">
              <span v-for="(dim, di) in data.dimensions" :key="'l'+dim.id" style="font-size:12px;color:#606266;">
                <i :style="{display:'inline-block',width:10,height:10,borderRadius:'2px',background:colors[di%colors.length],marginRight:5}"></i>{{ dim.name }}
              </span>
            </div>
          </template>
          <el-empty v-else description="暂无评分数据（在报告工作台打分后显示曲线）" :image-size="60"></el-empty>
        </el-card>

        <!-- 课程 / 知识点 / 课评 -->
        <el-row :gutter="16">
          <el-col :span="12">
            <el-card shadow="never">
              <template #header>📚 上过的课程</template>
              <div v-if="data.series.length">
                <div v-for="s in data.series" :key="'les'+s.batch_id" style="padding:10px 0;border-bottom:1px solid #f0f2f5;">
                  <div style="font-size:13px;font-weight:600;">{{ s.course_date || '—' }} · {{ s.course_topic || '未命名课程' }}</div>
                  <div style="font-size:12px;color:#909399;margin-top:4px;">
                    <template v-if="Object.keys(s.scores).length">五维：{{ scoreSummary(s) }}</template>
                    <template v-else>暂无评分</template>
                  </div>
                </div>
              </div>
              <el-empty v-else description="暂无课程记录" :image-size="50"></el-empty>
            </el-card>
          </el-col>
          <el-col :span="12">
            <el-card shadow="never" style="margin-bottom:16px;">
              <template #header>✅ 已掌握知识点</template>
              <div v-if="data.knowledge_points.length">
                <el-tag v-for="kp in data.knowledge_points" :key="kp.name" style="margin:0 6px 8px 0;" type="success">
                  {{ kp.name }} ×{{ kp.count }}
                </el-tag>
              </div>
              <el-empty v-else description="暂无知识点记录" :image-size="50"></el-empty>
            </el-card>
            <el-card shadow="never">
              <template #header>📝 历次课评</template>
              <el-collapse v-if="data.evaluations.length">
                <el-collapse-item v-for="(ev, i) in data.evaluations" :key="'ev'+ev.batch_id" :name="i">
                  <template #title>
                    <span style="font-size:13px;">{{ ev.course_date || '—' }} · {{ ev.course_topic || '课程' }}</span>
                  </template>
                  <div style="white-space:pre-wrap;font-size:13px;line-height:1.7;color:#606266;">{{ ev.evaluation || '（无课评内容）' }}</div>
                </el-collapse-item>
              </el-collapse>
              <el-empty v-else description="暂无课评" :image-size="50"></el-empty>
            </el-card>
          </el-col>
        </el-row>
      </template>
    </div>
  `,

  data() {
    return {
      loading: false,
      data: null,
      colors: ['#4f46e5', '#06b6d4', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6', '#ef4444'],
    };
  },

  computed: {
    studentId() {
      return Router.getParams().student_id || null;
    },
    avgScore() {
      if (!this.data || !this.data.series.length) return '—';
      let sum = 0, count = 0;
      for (const s of this.data.series) {
        for (const v of Object.values(s.scores)) { sum += v; count++; }
      }
      return count ? (sum / count).toFixed(1) : '—';
    },
    improvement() {
      if (!this.data || this.data.series.length < 2) return '—';
      const avg = (s) => {
        const vals = Object.values(s.scores);
        return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
      };
      const first = avg(this.data.series[0]);
      const last = avg(this.data.series[this.data.series.length - 1]);
      if (first === null || last === null) return '—';
      return (last - first >= 0 ? '↑' : '↓') + Math.abs(last - first).toFixed(1);
    },
  },

  async mounted() {
    if (!this.studentId) return;
    this.loading = true;
    try {
      this.data = await API.students.growth(this.studentId);
    } catch (e) {
      this.$message.error('加载成长档案失败: ' + e.message);
    } finally {
      this.loading = false;
    }
  },

  methods: {
    xPos(i, n) {
      return 60 + i * (610 - 60) / Math.max(n - 1, 1);
    },
    showXLabel(i, n) {
      // 课次多时按间隔显示刻度，避免标签挤在一起
      const step = Math.max(1, Math.ceil(n / 12));
      return i % step === 0 || i === n - 1;
    },
    yPos(score) {
      const v = score == null ? 0 : score;
      return 20 + (5 - v) / 5 * 200;
    },
    scoreAt(seriesItem, dimId) {
      if (!seriesItem || !seriesItem.scores) return null;
      const v = seriesItem.scores[String(dimId)];
      return v == null ? null : v;
    },
    linePoints(dimId, series) {
      return series.map((s, i) => {
        const v = this.scoreAt(s, dimId);
        if (v == null) return null;
        return `${this.xPos(i, series.length).toFixed(1)},${this.yPos(v).toFixed(1)}`;
      }).filter(Boolean).join(' ');
    },
    scoreSummary(s) {
      return this.data.dimensions.map((d) => {
        const v = this.scoreAt(s, d.id);
        return v == null ? '-' : v.toFixed(1);
      }).join(' / ');
    },
  },
};
