/**
 * 简易哈希路由
 * 通过 window.location.hash 切换页面视图
 */

const Router = {
  routes: {},
  current: 'dashboard',

  register(name, component) {
    this.routes[name] = component;
  },

  getHash() {
    const hash = window.location.hash.slice(1) || 'dashboard';
    return hash.split('?')[0];
  },

  getParams() {
    const hash = window.location.hash.slice(1);
    const idx = hash.indexOf('?');
    if (idx === -1) return {};
    const params = {};
    new URLSearchParams(hash.slice(idx + 1)).forEach((v, k) => { params[k] = v; });
    return params;
  },

  navigate(name, params = null) {
    // 可选查询参数：如 Router.navigate('classes', { teacher_id: 1 })
    let hash = '#' + name;
    if (params && typeof params === 'object') {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== null && v !== undefined && v !== '') qs.set(k, String(v));
      });
      const s = qs.toString();
      if (s) hash += '?' + s;
    }
    window.location.hash = hash;
  },

  start(app) {
    const handler = () => {
      const route = this.getHash();
      this.current = route;
      app.currentRoute = route;
      app.currentView = this.routes[route] || this.routes['dashboard'];
      app.pageTitle = this.getTitle(route);
      app.editingRecordId = this.getParams().id || null;
    };
    window.addEventListener('hashchange', handler);
    handler();
  },

  getTitle(route) {
    const titles = {
      dashboard: '首页',
      drafts: '报告记录',
      students: '学生管理',
      growth: '成长档案',
      classes: '教师与班级',
      teachers: '教师与班级',
      courses: '课程库',
      templates: '模板管理',
      presets: '导出预设',
      stage: '阶段报告',
      batch: '报告工作台',
      settings: '系统设置',
    };
    return titles[route] || '课程报告生成工具';
  },
};
