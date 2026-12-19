/**
 * 导出预设管理页（P4）
 *
 * 一套预设同时控制 Word / PDF / 长图的背景与 Logo。
 */
function createEmptyPresetForm() {
  return {
    name: '',
    template_id: 'classic',
    background_color: '#FFFFFF',
    background_image: '',
    logo_enabled: true,
    logo_data_uri: '',
    logo_position: 'top-right',
    logo_size: 40,
    logo_margin: 10,
    logo_offset_x: 0,
    logo_offset_y: 0,
    is_default: false,
  };
}

const PresetsView = {
  template: `
    <div>
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;">
        <div>
          <h2 style="margin:0;">🎨 导出预设</h2>
          <div style="color:#909399;font-size:13px;margin-top:4px;">
            背景与 Logo 一次设置，Word / PDF / 长图三种格式通用；可保存多套随时切换。
          </div>
        </div>
        <el-button type="primary" @click="createPreset">＋ 新建预设</el-button>
      </div>

      <el-alert
        title="说明：预设只影响导出外观，不改动报告内容。工作台第 4 步可选择本次导出使用的预设。"
        type="info" :closable="false" show-icon style="margin-bottom:16px;"
      />

      <div style="display:flex;gap:16px;align-items:flex-start;">
        <!-- 左侧：预设列表 -->
        <div style="width:260px;flex-shrink:0;">
          <el-card class="section-card" shadow="never">
            <template #header>预设列表（{{ presets.length }}）</template>
            <div v-if="presets.length === 0" style="color:#909399;font-size:13px;padding:16px 0;text-align:center;">
              还没有预设，点右上角新建
            </div>
            <div
              v-for="p in presets" :key="p.id"
              class="preset-item"
              :class="{ active: current && current.id === p.id }"
              @click="selectPreset(p)"
            >
              <div class="preset-item-head">
                <span class="preset-name">{{ p.name }}</span>
                <el-tag v-if="p.is_default" type="success" size="small" effect="plain">默认</el-tag>
              </div>
              <div class="preset-item-meta">
                {{ templateName(p.template_id) }} · {{ p.background_image ? '有背景' : '纯色背景' }}
              </div>
              <img v-if="p.logo_data_uri" :src="p.logo_data_uri" class="preset-item-logo" alt="Logo" />
            </div>
          </el-card>
        </div>

        <!-- 右侧：编辑表单 -->
        <div style="flex:1;min-width:0;">
          <el-card v-if="current" class="section-card" shadow="never">
            <template #header>
              <div style="display:flex;align-items:center;justify-content:space-between;">
                <span>编辑预设 · {{ current.name }}</span>
                <div style="display:flex;gap:8px;">
                  <el-button size="small" :disabled="current.is_default" @click="setDefault">设为默认</el-button>
                  <el-button size="small" type="danger" plain @click="removePreset">删除</el-button>
                </div>
              </div>
            </template>

            <el-form label-width="120px" size="small">
              <el-form-item label="预设名称">
                <el-input v-model="form.name" style="width:300px;" placeholder="例如：公开课-蓝色背景" />
              </el-form-item>
              <el-form-item label="关联模板">
                <el-select v-model="form.template_id" style="width:300px;">
                  <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
                </el-select>
                <span style="margin-left:8px;color:#909399;font-size:12px;">预设的背景与 Logo 会覆盖该模板自带设置</span>
              </el-form-item>

              <el-divider content-position="left">背景</el-divider>
              <el-form-item label="背景图">
                <el-select v-model="form.background_image" style="width:300px;" clearable placeholder="无背景图（使用纯色）">
                  <el-option label="无背景图" value="" />
                  <el-option v-for="bg in builtinBackgrounds" :key="bg.path" :label="bg.name" :value="bg.path" />
                </el-select>
                <span style="margin-left:8px;color:#909399;font-size:12px;">内置背景与模板管理页共用</span>
              </el-form-item>
              <el-form-item label="背景色">
                <el-color-picker v-model="form.background_color" />
                <el-input v-model="form.background_color" style="width:160px;margin-left:8px;" placeholder="#FFFFFF" />
              </el-form-item>

              <el-divider content-position="left">Logo</el-divider>
              <el-form-item label="启用 Logo">
                <el-switch v-model="form.logo_enabled" />
              </el-form-item>
              <el-form-item label="Logo 图片">
                <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
                  <img v-if="form.logo_data_uri" :src="form.logo_data_uri" style="max-height:60px;max-width:160px;border:1px solid #dcdfe6;border-radius:4px;" alt="Logo 预览" />
                  <span v-else style="color:#909399;font-size:13px;">未设置（将使用模板自带 Logo）</span>
                  <label class="el-button el-button--small">
                    上传 Logo
                    <input type="file" accept="image/png,image/jpeg,image/webp" style="display:none;" @change="onLogoFile" />
                  </label>
                  <el-button v-if="form.logo_data_uri" size="small" type="danger" plain @click="form.logo_data_uri = ''">清除</el-button>
                </div>
              </el-form-item>
              <el-form-item label="固定方位">
                <el-select v-model="form.logo_position" style="width:180px;">
                  <el-option v-for="pos in positions" :key="pos.value" :label="pos.label" :value="pos.value" />
                </el-select>
              </el-form-item>
              <el-form-item label="Logo 宽度">
                <el-slider v-model="form.logo_size" :min="10" :max="80" style="width:220px;" />
                <span style="margin-left:8px;color:#606266;">{{ form.logo_size }} mm</span>
              </el-form-item>
              <el-form-item label="页边距">
                <el-slider v-model="form.logo_margin" :min="0" :max="30" style="width:220px;" />
                <span style="margin-left:8px;color:#606266;">{{ form.logo_margin }} mm</span>
              </el-form-item>
              <el-form-item label="微调拖拽">
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                  <span style="color:#606266;">水平</span>
                  <el-slider v-model="form.logo_offset_x" :min="-30" :max="30" style="width:160px;" />
                  <span style="width:44px;">{{ form.logo_offset_x }} mm</span>
                  <span style="color:#606266;">垂直</span>
                  <el-slider v-model="form.logo_offset_y" :min="-30" :max="30" style="width:160px;" />
                  <span style="width:44px;">{{ form.logo_offset_y }} mm</span>
                </div>
              </el-form-item>
            </el-form>

            <div style="margin-top:16px;display:flex;gap:10px;">
              <el-button type="primary" :loading="saving" @click="savePreset">保存预设</el-button>
              <el-button @click="resetForm">放弃修改</el-button>
            </div>
          </el-card>
          <el-card v-else class="section-card" shadow="never">
            <div style="padding:40px;text-align:center;color:#909399;">从左侧选择一套预设进行编辑</div>
          </el-card>
        </div>
      </div>
    </div>
  `,

  data() {
    return {
      presets: [],
      templates: [],
      current: null,
      form: createEmptyPresetForm(),
      saving: false,
      builtinBackgrounds: [
        { name: '背景 1', path: '/api/assets/bg1.png' },
        { name: '背景 2', path: '/api/assets/bg2.png' },
        { name: '背景 3', path: '/api/assets/bg3.png' },
        { name: '背景 4', path: '/api/assets/bg4.png' },
      ],
      positions: [
        { value: 'top-left', label: '左上' },
        { value: 'top-center', label: '顶部居中' },
        { value: 'top-right', label: '右上' },
        { value: 'bottom-left', label: '左下' },
        { value: 'bottom-center', label: '底部居中' },
        { value: 'bottom-right', label: '右下' },
      ],
    };
  },

  methods: {
    emptyForm() {
      return createEmptyPresetForm();
    },

    templateName(id) {
      const t = (this.templates || []).find(x => x.id === id);
      return t ? t.name : id;
    },

    async load() {
      try {
        const [presetResult, templates] = await Promise.all([
          API.exportPresets.list(),
          API.templates.list().catch(() => []),
        ]);
        this.presets = presetResult.items || [];
        this.templates = templates || [];
        const first = this.presets.find(p => p.is_default) || this.presets[0];
        if (first) this.selectPreset(first);
      } catch (e) {
        this.$message.error('加载导出预设失败: ' + e.message);
      }
    },

    selectPreset(p) {
      this.current = p;
      this.resetForm();
    },

    resetForm() {
      if (!this.current) return;
      const f = this.emptyForm();
      for (const key of Object.keys(f)) {
        if (this.current[key] !== undefined && this.current[key] !== null) {
          f[key] = this.current[key];
        }
      }
      this.form = f;
    },

    async createPreset() {
      const name = await new Promise(resolve => {
        this.$prompt('请输入预设名称', '新建导出预设', {
          confirmButtonText: '创建', cancelButtonText: '取消',
          inputValue: '新预设 ' + (this.presets.length + 1),
        }).then(({ value }) => resolve(value)).catch(() => resolve(null));
      });
      if (!name) return;
      try {
        const created = await API.exportPresets.create({ ...this.emptyForm(), name });
        this.presets.push(created);
        this.selectPreset(created);
        this.$message.success('预设已创建');
      } catch (e) {
        this.$message.error('创建失败: ' + e.message);
      }
    },

    async savePreset() {
      if (!this.current || !this.form.name) {
        this.$message.warning('请填写预设名称');
        return;
      }
      this.saving = true;
      try {
        const updated = await API.exportPresets.update(this.current.id, this.form);
        const idx = this.presets.findIndex(p => p.id === updated.id);
        if (idx >= 0) this.presets.splice(idx, 1, updated);
        if (updated.is_default) {
          this.presets.forEach(p => {
            if (p.id !== updated.id) p.is_default = false;
          });
        }
        this.current = updated;
        this.resetForm();
        this.$message.success('预设已保存');
      } catch (e) {
        this.$message.error('保存失败: ' + e.message);
      } finally {
        this.saving = false;
      }
    },

    async setDefault() {
      try {
        const updated = await API.exportPresets.update(this.current.id, { is_default: true });
        this.presets.forEach(p => { p.is_default = (p.id === updated.id); });
        this.current = updated;
        this.$message.success('已设为默认预设');
      } catch (e) {
        this.$message.error('设置失败: ' + e.message);
      }
    },

    async removePreset() {
      try {
        await this.$confirm('确定删除这套预设？', '提示', { type: 'warning' });
      } catch (e) { return; }
      try {
        await API.exportPresets.delete(this.current.id);
        this.presets = this.presets.filter(p => p.id !== this.current.id);
        this.current = this.presets[0] || null;
        this.resetForm();
        this.$message.success('预设已删除');
      } catch (e) {
        this.$message.error('删除失败: ' + e.message);
      }
    },

    async onLogoFile(e) {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      try {
        const result = await API.exportPresets.uploadLogo(file);
        this.form.logo_data_uri = result.path;
        this.$message.success('Logo 已上传');
      } catch (err) {
        this.$message.error('Logo 上传失败: ' + err.message);
      } finally {
        e.target.value = '';
      }
    },
  },

  mounted() {
    this.load();
  },
};

window.PresetsView = PresetsView;
