/**
 * 应用入口
 * 初始化 Vue 3 应用，注册路由和组件
 */

const app = Vue.createApp({
  data() {
    return {
      currentRoute: 'dashboard',
      currentView: 'view-dashboard',
      pageTitle: '首页',
      editingRecordId: null,
      currentTeacherId: null,
    };
  },

  methods: {
    navigateTo(index) {
      Router.navigate(index);
    },
  },

  async mounted() {
    // 加载当前教师到全局，供班级过滤等视图使用
    try {
      const settings = await API.settings.get();
      this.currentTeacherId = settings.current_teacher_id || null;
    } catch (e) {
      console.warn('加载当前教师失败:', e);
    }
    Router.start(this);
  },
});

// 注册 Element Plus
app.use(ElementPlus);

// 注册图标
for (const [name, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, component);
}

// 注册视图组件（使动态组件支持字符串引用）
app.component('view-dashboard', DashboardView);
app.component('view-drafts', DraftListView);
app.component('view-students', StudentsView);
app.component('view-growth', GrowthView);
app.component('view-classes', ClassesView);
app.component('view-teachers', TeachersView);
app.component('view-courses', CourseLibraryView);
app.component('view-templates', TemplateManagerView);
app.component('view-presets', PresetsView);
app.component('view-stage', StageReportView);
app.component('score-panel', ScorePanel);
app.component('view-batch', BatchReportView);
app.component('view-settings', SettingsView);

// 路由注册（使用组件名而非对象）
// 注：单页报告编辑（editor）已下线，统一使用批量报告（报告工作台）
Router.register('dashboard', 'view-dashboard');
Router.register('drafts', 'view-drafts');
Router.register('students', 'view-students');
Router.register('growth', 'view-growth');
// 班级管理已并入「教师与班级」页的班级 tab；#classes 保留为兼容路由，重定向过去
Router.register('classes', 'view-teachers');
Router.register('teachers', 'view-teachers');
Router.register('courses', 'view-courses');
Router.register('templates', 'view-templates');
Router.register('presets', 'view-presets');
Router.register('stage', 'view-stage');
Router.register('batch', 'view-batch');
Router.register('settings', 'view-settings');

// 暴露全局对象给所有组件
app.config.globalProperties.Router = Router;
app.config.globalProperties.API = API;

app.mount('#app');
