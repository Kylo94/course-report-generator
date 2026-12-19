/**
 * 课程库页面（P2）
 * - 左侧三级树：课程类型/阶段 › 章 › 节
 * - 右侧表单：节的名称/知识点/内容/两张默认图
 * - 顶部：新建阶段/章/节、搜索、批量导入、AI 识别
 */
const CourseLibraryView = {
  template: `
    <div v-loading="loading">
      <!-- 工具栏 -->
      <div class="toolbar" style="flex-wrap:wrap;gap:8px;">
        <el-button type="success" @click="showStageDialog">+ 新建阶段</el-button>
        <el-button @click="showChapterDialog" :disabled="!currentStage">+ 新建章</el-button>
        <el-button @click="showLessonDialog" :disabled="!currentChapter">+ 新建节</el-button>
        <el-divider direction="vertical"></el-divider>
        <el-input v-model="searchQ" placeholder="搜索课程/知识点" style="width:200px;" clearable @keyup.enter="doSearch">
          <template #append><el-button @click="doSearch">搜索</el-button></template>
        </el-input>
        <el-button @click="showImportDialog">📁 批量导入</el-button>
        <el-button @click="showAiDialog">🤖 AI 识别</el-button>
      </div>

      <!-- 搜索结果 -->
      <el-card v-if="searchResults" shadow="never" style="margin-bottom:14px;">
        <template #header>
          <span>搜索结果（{{ searchResults.length }}）</span>
          <el-button size="small" style="float:right;" @click="searchResults = null">关闭</el-button>
        </template>
        <div v-if="searchResults.length">
          <div v-for="r in searchResults" :key="r.id" style="padding:8px 0;border-bottom:1px solid #f0f2f5;cursor:pointer;" @click="openSearchResult(r)">
            <span style="font-weight:600;">{{ r.name }}</span>
            <span style="color:#909399;font-size:12px;margin-left:10px;">{{ r.path.course_type }} › {{ r.path.stage }} › {{ r.path.chapter }}</span>
          </div>
        </div>
        <el-empty v-else description="无匹配课程" :image-size="50"></el-empty>
      </el-card>

      <el-row :gutter="16">
        <!-- 左树 -->
        <el-col :span="8">
          <el-card shadow="never">
            <template #header>📚 课程库结构</template>
            <el-tree
              v-if="treeData.length"
              ref="treeRef"
              :data="treeData" :props="treeProps" node-key="key"
              :default-expanded-keys="defaultExpandedKeys" :expand-on-click-node="false"
              @node-click="onNodeClick"
            >
              <template #default="{ node, data }">
                <span>
                  <span style="margin-right:4px;">{{ data.icon || '·' }}</span>
                  <span :style="{color: currentKey === data.key ? '#3b6ef6' : '', fontWeight: currentKey === data.key ? 600 : 400}">{{ node.label }}</span>
                  <span v-if="data.source && data.source !== 'manual'" style="color:#c0c4cc;font-size:11px;margin-left:6px;">({{ data.source }})</span>
                </span>
              </template>
            </el-tree>
            <el-empty v-else description="暂无课程，点上方新建阶段" :image-size="60"></el-empty>
          </el-card>
        </el-col>

        <!-- 右侧表单 -->
        <el-col :span="16">
          <template v-if="currentLesson">
            <el-card shadow="never">
              <template #header>
                <span>编辑课程：{{ currentLesson.name }}</span>
                <span style="color:#909399;font-size:12px;margin-left:10px;">
                  {{ currentStageName }} › {{ currentChapterName }}
                </span>
                <el-button size="small" type="danger" style="float:right;" @click="deleteCurrentLesson">删除</el-button>
              </template>
              <el-form label-width="100px" size="small">
                <el-form-item label="课程名称">
                  <el-input v-model="lessonForm.name" maxlength="128"></el-input>
                </el-form-item>
                <el-form-item label="本节内容/知识点">
                  <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
                    <el-tag v-for="(kp, i) in lessonForm.knowledge_points" :key="i" closable @close="removeKp(i)">{{ kp }}</el-tag>
                    <el-tag v-if="!lessonForm.knowledge_points.length" type="info">（暂无知识点）</el-tag>
                  </div>
                  <div style="display:flex;gap:8px;">
                    <el-input v-model="newKp" placeholder="输入知识点后回车" @keyup.enter="addKp" style="max-width:260px;"></el-input>
                    <el-button @click="addKp">添加</el-button>
                  </div>
                </el-form-item>
                <el-form-item label="上课过程">
                  <el-input v-model="lessonForm.content" type="textarea" :rows="3" placeholder="可选：本节上课过程描述"></el-input>
                </el-form-item>
                <el-form-item label="默认图">
                  <div style="display:flex;gap:16px;">
                    <div style="text-align:center;">
                      <div v-if="currentLesson.default_showcase_image" style="margin-bottom:6px;">
                        <el-image :src="currentLesson.default_showcase_image" style="width:90px;height:60px;" fit="cover"></el-image>
                      </div>
                      <label class="el-button el-button--small">
                        默认作品图①
                        <input type="file" accept="image/*" style="display:none;" @change="e => uploadImage('works', e)">
                      </label>
                    </div>
                    <div style="text-align:center;">
                      <div v-if="currentLesson.default_process_image" style="margin-bottom:6px;">
                        <el-image :src="currentLesson.default_process_image" style="width:90px;height:60px;" fit="cover"></el-image>
                      </div>
                      <label class="el-button el-button--small">
                        默认过程图②
                        <input type="file" accept="image/*" style="display:none;" @change="e => uploadImage('process', e)">
                      </label>
                    </div>
                  </div>
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" @click="saveLesson" :loading="saving">保存课程</el-button>
                </el-form-item>
              </el-form>
            </el-card>
          </template>
          <template v-else-if="currentStage">
            <el-card shadow="never">
              <template #header>阶段：{{ currentStage.name }}（{{ currentStage.course_type }}）</template>
              <div style="color:#909399;margin-bottom:12px;">该阶段共 {{ chapters.length }} 章。点左侧的章或节查看详情，或点上方「新建章」。</div>
              <el-form label-width="100px" size="small" style="max-width:420px;">
                <el-form-item label="阶段名称"><el-input v-model="stageEditName"></el-input></el-form-item>
                <el-form-item>
                  <el-button type="primary" @click="saveStage">保存</el-button>
                  <el-button type="danger" @click="deleteStage">删除阶段</el-button>
                </el-form-item>
              </el-form>
            </el-card>
          </template>
          <template v-else-if="currentChapter">
            <el-card shadow="never">
              <template #header>章：{{ currentChapter.name }}</template>
              <div style="color:#909399;">点左侧的节查看详情，或点上方「新建节」。</div>
            </el-card>
          </template>
          <el-card v-else shadow="never">
            <el-empty description="从左侧选择课程，或在上方新建阶段"></el-empty>
          </el-card>
        </el-col>
      </el-row>

      <!-- 新建阶段弹窗 -->
      <el-dialog v-model="stageDialog" title="新建阶段" width="420px">
        <el-form label-width="90px">
          <el-form-item label="课程类型"><el-input v-model="stageForm.course_type" placeholder="如 Python / C++ / Scratch"></el-input></el-form-item>
          <el-form-item label="阶段名称"><el-input v-model="stageForm.name" placeholder="如 Level 1 / 初级"></el-input></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="stageDialog = false">取消</el-button>
          <el-button type="primary" @click="doCreateStage">创建</el-button>
        </template>
      </el-dialog>

      <!-- 新建章弹窗 -->
      <el-dialog v-model="chapterDialog" title="新建章" width="420px">
        <el-form label-width="90px">
          <el-form-item label="章名称"><el-input v-model="chapterForm.name" placeholder="如 第一章 基础语法"></el-input></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="chapterDialog = false">取消</el-button>
          <el-button type="primary" @click="doCreateChapter">创建</el-button>
        </template>
      </el-dialog>

      <!-- 新建节弹窗 -->
      <el-dialog v-model="lessonDialog" title="新建节" width="420px">
        <el-form label-width="90px">
          <el-form-item label="课程名称"><el-input v-model="lessonCreateForm.name" placeholder="如 第3课 循环结构"></el-input></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="lessonDialog = false">取消</el-button>
          <el-button type="primary" @click="doCreateLesson">创建</el-button>
        </template>
      </el-dialog>

      <!-- 批量导入弹窗 -->
      <el-dialog v-model="importDialog" title="文件夹批量导入" width="520px">
        <div style="color:#909399;font-size:12px;margin-bottom:10px;line-height:1.7;">
          目录结构：<code>根目录 / 阶段 / 章 / 节</code>。节名即课程名；节目录下放 <code>展示.jpg</code> / <code>过程.jpg</code> 会自动识别为默认图。
          <br />例：<code>课程库/Level 1/第一章 基础/第1课 循环/展示.jpg</code>。
          <br />注意：批量导入只建课程骨架和默认图，<b>不会从代码文件读取知识点</b>；导入后可用「AI 识别」或手动编辑补充知识点。
        </div>
        <el-form label-width="90px">
          <el-form-item label="目录路径"><el-input v-model="importFolder" placeholder="/abs/path/to/courses"></el-input></el-form-item>
        </el-form>
        <div v-if="importResult" style="background:#f0f9ff;padding:10px;border-radius:6px;font-size:13px;">
          新建阶段 {{ importResult.stages }} · 章 {{ importResult.chapters }} · 节 {{ importResult.lessons }}
          <span v-if="importResult.skipped && importResult.skipped.length"> · 跳过 {{ importResult.skipped.length }}</span>
        </div>
        <template #footer>
          <el-button @click="importDialog = false">关闭</el-button>
          <el-button type="primary" @click="doImport" :loading="importing">导入</el-button>
        </template>
      </el-dialog>

      <!-- AI 识别弹窗 -->
      <el-dialog v-model="aiDialog" title="AI 识别录入" width="520px">
        <el-form label-width="90px">
          <el-form-item label="目录路径"><el-input v-model="aiFolder" placeholder="可选：课程目录（分析代码）"></el-input></el-form-item>
          <el-form-item label="或粘贴文本"><el-input v-model="aiText" type="textarea" :rows="4" placeholder="每行一个知识点，第一行作为课程名"></el-input></el-form-item>
        </el-form>
        <div v-if="aiResult" style="background:#f0fdf4;padding:10px;border-radius:6px;font-size:13px;">
          识别课程：<b>{{ aiResult.name }}</b><br>知识点：{{ aiResult.knowledge_points.join('、') || '（无）' }}
          <el-button size="small" style="margin-top:8px;" @click="useAiResult">用此结果新建节</el-button>
        </div>
        <template #footer>
          <el-button @click="aiDialog = false">关闭</el-button>
          <el-button type="primary" @click="doAiParse" :loading="aiParsing">识别</el-button>
        </template>
      </el-dialog>
    </div>
  `,

  data() {
    return {
      loading: false,
      saving: false,
      stages: [],
      chapters: [],
      lessons: [],
      treeData: [],
      treeProps: { children: 'children', label: 'label' },
      defaultExpandedKeys: [],
      currentKey: null,
      currentStage: null,
      currentChapter: null,
      currentLesson: null,
      stageEditName: '',
      lessonForm: { name: '', knowledge_points: [], content: '' },
      newKp: '',
      // 弹窗
      stageDialog: false,
      stageForm: { course_type: '', name: '' },
      chapterDialog: false,
      chapterForm: { name: '' },
      lessonDialog: false,
      lessonCreateForm: { name: '' },
      importDialog: false,
      importFolder: '',
      importResult: null,
      importing: false,
      aiDialog: false,
      aiFolder: '',
      aiText: '',
      aiResult: null,
      aiParsing: false,
      searchQ: '',
      searchResults: null,
    };
  },

  computed: {
    currentStageName() { return this.currentStage ? this.currentStage.name : ''; },
    currentChapterName() { return this.currentChapter ? this.currentChapter.name : ''; },
  },

  async mounted() {
    await this.loadStages();
  },

  methods: {
    async loadStages() {
      this.loading = true;
      try {
        const r = await API.courses.stages();
        this.stages = r.items || [];
        this.buildTree();
      } catch (e) {
        this.$message.error('加载课程库失败: ' + e.message);
      } finally {
        this.loading = false;
      }
    },
    buildTree() {
      // 按 course_type 分组
      const byType = {};
      for (const st of this.stages) {
        (byType[st.course_type] = byType[st.course_type] || []).push(st);
      }
      // 异步加载章/节后重建；这里先建阶段层，章节点击时懒加载
      this.treeData = Object.entries(byType).map(([type, sts]) => ({
        key: 'type:' + type,
        label: type,
        icon: '📁',
        type: 'type',
        children: sts.map((st) => ({
          key: 'stage:' + st.id,
          label: st.name,
          icon: '📗',
          type: 'stage',
          data: st,
          children: [],
          loaded: false,
        })),
      }));
      // 默认展开到阶段层；用户手动展开的章/节由 el-tree 自己维护，互不干扰
      this.defaultExpandedKeys = this.treeData.flatMap((t) => [
        t.key, ...(t.children || []).map((s) => s.key),
      ]);
    },
    async onNodeClick(data) {
      this.currentKey = data.key;
      this.currentLesson = null;
      if (data.type === 'type') {
        this.currentStage = null;
        this.currentChapter = null;
        return;
      }
      if (data.type === 'stage') {
        this.currentStage = data.data;
        this.currentChapter = null;
        this.stageEditName = data.data.name;
        if (!data.loaded) {
          const r = await API.courses.chapters(data.data.id);
          // 局部替换：保持节点引用稳定，不影响其他已展开分支
          data.children.splice(0, data.children.length, ...(r.items || []).map((ch) => ({
            key: 'chapter:' + ch.id,
            label: ch.name,
            icon: '📘',
            type: 'chapter',
            data: ch,
            children: [],
            loaded: false,
          })));
          data.loaded = true;
          this.currentKey = data.key;
        }
        this.chapters = data.children.map((c) => c.data);
        return;
      }
      // stage / chapter 的父链
      this.currentStage = this.findStageOf(data);
      if (data.type === 'chapter') {
        this.currentChapter = data.data;
        if (!data.loaded) {
          const r = await API.courses.lessons(data.data.id);
          data.children.splice(0, data.children.length, ...(r.items || []).map((ls) => ({
            key: 'lesson:' + ls.id,
            label: ls.name,
            icon: '📄',
            type: 'lesson',
            data: ls,
            source: ls.source,
          })));
          data.loaded = true;
          this.currentKey = data.key;
        }
        return;
      }
      if (data.type === 'lesson') {
        this.currentChapter = this.findChapterOf(data);
        await this.openLesson(data.data.id);
      }
    },
    findStageOf(node) {
      for (const t of this.treeData) {
        for (const st of t.children || []) {
          if (st.key === node.key) return st.data;
          for (const ch of st.children || []) {
            if (ch.key === node.key || (ch.children || []).some((l) => l.key === node.key)) return st.data;
          }
        }
      }
      return null;
    },
    findChapterOf(node) {
      for (const t of this.treeData) {
        for (const st of t.children || []) {
          for (const ch of st.children || []) {
            if (ch.key === node.key) return ch.data;
          }
        }
      }
      return null;
    },
    async openLesson(id) {
      const ls = await API.courses.getLesson(id);
      this.currentLesson = ls;
      this.lessonForm = {
        name: ls.name,
        knowledge_points: Array.isArray(ls.knowledge_points) ? ls.knowledge_points : [],
        content: ls.content || '',
      };
    },
    addKp() {
      const v = (this.newKp || '').trim();
      if (v && !this.lessonForm.knowledge_points.includes(v)) {
        this.lessonForm.knowledge_points.push(v);
      }
      this.newKp = '';
    },
    removeKp(i) { this.lessonForm.knowledge_points.splice(i, 1); },
    async saveLesson() {
      if (!this.currentLesson) return;
      this.saving = true;
      try {
        const updated = await API.courses.updateLesson(this.currentLesson.id, {
          name: this.lessonForm.name,
          knowledge_points: this.lessonForm.knowledge_points,
          content: this.lessonForm.content,
        });
        this.currentLesson = updated;
        // 局部同步树节点名称，不整体重建（避免折叠）
        const node = this.findNodeByKey('lesson:' + updated.id);
        if (node) {
          node.label = updated.name;
          node.data = updated;
        }
        this.$message.success('课程已保存');
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },
    async deleteCurrentLesson() {
      if (!this.currentLesson) return;
      try {
        await this.$confirm(`确定删除「${this.currentLesson.name}」？`, '提示', { type: 'warning' });
        await API.courses.deleteLesson(this.currentLesson.id);
        this.$message.success('已删除');
        this.currentLesson = null;
        this.currentKey = null;
        await this.loadStages();
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$message.error('删除失败: ' + e.message);
      }
    },
    async uploadImage(kind, event) {
      const file = event.target.files && event.target.files[0];
      if (!file || !this.currentLesson) return;
      try {
        const r = await API.courses.uploadImage(this.currentLesson.id, kind, file);
        if (kind === 'works') this.currentLesson.default_showcase_image = r.url;
        else this.currentLesson.default_process_image = r.url;
        this.$message.success('默认图已上传');
      } catch (e) {
        this.$message.error('上传失败: ' + e.message);
      }
      event.target.value = '';
    },
    // 新建弹窗
    showStageDialog() { this.stageForm = { course_type: '', name: '' }; this.stageDialog = true; },
    async doCreateStage() {
      try {
        const st = await API.courses.createStage(this.stageForm);
        this.stageDialog = false;
        this.$message.success('阶段已创建');
        await this.loadStages();
        this.currentStage = st;
      } catch (e) {
        this.$message.error('创建失败: ' + e.message);
      }
    },
    async saveStage() {
      if (!this.currentStage) return;
      try {
        await API.courses.updateStage(this.currentStage.id, { name: this.stageEditName });
        this.$message.success('已保存');
        await this.loadStages();
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      }
    },
    async deleteStage() {
      if (!this.currentStage) return;
      try {
        await this.$confirm(`确定删除阶段「${this.currentStage.name}」及其下所有章、节？`, '警告', { type: 'warning' });
        await API.courses.deleteStage(this.currentStage.id);
        this.$message.success('已删除');
        this.currentStage = null;
        this.currentKey = null;
        await this.loadStages();
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$message.error('删除失败: ' + e.message);
      }
    },
    showChapterDialog() {
      if (!this.currentStage) return;
      this.chapterForm = { name: '' };
      this.chapterDialog = true;
    },
    async doCreateChapter() {
      try {
        const stageId = this.currentStage.id;
        await API.courses.createChapter({ stage_id: stageId, name: this.chapterForm.name });
        this.chapterDialog = false;
        this.$message.success('章已创建');
        // 局部刷新当前阶段的章列表，不重建整棵树（避免折叠）
        const node = this.findNodeByKey('stage:' + stageId);
        if (node) {
          const r = await API.courses.chapters(stageId);
          node.children = (r.items || []).map((ch) => ({
            key: 'chapter:' + ch.id, label: ch.name, icon: '📘', type: 'chapter',
            data: ch, children: [], loaded: false,
          }));
          node.loaded = true;
          this.chapters = r.items || [];
        }
      } catch (e) {
        this.$message.error('创建失败: ' + e.message);
      }
    },
    findNodeByKey(key) {
      for (const t of this.treeData) {
        if (t.key === key) return t;
        for (const st of t.children || []) {
          if (st.key === key) return st;
          for (const ch of st.children || []) {
            if (ch.key === key) return ch;
          }
        }
      }
      return null;
    },
    showLessonDialog() {
      if (!this.currentChapter) return;
      this.lessonCreateForm = { name: '' };
      this.lessonDialog = true;
    },
    async doCreateLesson() {
      try {
        const chapterId = this.currentChapter.id;
        await API.courses.createLesson({ chapter_id: chapterId, name: this.lessonCreateForm.name });
        this.lessonDialog = false;
        this.$message.success('节已创建');
        // 局部刷新当前章的节列表
        const node = this.findNodeByKey('chapter:' + chapterId);
        if (node) {
          const r = await API.courses.lessons(chapterId);
          node.children = (r.items || []).map((ls) => ({
            key: 'lesson:' + ls.id, label: ls.name, icon: '📄', type: 'lesson',
            data: ls, source: ls.source,
          }));
          node.loaded = true;
        }
      } catch (e) {
        this.$message.error('创建失败: ' + e.message);
      }
    },
    // 搜索
    async doSearch() {
      if (!this.searchQ.trim()) { this.searchResults = null; return; }
      try {
        this.searchResults = await API.courses.search(this.searchQ.trim());
      } catch (e) {
        this.$message.error('搜索失败: ' + e.message);
      }
    },
    openSearchResult(r) {
      this.searchResults = null;
      // 加载完整树并定位到该节
      this.currentKey = 'lesson:' + r.id;
      this.openLesson(r.id);
      this.$message.info('已加载课程：' + r.name + '（左侧树可继续浏览）');
    },
    // 批量导入
    showImportDialog() { this.importResult = null; this.importDialog = true; },
    async doImport() {
      if (!this.importFolder.trim()) { this.$message.warning('请填目录路径'); return; }
      this.importing = true;
      try {
        this.importResult = await API.courses.importFolder(this.importFolder.trim());
        this.$message.success('导入完成');
        await this.loadStages();
      } catch (e) {
        this.$message.error('导入失败: ' + e.message);
      } finally {
        this.importing = false;
      }
    },
    // AI 识别
    showAiDialog() { this.aiResult = null; this.aiDialog = true; },
    async doAiParse() {
      this.aiParsing = true;
      try {
        this.aiResult = await API.courses.aiParse({
          folder: this.aiFolder.trim() || undefined,
          text: this.aiText.trim() || undefined,
        });
      } catch (e) {
        this.$message.error('识别失败: ' + e.message);
      } finally {
        this.aiParsing = false;
      }
    },
    useAiResult() {
      if (!this.currentChapter || !this.aiResult) {
        this.$message.warning('请先在左侧选中一个章');
        return;
      }
      this.lessonCreateForm = { name: this.aiResult.name };
      this.aiDialog = false;
      this.lessonDialog = true;
    },
  },
};
