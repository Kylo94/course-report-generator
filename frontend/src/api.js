/**
 * API 客户端
 * 封装 HTTP 请求，统一错误处理
 */

const API = {
  baseURL: '',

  async request(method, url, data = null) {
    const opts = {
      method,
      headers: { 'Content-Type': 'application/json' },
    };
    if (data && method !== 'GET') {
      opts.body = JSON.stringify(data);
    }
    try {
      const resp = await fetch(this.baseURL + url, opts);
      if (resp.status === 204) return null;
      const json = await resp.json();
      if (!resp.ok) {
        const detail = json.detail || `HTTP ${resp.status}`;
        const err = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
        // 附带状态码/原始 detail，便于调用方区分「任务已过期(404)」等可预期情况
        err.status = resp.status;
        err.detail = json.detail;
        throw err;
      }
      return json;
    } catch (err) {
      if (err.message.includes('Failed to fetch')) {
        throw new Error('无法连接后端服务，请确认服务已启动');
      }
      throw err;
    }
  },

  get(url) { return this.request('GET', url); },
  post(url, data) { return this.request('POST', url, data); },
  put(url, data) { return this.request('PUT', url, data); },
  patch(url, data) { return this.request('PATCH', url, data); },
  delete(url) { return this.request('DELETE', url); },

  // 文件上传
  async upload(url, file) {
    const formData = new FormData();
    formData.append('file', file);
    const resp = await fetch(this.baseURL + url, { method: 'POST', body: formData });
    if (!resp.ok) {
      const json = await resp.json();
      throw new Error(json.detail || '上传失败');
    }
    return resp.json();
  },

  // 文件下载（返回 Blob，配合 saveBlob 使用）
  async download(url) {
    const resp = await fetch(this.baseURL + url);
    if (!resp.ok) {
      let detail = `下载失败: HTTP ${resp.status}`;
      try { const json = await resp.json(); detail = json.detail || detail; } catch (e) { /* ignore */ }
      throw new Error(detail);
    }
    return resp.blob();
  },

  // 触发浏览器保存 Blob 为文件
  saveBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },

  // =====================
  // 报告 API
  // =====================
  reports: {
    create(data) { return API.post('/api/reports', data); },
    list(params = {}) {
      const q = new URLSearchParams();
      if (params.class_id) q.set('class_id', params.class_id);
      if (params.student_id) q.set('student_id', params.student_id);
      if (params.status) q.set('status', params.status);
      if (params.keyword) q.set('keyword', params.keyword);
      if (params.page) q.set('page', params.page);
      if (params.page_size) q.set('page_size', params.page_size);
      const qs = q.toString();
      return API.get(`/api/reports${qs ? '?' + qs : ''}`);
    },
    get(id) { return API.get(`/api/reports/${id}`); },
    update(id, data) { return API.put(`/api/reports/${id}`, data); },
    patch(id, data) { return API.patch(`/api/reports/${id}`, data); },
    delete(id) { return API.delete(`/api/reports/${id}`); },
    drafts(params = {}) {
      const q = new URLSearchParams();
      if (params.class_id) q.set('class_id', params.class_id);
      if (params.status) q.set('status', params.status);
      if (params.keyword) q.set('keyword', params.keyword);
      if (params.type) q.set('type', params.type);
      if (params.report_type) q.set('report_type', params.report_type);
      if (params.template_id) q.set('template_id', params.template_id);
      if (params.date_from) q.set('date_from', params.date_from);
      if (params.date_to) q.set('date_to', params.date_to);
      if (params.sort_by) q.set('sort_by', params.sort_by);
      if (params.sort_dir) q.set('sort_dir', params.sort_dir);
      if (params.page) q.set('page', params.page);
      if (params.page_size) q.set('page_size', params.page_size);
      const qs = q.toString();
      return API.get(`/api/drafts${qs ? '?' + qs : ''}`);
    },
    batchDelete(ids) { return API.post('/api/reports/batch-delete', { ids }); },
    updateStatus(id, status) { return API.patch(`/api/reports/${id}/status`, { status }); },
    export(id, templateId = 'minimal', layoutConfig = null, outputDir = null, screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null) {
      const body = { template_id: templateId };
      if (layoutConfig) body.layout_config = layoutConfig;
      if (outputDir) body.output_dir = outputDir;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return API.post(`/api/reports/${id}/export`, body);
    },
    exportWord(id, templateId = 'minimal', layoutConfig = null, outputDir = null, screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null) {
      const body = { template_id: templateId };
      if (layoutConfig) body.layout_config = layoutConfig;
      if (outputDir) body.output_dir = outputDir;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return API.post(`/api/reports/${id}/export-word`, body);
    },
    batchGenerate(data) { return API.post('/api/reports/batch', data); },
    // 后台任务版：启动后立即返回 task_id，真实阶段进度可查询、可取消
    batchGenerateAsync(data) { return API.post('/api/reports/batch/async', data); },
    batchTaskStatus(taskId) { return API.get(`/api/reports/batch/task/${taskId}`); },
    batchTaskCancel(taskId) { return API.post(`/api/reports/batch/task/${taskId}/cancel`, {}); },
    // 推断课程阶段（课程名旁芯片显示，含判断来源）
    courseStage(classId, folder = '', override = 'auto') {
      const q = new URLSearchParams();
      q.set('class_id', classId);
      q.set('folder', folder || '');
      q.set('override', override || 'auto');
      return API.get(`/api/reports/course-stage?${q.toString()}`);
    },
    // 单个学生评价失败后重试（无需整批重来）
    retryEvaluation(batchId, studentId, data = {}) {
      return API.post(`/api/batch-reports/${batchId}/evaluations/${studentId}/retry`, data);
    },

    preview(id, templateId = 'minimal', layoutConfig = null, screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null) {
      // 预览接口返回 HTML（非 JSON），需要用 fetch 直接获取文本
      const body = { template_id: templateId };
      if (layoutConfig) body.layout_config = layoutConfig;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return fetch(API.baseURL + `/api/reports/${id}/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(r => {
        if (!r.ok) throw new Error('预览生成失败: HTTP ' + r.status);
        return r.text();
      });
    },
  },

  // =====================
  // 学生 API
  // =====================
  students: {
    list(params = {}) {
      const q = new URLSearchParams();
      if (params.keyword) q.set('keyword', params.keyword);
      if (params.class_id) q.set('class_id', params.class_id);
      if (params.page) q.set('page', params.page);
      if (params.page_size) q.set('page_size', params.page_size);
      const qs = q.toString();
      return API.get(`/api/students${qs ? '?' + qs : ''}`);
    },
    get(id) { return API.get(`/api/students/${id}`); },
    create(data) { return API.post('/api/students', data); },
    update(id, data) { return API.patch(`/api/students/${id}`, data); },
    delete(id) { return API.delete(`/api/students/${id}`); },
    batchCreate(data) { return API.post('/api/students/batch', data); },
    classes(id) { return API.get(`/api/students/${id}/classes`); },
    growth(id) { return API.get(`/api/students/${id}/growth`); },
    transfer(id, data) { return API.post(`/api/students/${id}/transfer`, data); },
    unenroll(id) { return API.post(`/api/students/${id}/unenroll`, {}); },
    enroll(id, data) { return API.post(`/api/students/${id}/enroll`, data); },
    exportCsv(params = {}) {
      const q = new URLSearchParams();
      if (params.keyword) q.set('keyword', params.keyword);
      if (params.class_id) q.set('class_id', params.class_id);
      if (params.base_level) q.set('base_level', params.base_level);
      const qs = q.toString();
      return API.baseURL + `/api/students/export-csv${qs ? '?' + qs : ''}`;
    },
    batchDelete(ids) { return API.post('/api/students/batch-delete', { ids }); },
  },

  // =====================
  // 班级 API
  // =====================
  classes: {
    list(teacherId) {
      const qs = teacherId ? `?teacher_id=${teacherId}` : '';
      return API.get(`/api/classes${qs}`);
    },
    get(id) { return API.get(`/api/classes/${id}`); },
    create(data) { return API.post('/api/classes', data); },
    update(id, data) { return API.patch(`/api/classes/${id}`, data); },
    delete(id) { return API.delete(`/api/classes/${id}`); },
    reorder(orders) { return API.patch('/api/classes/reorder', { orders }); },
    repos() { return API.get('/api/classes/repos'); },
    repoBranches(path) { return API.get('/api/classes/repo-branches?path=' + encodeURIComponent(path)); },
    workspace(path) { return API.get('/api/classes/workspace?path=' + encodeURIComponent(path)); },
    switchWorkspace(data) { return API.post('/api/classes/workspace/switch', data); },
  },

  // =====================
  // 教师 API
  // =====================
  teachers: {
    list() { return API.get('/api/teachers'); },
    get(id) { return API.get(`/api/teachers/${id}`); },
    create(data) { return API.post('/api/teachers', data); },
    update(id, data) { return API.patch(`/api/teachers/${id}`, data); },
    delete(id) { return API.delete(`/api/teachers/${id}`); },
  },

  dimensions: {
    list(includeInactive = false) { return API.get(`/api/dimensions${includeInactive ? '?include_inactive=true' : ''}`); },
    create(data) { return API.post('/api/dimensions', data); },
    update(id, data) { return API.patch(`/api/dimensions/${id}`, data); },
    delete(id) { return API.delete(`/api/dimensions/${id}`); },
  },

  scores: {
    get(batchId) { return API.get(`/api/batch-reports/${batchId}/scores`); },
    put(batchId, scores) { return API.put(`/api/batch-reports/${batchId}/scores`, { scores }); },
  },

  courses: {
    tree() { return API.get('/api/course-tree'); },
    stages(courseType) { return API.get(`/api/course-stages${courseType ? '?course_type=' + encodeURIComponent(courseType) : ''}`); },
    createStage(data) { return API.post('/api/course-stages', data); },
    updateStage(id, data) { return API.patch(`/api/course-stages/${id}`, data); },
    deleteStage(id) { return API.delete(`/api/course-stages/${id}`); },
    chapters(stageId) { return API.get(`/api/course-stages/${stageId}/chapters`); },
    createChapter(data) { return API.post('/api/course-chapters', data); },
    updateChapter(id, data) { return API.patch(`/api/course-chapters/${id}`, data); },
    deleteChapter(id) { return API.delete(`/api/course-chapters/${id}`); },
    lessons(chapterId) { return API.get(`/api/course-chapters/${chapterId}/lessons`); },
    createLesson(data) { return API.post('/api/course-lessons', data); },
    getLesson(id) { return API.get(`/api/course-lessons/${id}`); },
    updateLesson(id, data) { return API.patch(`/api/course-lessons/${id}`, data); },
    deleteLesson(id) { return API.delete(`/api/course-lessons/${id}`); },
    search(q, limit = 20) { return API.get(`/api/course-lessons/search?q=${encodeURIComponent(q)}&limit=${limit}`); },
    importFolder(folder) { return API.post('/api/course-lessons/import-folder', { folder }); },
    importRefined(subject, lessons, clearSubject) { return API.post('/api/course-lessons/import-refined', { subject, lessons, clear_subject: !!clearSubject }); },
    aiParse(data) { return API.post('/api/course-lessons/ai-parse', data); },
    uploadImage(lessonId, kind, file) { return API.upload(`/api/course-lessons/${lessonId}/default-image?kind=${kind}`, file); },
    exportCourse(courseType) { return API.download(`/api/course-library/export?course_type=${encodeURIComponent(courseType)}`); },
    exportAll() { return API.download('/api/course-library/export-all'); },
    importZip(file) { return API.upload('/api/course-library/import', file); },
  },

  // =====================
  // AI API
  // =====================
  ai: {
    generate(data) { return API.post('/api/ai/generate', data); },
    regenerate(data) { return API.post('/api/ai/regenerate', data); },
    providers() { return API.get('/api/ai/providers'); },
    testConnection() { return API.post('/api/ai/test-connection', {}); },
  },

  // =====================
  // 项目分析 API
  // =====================
  projects: {
    scan(data) { return API.post('/api/projects/scan', data); },
    listDir(data) { return API.post('/api/projects/list-dir', data); },
    scanScreenshots(data) { return API.post('/api/projects/scan-screenshots', data); },
    gitObjectives(data) { return API.post('/api/projects/git-objectives', data); },
    listCodeFiles(data) { return API.post('/api/projects/list-code-files', data); },
    writeHeaderComment(data) { return API.post('/api/projects/write-header-comment', data); },
  },

  // =====================
  // 资产管理
  // =====================
  assets: {
    uploadScreenshot(file) { return API.upload('/api/assets/screenshot', file); },
    uploadLogo(file) { return API.upload('/api/assets/logo', file); },
    getLogo() { return API.get('/api/assets/logo'); },
  },

  // =====================
  // 导入 API
  // =====================
  importStudents(file) { return API.upload('/api/import/students', file); },
  importWord(file) { return API.upload('/api/import/word', file); },

  // =====================
  // 系统设置 API
  // =====================
  logs: {
    summary() { return API.get('/api/logs/summary'); },
    cleanup(data) { return API.post('/api/logs/cleanup', data || {}); },
  },
  settings: {
    get() { return API.get('/api/settings'); },
    save(data) { return API.put('/api/settings', data); },
  },

  // =====================
  // 批量报告 API
  // =====================
  batchReports: {
    get(id) { return API.get(`/api/batch-reports/${id}`); },
    list(classId, params = {}) {
      const q = new URLSearchParams({ class_id: classId });
      if (params.page) q.set('page', params.page);
      if (params.page_size) q.set('page_size', params.page_size);
      return API.get(`/api/batch-reports?${q.toString()}`);
    },
    listAll(params = {}) {
      const q = new URLSearchParams();
      if (params.class_id) q.set('class_id', params.class_id);
      if (params.keyword) q.set('keyword', params.keyword);
      if (params.status) q.set('status', params.status);
      if (params.page) q.set('page', params.page);
      if (params.page_size) q.set('page_size', params.page_size);
      const qs = q.toString();
      return API.get(`/api/batch-reports${qs ? '?' + qs : ''}`);
    },
    update(id, data) { return API.patch(`/api/batch-reports/${id}`, data); },
    updateStatus(id, status) { return API.patch(`/api/batch-reports/${id}/status`, { status }); },
    delete(id) { return API.delete(`/api/batch-reports/${id}`); },
    batchDelete(ids) { return API.post('/api/batch-reports/batch-delete', { ids }); },
    exportPdf(id, studentId, templateId = 'minimal', outputDir = null, screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null) {
      const body = { template_id: templateId };
      if (outputDir) body.output_dir = outputDir;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return API.post(`/api/batch-reports/${id}/export/${studentId}`, body);
    },
    exportWord(id, studentId, templateId = 'minimal', outputDir = null, screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null) {
      const body = { template_id: templateId };
      if (outputDir) body.output_dir = outputDir;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return API.post(`/api/batch-reports/${id}/export-word/${studentId}`, body);
    },
    // PR2: 报告中心多学生批量导出
    // items: [{batch_id, student_ids: [], body?: {template_id, output_dir, screenshot_paths, ...}}]
    // format: "pdf" | "word" | "both"
    // outputDir: 全局输出目录（可被 item.body.output_dir 覆盖）
    exportMulti(items, format = 'pdf', outputDir = null) {
      const body = { items, format };
      if (outputDir) body.output_dir = outputDir;
      return API.post('/api/batch-reports/export-multi', body);
    },
    // P4: 导出前审查 / 多选格式导出
    checkExport(id, payload) { return API.post(`/api/batch-reports/${id}/export-check`, payload || {}); },
    exportSelected(id, payload) { return API.post(`/api/batch-reports/${id}/export-selected`, payload); },
    preview(id, studentId, templateId = 'minimal', screenshotPaths = null, codeScreenshots = null, homeworkScreenshots = null, runScreenshots = null, overrides = null, presetId = null, courseDate = null) {
      const body = { template_id: templateId };
      if (presetId) body.preset_id = presetId;
      if (courseDate) body.course_date = courseDate;
      if (screenshotPaths && screenshotPaths.length > 0) body.screenshot_paths = screenshotPaths;
      if (runScreenshots && runScreenshots.length > 0) body.run_screenshots = runScreenshots;
      if (codeScreenshots && codeScreenshots.length > 0) body.code_screenshots = codeScreenshots;
      if (homeworkScreenshots && homeworkScreenshots.length > 0) body.homework_screenshots = homeworkScreenshots;
      if (overrides && Object.keys(overrides).length > 0) body.overrides = overrides;
      return fetch(API.baseURL + `/api/batch-reports/${id}/preview/${studentId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(r => {
        if (!r.ok) throw new Error('预览生成失败: HTTP ' + r.status);
        return r.text();
      });
    },
  },

  // =====================
  // P5: 阶段性课程报告
  // =====================
  stageReports: {
    list(classId = null, studentId = null, periodLabel = null) {
      const q = new URLSearchParams();
      if (classId) q.set('class_id', classId);
      if (studentId) q.set('student_id', studentId);
      if (periodLabel) q.set('period_label', periodLabel);
      const qs = q.toString();
      return API.get('/api/stage-reports' + (qs ? '?' + qs : ''));
    },
    get(id) { return API.get(`/api/stage-reports/${id}`); },
    templates() { return API.get('/api/stage-reports/templates/list'); },
    generate(payload) { return API.post('/api/stage-reports/generate', payload); },
    update(id, data) { return API.patch(`/api/stage-reports/${id}`, data); },
    delete(id) { return API.delete(`/api/stage-reports/${id}`); },
    regenerate(id) { return API.post(`/api/stage-reports/${id}/regenerate-evaluation`, {}); },
    exportOne(id, body = {}) { return API.post(`/api/stage-reports/${id}/export`, body); },
    exportClass(classId, reportIds = null) {
      const body = { class_id: classId };
      if (reportIds && reportIds.length) body.report_ids = reportIds;
      return API.post('/api/stage-reports/export-class', body);
    },
    preview(id) {
      return fetch(API.baseURL + `/api/stage-reports/${id}/preview`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
      }).then(r => {
        if (!r.ok) throw new Error('预览生成失败: HTTP ' + r.status);
        return r.text();
      });
    },
  },

  // =====================
  // P4: 导出预设
  // =====================
  exportPresets: {
    list() { return API.get('/api/export-presets'); },
    get(id) { return API.get(`/api/export-presets/${id}`); },
    getDefault() { return API.get('/api/export-presets/default'); },
    create(data) { return API.post('/api/export-presets', data); },
    update(id, data) { return API.put(`/api/export-presets/${id}`, data); },
    delete(id) { return API.delete(`/api/export-presets/${id}`); },
    uploadLogo(file) { return API.upload('/api/export-presets/upload-logo', file); },
  },

  // =====================
  // 模板管理
  // =====================
  templates: {
    list() { return API.get('/api/templates'); },
    getConfig(id) { return API.get(`/api/templates/${id}/config`); },
    create(data) { return API.post('/api/templates', data); },
    update(id, data) { return API.put(`/api/templates/${id}`, data); },
    delete(id) { return API.delete(`/api/templates/${id}`); },
    preview(id, themeOverrides = null) {
      const body = {};
      if (themeOverrides) body.theme_overrides = themeOverrides;
      return fetch(API.baseURL + `/api/templates/${id}/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(r => {
        if (!r.ok) throw new Error('模板预览失败: HTTP ' + r.status);
        return r.text();
      });
    },
    uploadTemplate(file) { return API.upload('/api/templates/upload', file); },
    exportTemplate(id) { return API.download(`/api/templates/${encodeURIComponent(id)}/export`); },
    exportBatch(ids) {
      const q = ids && ids.length ? `?ids=${encodeURIComponent(ids.join(','))}` : '';
      return API.download(`/api/templates/export-batch${q}`);
    },
    importBatch(file) { return API.upload('/api/templates/import-batch', file); },
  },

};
