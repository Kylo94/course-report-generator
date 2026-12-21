/**
 * 课程库页面（卡片式）
 * 参照「瓦力课程中心」：课程方向标签 › 阶段 › 章 › 课，层层卡片展开。
 * - 顶部搜索 + 课程方向标签栏
 * - 面包屑逐级返回
 * - 彩色渐变卡片网格，点击卡片进入下一层
 * - 星标收藏（localStorage）
 * - 课程详情展示 AI 提炼的结构化字段（目标/知识点/过程/作业/词汇/练习）
 */
const CourseLibraryView = {
  template: `
    <div class="cl-page" v-loading="loading">
      <!-- 顶部：搜索 + 方向标签 -->
      <div class="cl-topbar">
        <div class="cl-search">
          <el-icon><Search /></el-icon>
          <input v-model="searchQ" placeholder="搜索课程名称或知识点，回车搜索" @keyup.enter="doSearch" />
          <span class="cl-search-hint">Enter ↵</span>
        </div>
        <button class="cl-fav-btn" @click="showFavorites = !showFavorites">
          <el-icon><Star /></el-icon> 我的收藏 {{ favoriteCount }}
        </button>
      </div>

      <!-- 统计条 -->
      <div class="cl-stats">
        <span><b>{{ typeNames.length }}</b> 课程方向</span>
        <span><b>{{ totalStages }}</b> 课程体系</span>
        <span><b>{{ tree.total_lessons || 0 }}</b> 节课</span>
        <span class="cl-io-actions">
          <button class="cl-io-btn" :disabled="!activeType" @click="exportCurrentCourse" title="导出当前课程方向">
            <el-icon><Download /></el-icon> 导出当前课程
          </button>
          <button class="cl-io-btn" @click="exportAllCourses">
            <el-icon><Download /></el-icon> 批量导出
          </button>
          <button class="cl-io-btn" @click="showCourseImportDialog">
            <el-icon><UploadFilled /></el-icon> 导入课程
          </button>
        </span>
      </div>

      <!-- 课程方向标签栏 -->
      <div class="cl-tabs">
        <button :class="['cl-tab', {active: activeType === ''}]" @click="goHome">全部课程</button>
        <button v-for="t in typeNames" :key="t" :class="['cl-tab', {active: activeType === t}]" @click="selectType(t)">
          <span class="cl-dot" :style="{background: typeColor(t)}"></span>{{ t }}
        </button>
      </div>

      <!-- 收藏抽屉 -->
      <div v-if="showFavorites" class="cl-panel">
        <div class="cl-panel-head">
          <h3>我的收藏</h3>
          <el-button size="small" text @click="showFavorites = false">关闭</el-button>
        </div>
        <div v-if="favoritesList.length" class="cl-card-grid">
          <div v-for="f in favoritesList" :key="f.key" class="cl-card" @click="openFavorite(f)">
            <div class="cl-card-cover" :style="{background: cardGradient(f.color)}">
              <span class="cl-card-emoji">{{ f.emoji }}</span>
              <span class="cl-card-badge">收藏的课程</span>
              <button class="cl-star on" @click.stop="toggleFavorite(f)">★</button>
            </div>
            <div class="cl-card-body">
              <div class="cl-card-title">{{ f.name }}</div>
              <div class="cl-card-sub">{{ f.path }}</div>
              <div class="cl-card-enter">查看课程 →</div>
            </div>
          </div>
        </div>
        <el-empty v-else description="还没有收藏，点击课程卡片上的星标" :image-size="60"></el-empty>
      </div>

      <!-- 搜索结果 -->
      <div v-if="searchResults" class="cl-panel">
        <div class="cl-panel-head">
          <h3>搜索结果（{{ searchResults.length }}）</h3>
          <el-button size="small" text @click="searchResults = null">关闭</el-button>
        </div>
        <div v-if="searchResults.length" class="cl-search-list">
          <div v-for="r in searchResults" :key="r.id" class="cl-search-item" @click="openSearchResult(r)">
            <div class="cl-search-item-main">
              <b>{{ r.name }}</b>
              <span class="cl-card-sub">{{ r.path.course_type }} › {{ r.path.stage }} › {{ r.path.chapter }}</span>
            </div>
            <div class="cl-kp-preview">
              <el-tag v-for="(kp, i) in (r.knowledge_points || []).slice(0, 5)" :key="i" size="small">{{ kp }}</el-tag>
            </div>
          </div>
        </div>
        <el-empty v-else description="无匹配课程" :image-size="60"></el-empty>
      </div>

      <!-- 主体：面包屑 + 卡片网格 -->
      <template v-if="!showFavorites && !searchResults">
        <div class="cl-breadcrumb">
          <span class="cl-crumb" @click="goHome">课程首页</span>
          <template v-for="(c, i) in crumbs" :key="i">
            <span class="cl-sep">›</span>
            <span :class="['cl-crumb', {current: i === crumbs.length - 1}]" @click="jumpTo(i)">{{ c.label }}</span>
          </template>
        </div>

        <div class="cl-section-title">
          <h2>{{ sectionTitle }}</h2>
          <span class="cl-section-sub">{{ sectionSubtitle }}</span>
        </div>

        <!-- 关卡1：课程方向（全部课程时） -->
        <div v-if="level === 'home'" class="cl-card-grid">
          <div v-for="t in typeNames" :key="t" class="cl-card" @click="selectType(t)">
            <div class="cl-card-cover" :style="{background: cardGradient(typeColor(t))}">
              <span class="cl-card-emoji">{{ typeEmoji(t) }}</span>
              <span class="cl-card-badge">课程方向</span>
              <button class="cl-star" :class="{on: isTypeFav(t)}" @click.stop="toggleTypeFav(t)">★</button>
            </div>
            <div class="cl-card-body">
              <div class="cl-card-title">{{ t }}</div>
              <div class="cl-card-sub">{{ stagesOfType(t).length }} 个课程体系 · {{ lessonsOfType(t) }} 节课</div>
              <div class="cl-card-enter">进入课程 →</div>
            </div>
          </div>
        </div>

        <!-- 关卡2：某方向下的阶段 -->
        <div v-else-if="level === 'type'" class="cl-card-grid">
          <div v-for="st in currentStages" :key="st.id" class="cl-card" @click="selectStage(st)">
            <div class="cl-card-cover" :style="{background: cardGradient(stageColor(st))}">
              <span class="cl-card-emoji">{{ stageEmoji(st) }}</span>
              <span class="cl-card-badge">课程体系</span>
              <button class="cl-star" :class="{on: isStageFav(st)}" @click.stop="toggleStageFav(st)">★</button>
            </div>
            <div class="cl-card-body">
              <div class="cl-card-title">{{ st.name }}</div>
              <div class="cl-card-sub">{{ st.chapters.length }} 个单元 · {{ countStageLessons(st) }} 节课</div>
              <div class="cl-card-enter">进入课程 →</div>
            </div>
          </div>
        </div>

        <!-- 关卡3：某阶段下的章 -->
        <div v-else-if="level === 'stage'" class="cl-card-grid">
          <div v-for="ch in currentChapters" :key="ch.id" class="cl-card" @click="selectChapter(ch)">
            <div class="cl-card-cover" :style="{background: cardGradient(chapterColor(ch))}">
              <span class="cl-card-emoji">{{ chapterEmoji(ch) }}</span>
              <span class="cl-card-badge">单元 / 主题</span>
              <button class="cl-star" :class="{on: isChapterFav(ch)}" @click.stop="toggleChapterFav(ch)">★</button>
            </div>
            <div class="cl-card-body">
              <div class="cl-card-title">{{ ch.name }}</div>
              <div class="cl-card-sub">{{ ch.lessons.length }} 节课</div>
              <div class="cl-card-enter">进入课程 →</div>
            </div>
          </div>
        </div>

        <!-- 关卡4：某章下的课列表 -->
        <div v-else-if="level === 'chapter'" class="cl-lesson-list">
          <div v-for="ls in currentLessons" :key="ls.id" class="cl-lesson-item" @click="openLesson(ls)">
            <div class="cl-lesson-icon" :style="{background: cardGradient(lessonColor(ls))}">{{ lessonEmoji(ls) }}</div>
            <div class="cl-lesson-info">
              <div class="cl-lesson-title">{{ ls.name }}</div>
              <div class="cl-lesson-kp">
                <el-tag v-for="(kp, i) in (ls.knowledge_points || []).slice(0, 6)" :key="i" size="small" type="info">{{ kp }}</el-tag>
                <span v-if="!ls.knowledge_points || !ls.knowledge_points.length" class="cl-muted">暂无知识点</span>
              </div>
            </div>
            <button class="cl-star" :class="{on: isLessonFav(ls)}" @click.stop="toggleLessonFav(ls)">★</button>
            <div class="cl-lesson-arrow">›</div>
          </div>
        </div>
      </template>

      <!-- 课程详情抽屉 -->
      <el-drawer v-model="detailVisible" size="560px" :with-header="false" class="cl-detail">
        <template v-if="currentLesson">
          <div class="cl-detail-head" :style="{background: cardGradient(lessonColor(currentLesson))}">
            <button class="cl-detail-close" @click="detailVisible = false">✕</button>
            <div class="cl-detail-emoji">{{ lessonEmoji(currentLesson) }}</div>
            <h2>{{ currentLesson.name }}</h2>
            <div class="cl-detail-path">{{ activeType }} › {{ currentStage && currentStage.name }} › {{ currentChapter && currentChapter.name }}</div>
            <div class="cl-detail-actions">
              <button class="cl-star" :class="{on: isLessonFav(currentLesson)}" @click.stop="toggleLessonFav(currentLesson)">
                {{ isLessonFav(currentLesson) ? '★ 已收藏' : '☆ 收藏' }}
              </button>
              <el-button size="small" type="primary" plain @click="editMode ? editMode = false : startEdit()">
                {{ editMode ? '取消编辑' : '编辑内容' }}
              </el-button>
            </div>
          </div>

          <div class="cl-detail-body" v-if="!editMode">
            <section class="cl-sec">
              <h3>🎯 学习目标</h3>
              <ul v-if="currentLesson.objectives && currentLesson.objectives.length">
                <li v-for="(o, i) in currentLesson.objectives" :key="i">{{ o }}</li>
              </ul>
              <p v-else class="cl-muted">暂无</p>
            </section>
            <section class="cl-sec">
              <h3>💡 知识点 / 技术点</h3>
              <div class="cl-kp-wrap">
                <el-tag v-for="(kp, i) in currentLesson.knowledge_points" :key="i">{{ kp }}</el-tag>
                <span v-if="!currentLesson.knowledge_points || !currentLesson.knowledge_points.length" class="cl-muted">暂无</span>
              </div>
            </section>
            <section class="cl-sec">
              <h3>📖 上课过程</h3>
              <p class="cl-prose">{{ currentLesson.process || '暂无' }}</p>
            </section>
            <section class="cl-sec">
              <h3>📝 课后作业</h3>
              <p class="cl-prose">{{ currentLesson.homework || '暂无' }}</p>
            </section>
            <section class="cl-sec" v-if="currentLesson.vocabulary && currentLesson.vocabulary.length">
              <h3>🔤 英文单词 / 词汇</h3>
              <div class="cl-kp-wrap">
                <el-tag v-for="(v, i) in currentLesson.vocabulary" :key="i" type="warning" effect="plain">{{ v }}</el-tag>
              </div>
            </section>
            <section class="cl-sec" v-if="currentLesson.exercises && currentLesson.exercises.length">
              <h3>✏️ 练习 / 思考题</h3>
              <ol>
                <li v-for="(e, i) in currentLesson.exercises" :key="i">{{ e }}</li>
              </ol>
            </section>
            <section class="cl-sec" v-if="currentLesson.source_path">
              <h3>📁 原始讲义</h3>
              <p class="cl-muted cl-mono">{{ currentLesson.source_path }}</p>
            </section>
          </div>

          <!-- 编辑模式 -->
          <div class="cl-detail-body" v-else>
            <el-form label-position="top" size="small">
              <el-form-item label="课程名称">
                <el-input v-model="editForm.name"></el-input>
              </el-form-item>
              <el-form-item label="学习目标（每行一条）">
                <el-input v-model="editForm.objectives" type="textarea" :rows="4"></el-input>
              </el-form-item>
              <el-form-item label="知识点 / 技术点（每行一条）">
                <el-input v-model="editForm.knowledge_points" type="textarea" :rows="5"></el-input>
              </el-form-item>
              <el-form-item label="上课过程">
                <el-input v-model="editForm.process" type="textarea" :rows="6"></el-input>
              </el-form-item>
              <el-form-item label="课后作业">
                <el-input v-model="editForm.homework" type="textarea" :rows="3"></el-input>
              </el-form-item>
              <el-form-item label="英文单词 / 词汇（每行一条）">
                <el-input v-model="editForm.vocabulary" type="textarea" :rows="3"></el-input>
              </el-form-item>
              <el-form-item label="练习 / 思考题（每行一条）">
                <el-input v-model="editForm.exercises" type="textarea" :rows="3"></el-input>
              </el-form-item>
            </el-form>
            <div class="cl-edit-actions">
              <el-button @click="editMode = false">取消</el-button>
              <el-button type="primary" @click="saveLesson" :loading="saving">保存</el-button>
              <el-button type="danger" plain @click="deleteLesson">删除课程</el-button>
            </div>
          </div>
        </template>
      </el-drawer>

      <!-- 课程库导入对话框 -->
      <el-dialog v-model="importVisible" title="导入课程库" width="480px"
        :close-on-click-modal="false">
        <el-alert type="info" :closable="false" style="margin-bottom:12px;"
          title="支持单个课程 ZIP 或批量 ZIP（manifest.json + images/）。导入将覆盖同名课程方向。" />
        <el-upload
          drag
          accept=".zip"
          :auto-upload="false"
          :limit="1"
          :on-change="handleCourseImportChange"
          ref="courseImportRef">
          <el-icon :size="40" style="color:#409eff;"><upload-filled /></el-icon>
          <div style="margin-top:8px;">将 .zip 文件拖拽到这里，或 <em>点击选择</em></div>
        </el-upload>
        <div v-if="importResult" :style="{
          marginTop: '12px', padding: '10px', borderRadius: '4px',
          background: importOk ? '#f0f9eb' : '#fef0f0',
          color: importOk ? '#67c23a' : '#f56c6c'
        }">
          {{ importResult }}
        </div>
        <template #footer>
          <el-button @click="importVisible = false">取消</el-button>
          <el-button type="primary" @click="submitCourseImport"
            :loading="importing" :disabled="!importFile">
            {{ importing ? '导入中...' : '开始导入' }}
          </el-button>
        </template>
      </el-dialog>
    </div>
  `,

  data() {
    return {
      loading: false,
      saving: false,
      tree: { types: [], total_lessons: 0 },
      // 层级导航：home / type / stage / chapter
      level: 'home',
      activeType: '',
      currentStage: null,
      currentChapter: null,
      crumbs: [],
      // 课程详情
      detailVisible: false,
      currentLesson: null,
      editMode: false,
      editForm: {},
      // 搜索
      searchQ: '',
      searchResults: null,
      // 收藏
      showFavorites: false,
      favorites: this.loadFavorites(),
      // 导入导出
      importVisible: false,
      importing: false,
      importFile: null,
      importResult: '',
      importOk: false,
    };
  },

  computed: {
    typeNames() {
      return (this.tree.types || []).map(t => t.name);
    },
    totalStages() {
      return (this.tree.types || []).reduce((n, t) => n + (t.stages || []).length, 0);
    },
    currentStages() {
      const t = (this.tree.types || []).find(x => x.name === this.activeType);
      return t ? t.stages : [];
    },
    currentChapters() {
      return this.currentStage ? this.currentStage.chapters : [];
    },
    currentLessons() {
      return this.currentChapter ? this.currentChapter.lessons : [];
    },
    sectionTitle() {
      if (this.level === 'home') return '全部课程';
      if (this.level === 'type') return this.activeType;
      if (this.level === 'stage') return this.currentStage ? this.currentStage.name : '';
      if (this.level === 'chapter') return this.currentChapter ? this.currentChapter.name : '';
      return '';
    },
    sectionSubtitle() {
      if (this.level === 'home') return `${this.typeNames.length} 个课程方向`;
      if (this.level === 'type') {
        const sts = this.currentStages;
        return `${sts.length} 个课程体系 · ${sts.reduce((n, s) => n + s.chapters.reduce((m, c) => m + c.lessons.length, 0), 0)} 节课`;
      }
      if (this.level === 'stage') return this.currentStage ? `${this.currentStage.chapters.length} 个单元 · ${this.countStageLessons(this.currentStage)} 节课` : '';
      if (this.level === 'chapter') return `${this.currentLessons.length} 节课`;
      return '';
    },
    favoriteCount() {
      return Object.keys(this.favorites || {}).length;
    },
    favoritesList() {
      const out = [];
      const all = this.flattenLessons();
      for (const f of this.favorites ? Object.values(this.favorites) : []) {
        const found = all.find(x => x.favKey === f.key);
        out.push(found || f);
      }
      return out;
    },
  },

  async mounted() {
    await this.loadTree();
  },

  methods: {
    // ---------- 导入 / 导出 ----------
    async exportCurrentCourse() {
      if (!this.activeType) {
        this.$message.warning('请先进入某个课程方向，再导出该课程');
        return;
      }
      try {
        const blob = await API.courses.exportCourse(this.activeType);
        API.saveBlob(blob, `course_${this.activeType}.zip`);
        this.$message.success(`已导出课程「${this.activeType}」`);
      } catch (e) {
        this.$message.error('导出失败: ' + e.message);
      }
    },

    async exportAllCourses() {
      try {
        const blob = await API.courses.exportAll();
        API.saveBlob(blob, 'courses_all.zip');
        this.$message.success('已批量导出全部课程');
      } catch (e) {
        this.$message.error('批量导出失败: ' + e.message);
      }
    },

    showCourseImportDialog() {
      this.importVisible = true;
      this.importFile = null;
      this.importResult = '';
      this.importOk = false;
    },

    handleCourseImportChange(file) {
      this.importFile = file.raw;
      this.importResult = '';
    },

    async submitCourseImport() {
      if (!this.importFile) {
        this.$message.warning('请先选择要导入的 ZIP 文件');
        return;
      }
      this.importing = true;
      this.importResult = '';
      try {
        const result = await API.courses.importZip(this.importFile);
        const items = (result.imported || []).map(x => `${x.name}(${x.lessons}节)`).join('、');
        this.importOk = true;
        this.importResult = `✅ 成功导入 ${result.count || 0} 个课程方向：${items}`;
        this.$message.success(`成功导入 ${result.count || 0} 个课程方向`);
        this.importFile = null;
        await this.loadTree();
        setTimeout(() => { this.importVisible = false; }, 1500);
      } catch (e) {
        this.importOk = false;
        this.importResult = '❌ ' + e.message;
        this.$message.error('导入失败: ' + e.message);
      } finally {
        this.importing = false;
      }
    },

    // ---------- 数据 ----------
    async loadTree() {
      this.loading = true;
      try {
        const r = await API.courses.tree();
        this.tree = r;
      } catch (e) {
        this.$message.error('加载课程库失败: ' + e.message);
      } finally {
        this.loading = false;
      }
    },
    flattenLessons() {
      const out = [];
      for (const t of (this.tree.types || [])) {
        for (const st of (t.stages || [])) {
          for (const ch of (st.chapters || [])) {
            for (const ls of (ch.lessons || [])) {
              out.push({
                ...ls,
                favKey: 'lesson:' + ls.id,
                path: `${t.name} › ${st.name} › ${ch.name}`,
                type: t.name,
                stageRef: st,
                chapterRef: ch,
                color: this.lessonColor(ls),
                emoji: this.lessonEmoji(ls),
              });
            }
          }
        }
      }
      return out;
    },

    // ---------- 导航 ----------
    goHome() {
      this.level = 'home';
      this.activeType = '';
      this.currentStage = null;
      this.currentChapter = null;
      this.crumbs = [];
      this.showFavorites = false;
      this.searchResults = null;
    },
    selectType(t) {
      this.activeType = t;
      this.currentStage = null;
      this.currentChapter = null;
      this.level = 'type';
      this.crumbs = [{ label: t }];
      this.showFavorites = false;
      this.searchResults = null;
    },
    selectStage(st) {
      this.currentStage = st;
      this.currentChapter = null;
      this.level = 'stage';
      this.crumbs = [{ label: this.activeType }, { label: st.name }];
    },
    selectChapter(ch) {
      this.currentChapter = ch;
      this.level = 'chapter';
      this.crumbs = [{ label: this.activeType }, { label: this.currentStage.name }, { label: ch.name }];
    },
    jumpTo(i) {
      if (i === 0) { this.selectType(this.activeType); return; }
      if (i === 1) { this.selectStage(this.currentStage); return; }
      if (i === 2) { this.selectChapter(this.currentChapter); return; }
    },
    stagesOfType(t) {
      const x = (this.tree.types || []).find(a => a.name === t);
      return x ? x.stages : [];
    },
    lessonsOfType(t) {
      return this.stagesOfType(t).reduce((n, s) => n + s.chapters.reduce((m, c) => m + c.lessons.length, 0), 0);
    },
    countStageLessons(st) {
      return st.chapters.reduce((n, c) => n + c.lessons.length, 0);
    },

    // ---------- 课程详情 ----------
    openLesson(ls) {
      this.currentLesson = ls;
      this.detailVisible = true;
      this.editMode = false;
    },
    startEdit() {
      const L = this.currentLesson;
      this.editForm = {
        name: L.name,
        objectives: (L.objectives || []).join('\n'),
        knowledge_points: (L.knowledge_points || []).join('\n'),
        process: L.process || '',
        homework: L.homework || '',
        vocabulary: (L.vocabulary || []).join('\n'),
        exercises: (L.exercises || []).join('\n'),
      };
      this.editMode = true;
    },
    splitLines(v) {
      return (v || '').split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    },
    async saveLesson() {
      if (!this.currentLesson) return;
      this.saving = true;
      try {
        const updated = await API.courses.updateLesson(this.currentLesson.id, {
          name: this.editForm.name,
          objectives: this.splitLines(this.editForm.objectives),
          knowledge_points: this.splitLines(this.editForm.knowledge_points),
          process: this.editForm.process,
          homework: this.editForm.homework,
          vocabulary: this.splitLines(this.editForm.vocabulary),
          exercises: this.splitLines(this.editForm.exercises),
        });
        Object.assign(this.currentLesson, {
          name: updated.name,
          objectives: updated.objectives,
          knowledge_points: updated.knowledge_points,
          process: updated.process,
          homework: updated.homework,
          vocabulary: updated.vocabulary,
          exercises: updated.exercises,
        });
        this.editMode = false;
        this.$message.success('已保存');
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },
    async deleteLesson() {
      if (!this.currentLesson) return;
      try {
        await this.$confirm(`确定删除「${this.currentLesson.name}」？`, '提示', { type: 'warning' });
        await API.courses.deleteLesson(this.currentLesson.id);
        this.$message.success('已删除');
        this.detailVisible = false;
        await this.loadTree();
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$message.error('删除失败: ' + e.message);
      }
    },

    // ---------- 搜索 ----------
    async doSearch() {
      const q = (this.searchQ || '').trim();
      if (!q) { this.searchResults = null; return; }
      try {
        this.searchResults = await API.courses.search(q, 50);
        this.showFavorites = false;
      } catch (e) {
        this.$message.error('搜索失败: ' + e.message);
      }
    },
    openSearchResult(r) {
      this.searchResults = null;
      const all = this.flattenLessons();
      const found = all.find(x => x.id === r.id);
      if (found) {
        this.activeType = found.type;
        this.currentStage = found.stageRef;
        this.currentChapter = found.chapterRef;
        this.level = 'chapter';
        this.crumbs = [
          { label: found.type },
          { label: found.stageRef.name },
          { label: found.chapterRef.name },
        ];
        this.openLesson(found);
      } else {
        this.$message.info('课程不在已加载的目录中');
      }
    },

    // ---------- 收藏 ----------
    loadFavorites() {
      try {
        return JSON.parse(localStorage.getItem('cl_favorites') || '{}');
      } catch (e) {
        return {};
      }
    },
    saveFavorites() {
      localStorage.setItem('cl_favorites', JSON.stringify(this.favorites || {}));
    },
    toggleFavorite(f) {
      const key = f.favKey || f.key;
      if (this.favorites[key]) {
        this.$delete(this.favorites, key);
      } else {
        this.$set(this.favorites, key, {
          key,
          name: f.name,
          path: f.path,
          emoji: f.emoji,
          color: f.color,
          lessonId: f.id,
        });
      }
      this.saveFavorites();
    },
    isLessonFav(ls) { return !!this.favorites['lesson:' + ls.id]; },
    toggleLessonFav(ls) {
      const key = 'lesson:' + ls.id;
      if (this.favorites[key]) {
        this.$delete(this.favorites, key);
      } else {
        this.$set(this.favorites, key, {
          key,
          name: ls.name,
          path: `${this.activeType} › ${(this.currentStage || {}).name || ''} › ${(this.currentChapter || {}).name || ''}`,
          emoji: this.lessonEmoji(ls),
          color: this.lessonColor(ls),
          lessonId: ls.id,
        });
      }
      this.saveFavorites();
    },
    isTypeFav(t) { return !!this.favorites['type:' + t]; },
    toggleTypeFav(t) {
      const key = 'type:' + t;
      if (this.favorites[key]) this.$delete(this.favorites, key);
      else this.$set(this.favorites, key, { key, name: t, path: '课程方向', emoji: this.typeEmoji(t), color: this.typeColor(t) });
      this.saveFavorites();
    },
    isStageFav(st) { return !!this.favorites['stage:' + st.id]; },
    toggleStageFav(st) {
      const key = 'stage:' + st.id;
      if (this.favorites[key]) this.$delete(this.favorites, key);
      else this.$set(this.favorites, key, { key, name: st.name, path: this.activeType, emoji: this.stageEmoji(st), color: this.stageColor(st) });
      this.saveFavorites();
    },
    isChapterFav(ch) { return !!this.favorites['chapter:' + ch.id]; },
    toggleChapterFav(ch) {
      const key = 'chapter:' + ch.id;
      if (this.favorites[key]) this.$delete(this.favorites, key);
      else this.$set(this.favorites, key, { key, name: ch.name, path: `${this.activeType} › ${(this.currentStage || {}).name || ''}`, emoji: this.chapterEmoji(ch), color: this.chapterColor(ch) });
      this.saveFavorites();
    },
    openFavorite(f) {
      if (f.lessonId) {
        const all = this.flattenLessons();
        const found = all.find(x => x.id === f.lessonId);
        if (found) {
          this.showFavorites = false;
          this.activeType = found.type;
          this.currentStage = found.stageRef;
          this.currentChapter = found.chapterRef;
          this.level = 'chapter';
          this.crumbs = [{ label: found.type }, { label: found.stageRef.name }, { label: found.chapterRef.name }];
          this.openLesson(found);
          return;
        }
      }
      if (f.key && f.key.startsWith('type:')) this.selectType(f.name);
    },

    // ---------- 视觉 ----------
    typeColor(t) {
      const palette = ['#7c5cf0', '#f59b2e', '#2ba7e0', '#ec5aa0', '#26b39c', '#e05252', '#5b7cf0', '#9b6cf0', '#3fae6a', '#d0803a', '#5aa0d0'];
      let h = 0;
      for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) >>> 0;
      return palette[h % palette.length];
    },
    stageColor(st) {
      return this.typeColor((this.activeType || '') + st.name);
    },
    chapterColor(ch) {
      return this.typeColor((this.activeType || '') + (this.currentStage ? this.currentStage.name : '') + ch.name);
    },
    lessonColor(ls) {
      return this.typeColor((this.activeType || '') + (ls.name || ''));
    },
    cardGradient(color) {
      return `linear-gradient(135deg, ${color} 0%, ${this.shade(color, -18)} 100%)`;
    },
    shade(hex, amt) {
      const c = hex.replace('#', '');
      const n = parseInt(c, 16);
      const r = Math.max(0, Math.min(255, (n >> 16) + amt));
      const g = Math.max(0, Math.min(255, ((n >> 8) & 0xff) + amt));
      const b = Math.max(0, Math.min(255, (n & 0xff) + amt));
      return '#' + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
    },
    typeEmoji(t) {
      const map = {
        'python': '🐍', 'Python': '🐍', 'c++': '💻', 'C++': '💻',
        'scratch': '🧩', '单片机': '🔌', '大颗粒': '🧱', '小颗粒': '🧱',
        '无人机': '🚁', '智趣科创': '🔬', '考级': '🏅', '3D打印': '🖨️',
      };
      return map[t] || '📚';
    },
    stageEmoji(st) {
      const n = st.name || '';
      if (/Demo/i.test(n)) return '🎬';
      if (/假期|暑假|寒假/.test(n)) return '🎉';
      if (/常规/.test(n)) return '📗';
      if (/Level|级/i.test(n)) return '📘';
      if (/考级|竞赛|奥赛|CSP/.test(n)) return '🏆';
      return '📕';
    },
    chapterEmoji(ch) {
      const n = ch.name || '';
      if (/单元/.test(n)) return '📦';
      if (/主题/.test(n)) return '🎯';
      if (/大纲/.test(n)) return '📋';
      return '📖';
    },
    lessonEmoji(ls) {
      const n = (ls && ls.name) || '';
      if (/游戏|大战|闯关/.test(n)) return '🎮';
      if (/机器人|小车|车/.test(n)) return '🤖';
      if (/无人机|飞行/.test(n)) return '🚁';
      if (/画图|绘画|画笔/.test(n)) return '🎨';
      if (/总结|复习|检测/.test(n)) return '📝';
      if (/入门|开始|第一课|第1课/.test(n)) return '🚀';
      return '⭐';
    },
  },
};
