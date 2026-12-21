/**
 * 五维评分组件
 * - 每个学生一张卡片一个实例，5 个滑块 0–5 step 0.5（可拖拽），默认 3
 * - 两种模式：
 *   1) 生成前（无 batchId）：本地暂存，变更 emit('change', studentId, scores)，随生成请求提交
 *   2) 生成后（有 batchId）：防抖保存到后端，emit('saved', ...)
 * - props: batchId, studentId, dimensions, scores（该生分数 dict）
 */
const ScorePanel = {
  props: {
    batchId: { type: Number, default: null },
    studentId: { type: Number, required: true },
    dimensions: { type: Array, default: () => [] },
    scores: { type: Object, default: () => ({}) },
  },
  emits: ['saved', 'change'],
  template: `
    <div v-if="dimensions.length" class="score-panel" style="margin:8px 0;padding:8px 10px;background:#f8fafc;border-radius:6px;">
      <div style="font-size:12px;color:#606266;margin-bottom:6px;">⭐ 五维评分（0–5，默认 3）<span v-if="!batchId" style="color:#909399;"> · 拖动作废，随生成提交</span></div>
      <div style="display:flex;flex-wrap:wrap;gap:8px 18px;">
        <div v-for="d in dimensions" :key="d.id" style="display:flex;align-items:center;gap:8px;min-width:200px;">
          <span style="font-size:12px;color:#606266;white-space:nowrap;width:80px;">{{ d.name }}</span>
          <el-slider v-model="local[d.id]" :min="0" :max="5" :step="0.5"
            :show-tooltip="true" style="flex:1;" @change="onChange" />
          <span style="font-size:12px;color:#3b6ef6;width:28px;text-align:right;">{{ local[d.id] }}</span>
        </div>
      </div>
      <div v-if="saving" style="font-size:11px;color:#409eff;margin-top:4px;">保存中…</div>
    </div>
  `,
  data() {
    return { local: {}, saving: false, timer: null };
  },
  watch: {
    scores: {
      immediate: true,
      handler() { this.initLocal(); },
    },
    dimensions: { handler() { this.initLocal(); } },
  },
  methods: {
    initLocal() {
      const next = {};
      for (const d of this.dimensions) {
        const v = this.scores && this.scores[String(d.id)];
        next[d.id] = v == null ? 3 : v;
      }
      this.local = next;
    },
    onChange() {
      // 生成前（无 batchId）：本地暂存并立即上报给父组件，随生成请求提交
      if (!this.batchId) {
        this.$emit('change', this.studentId, { ...this.local });
        return;
      }
      // 生成后：防抖 600ms 保存到后端
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.save(), 600);
    },
    /** 供父组件在生成前读取当前分数（生成时组装 payload） */
    currentScores() {
      return { ...this.local };
    },
    async save() {
      if (!this.batchId) return;
      this.saving = true;
      try {
        const payload = {};
        payload[String(this.studentId)] = {};
        for (const d of this.dimensions) {
          payload[String(this.studentId)][String(d.id)] = this.local[d.id];
        }
        await API.scores.put(this.batchId, payload);
        this.$emit('saved', this.studentId, payload[String(this.studentId)]);
      } catch (e) {
        this.$message && this.$message.error('评分保存失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },
  },
  beforeUnmount() {
    clearTimeout(this.timer);
  },
};
