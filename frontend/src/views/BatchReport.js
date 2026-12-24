/**
 * 批量报告生成页面（编辑器风格）
 * 分步向导：截图在第 1 步、模板在第 2 步、输出目录在第 4 步，
 * 共享内容与学生评价在各步骤内编辑，不再常驻右侧栏。
 */
const BatchReportView = {
  template: `
    <div>
      <!-- 未选择班级时的选择界面（卡片式） -->
      <div v-if="!config.class_id" class="class-select-page">
        <div class="workbench-teacher-bar">
          <span class="workbench-teacher-label">当前教师</span>
          <el-select :model-value="currentTeacherId" placeholder="全部班级（未指定教师）" clearable
            style="width:180px" @change="onTeacherChange">
            <el-option v-for="t in teacherList" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <span class="workbench-teacher-hint">只显示该教师的班级，切换后即时刷新</span>
          <span class="workbench-teacher-label" style="margin-left:14px;">生成方式</span>
          <el-checkbox-group :model-value="enabledGenerationMethods" size="small"
            @change="onGenerationMethodsChange">
            <el-checkbox label="manual" disabled>手动目录</el-checkbox>
            <el-checkbox label="text">手动填写</el-checkbox>
            <el-checkbox label="course">课程库</el-checkbox>
            <el-checkbox label="git">Git 分析（高级）</el-checkbox>
          </el-checkbox-group>
          <span class="workbench-teacher-hint">勾选后，第 1 步才会显示对应来源</span>
        </div>
        <div class="class-select-hero">
          <h2>选择班级，开始生成报告</h2>
          <p>AI 将为班级每位学生生成专属课程报告</p>
        </div>
        <div v-if="classList.length === 0" style="text-align:center;color:#909399;padding:40px 0;">
          暂无班级，请先到「班级管理」创建
        </div>
        <div v-else class="class-card-grid">
          <div v-for="(c, ci) in classList" :key="c.id" class="class-card"
            :class="'class-card--color' + (ci % 5)" @click="onClassSelected(c.id)">
            <div class="class-card-top">
              <span class="class-card-badge">{{ c.name.slice(0, 1) }}</span>
              <span class="class-card-students">{{ c.student_count || 0 }} 人</span>
            </div>
            <div class="class-card-name" :title="c.name">{{ c.name }}</div>
            <div v-if="classSummaries[c.id] && classSummaries[c.id].lastTopic" class="class-card-meta">
              上次：{{ classSummaries[c.id].lastTopic }}<span v-if="classSummaries[c.id].lastDate"> · {{ classSummaries[c.id].lastDate }}</span>
            </div>
            <div v-else class="class-card-meta muted">暂无生成记录</div>
            <div class="class-card-enter-row">
              <span class="class-card-enter">开始生成 →</span>
              <span class="class-card-actions">
                <el-button v-if="isModeEnabled('git') && c.repo_path && c.branch" link type="primary" size="small"
                  :loading="startingGitClassId === c.id" @click.stop="startFromGit(c.id)">分析最新提交</el-button>
                <el-button v-if="classSummaries[c.id] && classSummaries[c.id].batchId" link size="small"
                  @click.stop="openClassDraft(classSummaries[c.id].batchId)">
                  继续草稿<span v-if="classSummaries[c.id].draftCount">（{{ classSummaries[c.id].draftCount }}）</span>
                </el-button>
              </span>
            </div>
          </div>
        </div>
      </div>

      <!-- 编辑器主体 -->
      <div v-else class="editor-layout">
        <!-- 左侧：共享内容编辑 -->
        <div class="editor-main">

          <!-- 分步引导 -->
          <el-card class="section-card workflow-bar">
            <div class="workflow-top">
              <div>
                <div class="workflow-title">📝 报告生成向导 — {{ className }}</div>
                <div class="workflow-subtitle">按 4 步完成：添加课程内容 → 选择模板 → 检查内容 → 确认导出</div>
              </div>
              <div class="workflow-exit">
                <el-button size="small" @click="backToClassList">← 返回班级列表</el-button>
                <el-button size="small" link type="info" @click="exitWorkbench">退出工作台</el-button>
              </div>
            </div>
            <el-steps :active="workflowStep" finish-status="success" align-center style="margin-top:14px;">
              <el-step title="1. 添加课程内容" description="选择或填写本节课内容" />
              <el-step title="2. 选择模板" description="模板 / 日期 / 教师观察 / 学生" />
              <el-step title="3. 检查内容" description="生成内容与图片" />
              <el-step title="4. 确认导出" description="目录 / 人员 / 类型" />
            </el-steps>
            <div v-if="bindingInfo" class="workflow-status-strip" :class="branchMismatch || bindingWarning ? 'is-warning' : 'is-ok'">
              <span class="workflow-status-dot"></span>
              <span class="workflow-status-main">
                <b>{{ bindingInfo.repoName }} · {{ bindingInfo.branch }}</b>
                <span v-if="workspaceStatus"> · 当前工作区：{{ workspaceStatus.current_branch || 'detached HEAD' }}</span>
                <span v-else> · 工作区状态读取失败</span>
                <span v-if="workspaceStatus && workspaceStatus.dirty"> · 有未提交改动</span>
              </span>
              <span v-if="bindingWarning" class="workflow-status-warning">{{ bindingWarning }}</span>
              <span v-else-if="branchMismatch" class="workflow-status-warning">
                {{ workspaceStatus && workspaceStatus.dirty ? '分支不一致且有未提交改动，请先处理改动' : '分支不一致，写回前请切换' }}
              </span>
              <span v-else class="workflow-status-ok">分支一致</span>
              <el-button link size="small" @click="refreshWorkspaceStatus">刷新</el-button>
              <el-button v-if="branchMismatch && workspaceStatus && !workspaceStatus.dirty" link type="warning" size="small"
                @click="switchToBoundBranch">切换到绑定分支</el-button>
            </div>
            <div class="workflow-nav">
              <el-button v-if="workflowStep > 1" size="small" @click="goPrevStep">← 上一步</el-button>
              <el-button v-if="workflowStep === 3" size="small" @click="saveAllRecords()" :loading="savingAll">
                💾 保存修改
              </el-button>
              <span v-if="autosaveMessage" class="workflow-save-status" :class="{ 'is-dirty': autosaveDirty }">
                {{ autosaveMessage }}
              </span>
              <span class="workflow-spacer"></span>
              <el-button v-if="workflowStep < 4" size="small" type="primary"
                :disabled="!canGoNext" :title="nextStepDisabledReason" @click="goNextStep">
                下一步：{{ nextStepLabel }} →
              </el-button>
            </div>
            <div v-if="workflowStep < 4 && !canGoNext && nextStepDisabledReason" class="workflow-disabled-reason">
              {{ nextStepDisabledReason }}
            </div>
          </el-card>

          <!-- 第 1 步：数据来源 -->
          <el-card v-if="workflowStep === 1" class="section-card workflow-step-card">
            <template #header>第 1 步 · 添加或选择本节课课程内容</template>
            <div class="workflow-hint" style="margin-bottom:10px;">
              本步只需选择一种方式，把本节课的内容准备好即可；模板、图片与导出在后面几步处理。
            </div>
            <div class="workflow-mode-grid">
              <div v-if="isModeEnabled('manual')" class="workflow-mode-card"
                :class="{ 'is-active': dataSourceMode === 'manual' }" @click="chooseManualMode">
                <el-popover placement="top-start" :width="290" trigger="click" popper-class="mode-help-popper">
                  <template #reference>
                    <span class="mode-help" title="使用说明" @click.stop>?</span>
                  </template>
                  <div class="mode-help-body" @click.stop>
                    <b>手动选择目录</b>
                    <ol><li>点「浏览」选择课程项目文件夹，或直接粘贴路径。</li>
                      <li>系统自动取末级目录名作为课程名。</li>
                      <li>如需识别报告图片，在文件夹里建 <code>截图/</code> 子目录，图片按文件名归入运行 / 代码 / 作业 / 其他；到第 3 步核对。</li></ol>
                  </div>
                </el-popover>
                <div class="mode-icon">📂</div>
                <div class="mode-name">手动选择目录</div>
                <div class="mode-desc">浏览并选择课程项目文件夹，适合本地已有代码。</div>
              </div>
              <div v-if="isModeEnabled('git')" class="workflow-mode-card"
                :class="{ 'is-active': dataSourceMode === 'git' }" @click="chooseGitMode">
                <el-popover placement="top-start" :width="290" trigger="click" popper-class="mode-help-popper">
                  <template #reference>
                    <span class="mode-help" title="使用说明" @click.stop>?</span>
                  </template>
                  <div class="mode-help-body" @click.stop>
                    <b>Git 分析（高级）</b>
                    <ol><li>先在「班级管理」给班级绑定课程仓库与分支。</li>
                      <li>回到本页点「从提交生成目标」，分析最近提交。</li>
                      <li>确认推断出的课程名、日期与目录后进入第 2 步。</li></ol>
                  </div>
                </el-popover>
                <div class="mode-icon">🌿</div>
                <div class="mode-name">Git 分析（高级）</div>
                <div class="mode-desc">按班级绑定分支分析最近提交，推断课程目录、课程名与日期。</div>
              </div>
              <div v-if="isModeEnabled('text')" class="workflow-mode-card"
                :class="{ 'is-active': dataSourceMode === 'text' }" @click="chooseTextMode">
                <el-popover placement="top-start" :width="290" trigger="click" popper-class="mode-help-popper">
                  <template #reference>
                    <span class="mode-help" title="使用说明" @click.stop>?</span>
                  </template>
                  <div class="mode-help-body" @click.stop>
                    <b>手动填写内容</b>
                    <ol><li>选择此方式后，在下方「课程描述」里写清本节课内容、任务与目标。</li>
                      <li>不需要项目文件夹或代码文件。</li>
                      <li>AI 会基于这段描述生成报告内容；知识点可在第 2 步补充。</li></ol>
                  </div>
                </el-popover>
                <div class="mode-icon">✍️</div>
                <div class="mode-name">手动填写内容（无代码）</div>
                <div class="mode-desc">不用选目录，直接填写课程描述，适合纯图文课程。</div>
              </div>
              <div v-if="isModeEnabled('course')" class="workflow-mode-card"
                :class="{ 'is-active': dataSourceMode === 'course' }" @click="chooseCourseMode">
                <el-popover placement="top-start" :width="290" trigger="click" popper-class="mode-help-popper">
                  <template #reference>
                    <span class="mode-help" title="使用说明" @click.stop>?</span>
                  </template>
                  <div class="mode-help-body" @click.stop>
                    <b>课程库</b>
                    <ol><li>按目录逐级选择：方向 › 阶段 › 章 › 课。</li>
                      <li>或直接搜索课程名 / 知识点。</li>
                      <li>选中课程后，课程名与知识点自动带入。</li>
                      <li>课程库只提供内容语料与默认图片，不会自动创建报告。</li></ol>
                  </div>
                </el-popover>
                <div class="mode-icon">📚</div>
                <div class="mode-name">课程库</div>
                <div class="mode-desc">从课程库选一节课，自动带入知识点与两张默认图。</div>
              </div>
            </div>
            <!-- P3: 课程库来源 -->
            <div v-if="dataSourceMode === 'course'" class="workflow-course-source" style="margin-top:12px;">
              <div class="preview-label">按目录逐级选择课程</div>
              <el-cascader
                v-model="courseCascadePath"
                :options="courseTreeOptions"
                :props="courseCascadeProps"
                :show-all-levels="true"
                filterable
                clearable
                placeholder="选择 方向 / 阶段 / 章 / 课"
                style="width:100%;max-width:620px;"
                @change="onCourseCascadeChange">
              </el-cascader>
              <div class="workflow-hint" style="margin-top:6px;">
                按「课程方向 › 课程体系 › 单元 › 课程」逐级展开选择；也可在下方按关键词搜索。
              </div>
              <div class="preview-label" style="margin-top:16px;">或搜索并选择课程</div>
              <el-input v-model="courseSearchQ" placeholder="输入课程名或知识点搜索" clearable
                @keyup.enter="searchCourseLessons" style="max-width:420px;">
                <template #append><el-button @click="searchCourseLessons">搜索</el-button></template>
              </el-input>
              <div v-if="courseSearchResults.length" style="margin-top:10px;">
                <div v-for="ls in courseSearchResults" :key="ls.id"
                  @click="selectCourseLesson(ls)"
                  style="padding:8px 10px;border:1px solid #e4e7ed;border-radius:6px;margin-bottom:6px;cursor:pointer;"
                  :style="{borderColor: courseLessonId === ls.id ? '#3b6ef6' : '#e4e7ed', background: courseLessonId === ls.id ? '#f0f7ff' : '#fff'}">
                  <div style="font-weight:600;">{{ ls.name }}</div>
                  <div style="color:#909399;font-size:12px;">{{ ls.path.course_type }} › {{ ls.path.stage }} › {{ ls.path.chapter }}</div>
                  <div style="color:#606266;font-size:12px;margin-top:4px;">知识点：{{ ls.knowledge_points.join('、') || '（无）' }}</div>
                </div>
              </div>
              <div v-if="courseLessonId" style="margin-top:10px;color:#67c23a;font-size:13px;">
                ✅ 已选择课程：{{ selectedCourseLesson ? selectedCourseLesson.name : courseLessonId }}
                <span v-if="selectedCourseLesson && selectedCourseLesson.default_showcase_image"> · 已带默认展示图</span>
                <span v-if="selectedCourseLesson && selectedCourseLesson.default_process_image"> · 已带默认过程图</span>
              </div>
              <div v-else class="workflow-hint" style="margin-top:8px;">
                选择课程后，其知识点会自动填入第 2 步；未手填知识点时以课程库为准。
              </div>
            </div>
            <div v-if="dataSourceMode === 'manual'" class="workflow-folder-row">
              <el-input v-model="config.project_folder" placeholder="输入本课项目文件夹路径" size="default"
                @change="onProjectFolderInput" />
              <el-button @click="openDirBrowser()">📂 浏览</el-button>
            </div>
            <div v-if="dataSourceMode === 'text'" class="workflow-text-source">
              <div class="preview-label">课程描述 <span style="color:#f56c6c;">*</span></div>
              <el-input v-model="config.course_description" type="textarea" :rows="4"
                maxlength="2000" show-word-limit
                placeholder="描述本节课的内容、任务与目标，例如：搭建机器人小车，学习循迹传感器与循环判断……" />
              <div class="workflow-hint" style="margin-top:6px;">
                知识点可在第 2 步手动添加；AI 会基于这里的描述生成每位学生的报告。
              </div>
            </div>
            <div v-if="dataSourceMode === 'git' && !bindingInfo" class="workflow-hint warn">
              该班级尚未绑定课程仓库/分支，请在「班级管理」中绑定后再用 Git 分析，或改用手动选择目录。
            </div>
            <div v-if="dataSourceMode === 'git' && bindingInfo" class="workflow-git-box">
              <div>🔗 已绑定：<b>{{ bindingInfo.repoName }} · {{ bindingInfo.branch }}</b></div>
              <div class="git-prep-list">
                <div v-for="item in gitPrepItems" :key="item.key" class="git-prep-item" :class="{ done: item.done }">
                  <span class="git-prep-mark">{{ item.done ? '✓' : '·' }}</span>
                  <span>{{ item.label }}</span>
                  <span class="git-prep-note">{{ item.note }}</span>
                </div>
              </div>
              <div class="workflow-git-actions">
                <el-button type="primary" plain :loading="objectivesLoading" @click="generateObjectives">
                  {{ objectivesLoading ? objectivesProgressText : '✨ 从提交生成目标' }}
                </el-button>
                <el-button v-if="objectivesResult" @click="showObjectivesDialog = true">
                  查看/编辑目标并写入代码
                </el-button>
                <el-button link type="info" @click="chooseManualMode">改用手动目录</el-button>
              </div>
              <div v-if="objectivesResult" class="workflow-result">
                <div>✅ 已从提交推断 {{ objectivesResult.objectives.length }} 条目标。</div>
                <div class="git-folder-line">
                  <span>课程目录：<b>{{ config.project_folder || objectivesResult.lesson_folder }}</b></span>
                  <el-button link type="primary" size="small" @click="openDirBrowser('git-folder')">
                    ✏️ 手动更正目录
                  </el-button>
                </div>
                <div v-if="lessonFolderCorrected" class="git-folder-corrected-tip">
                  ✅ 目录已手动更正为 <b>{{ config.project_folder }}</b>，截图已按该目录重新识别。
                </div>
                <div v-else class="git-folder-hint-tip">
                  识别可能不准（如刚对上一节课做了修改）？点「手动更正目录」选对文件夹，截图才能正确识别。
                </div>
              </div>
              <div v-if="objectivesError" style="color:#f56c6c;font-size:12px;margin-top:6px;">{{ objectivesError }}</div>
            </div>

          </el-card>

          <!-- 第 2 步：简易内容预览 -->
          <el-card v-if="workflowStep === 2" class="section-card workflow-step-card">
            <template #header>第 2 步 · 选择模板并生成</template>

            <div class="workflow-inline-panel">
              <div class="workflow-inline-title">🎨 报告模板（决定生成哪些内容与版式）</div>
              <div class="workflow-hint" style="margin-bottom:10px;">
                模板在生成前选定；图文、单词、作业等类型都由模板配置决定，工作台不再单独设置。更换模板后需重新生成。
              </div>
              <div v-if="currentClassName && currentClassPresetTemplate" class="tpl-preset-hint">
                本班已设预设模板：<b>{{ currentClassPresetTemplateName }}</b>，生成报告时自动采用。
              </div>
              <div class="template-picker-row">
                <span class="template-picker-label">选择模板 <span style="color:#f56c6c;">*</span></span>
                <el-select v-model="config.template_id" filterable placeholder="请选择课程模板"
                  style="width:100%;max-width:360px;" @change="onTemplateChange">
                  <el-option v-for="t in sortedCourseTemplates" :key="t.id" :label="t.name" :value="t.id">
                    <span>{{ t.name }}</span>
                    <span v-if="recentTemplateIds.includes(t.id)" style="float:right;color:#909399;font-size:12px;">最近使用</span>
                  </el-option>
                </el-select>
                <el-button link type="primary" size="small" @click="Router.navigate('templates')">管理模板 →</el-button>
              </div>
              <div v-if="batchResults.length > 0" class="tpl-change-hint">
                报告已按当前模板生成。更换模板后需重新生成报告，内容才会按新模板的设定更新。
              </div>
            </div>

            <div class="preview-row">
              <div class="preview-field">
                <div class="preview-label">课程日期</div>
                <el-date-picker v-model="config.course_date" type="date" placeholder="选择日期"
                  value-format="YYYY-MM-DD" style="width:180px" @change="onCourseDateChanged" />
              </div>
              <div class="preview-field">
                <div class="preview-label">
                  课程名称
                  <span v-if="courseStageInfo" class="stage-chip-wrap">
                    <el-tag size="small" :type="courseStageInfo.is_advanced ? 'warning' : 'info'"
                      effect="plain" class="stage-chip" @click="stagePopoverVisible = !stagePopoverVisible">
                      {{ courseStageInfo.stage_name }} · {{ courseStageInfo.source_label }}
                    </el-tag>
                    <el-popover v-model:visible="stagePopoverVisible" placement="bottom-start"
                      :width="290" trigger="click">
                      <template #reference>
                        <el-button link type="primary" size="small" class="stage-chip-edit">改</el-button>
                      </template>
                      <div class="stage-popover">
                        <div class="stage-popover-title">课程阶段</div>
                        <div class="stage-popover-current">
                          当前：<b>{{ courseStageInfo.stage_name }}</b>
                          <span class="stage-popover-source">（{{ courseStageInfo.source_label
                            }}<template v-if="courseStageInfo.detail">：{{ courseStageInfo.detail }}</template>）</span>
                        </div>
                        <el-radio-group v-model="config.course_stage" size="small"
                          @change="onCourseStageChanged">
                          <el-radio-button label="auto">自动识别</el-radio-button>
                          <el-radio-button label="beginner">启蒙</el-radio-button>
                          <el-radio-button label="basic">基础</el-radio-button>
                          <el-radio-button label="advanced">进阶</el-radio-button>
                          <el-radio-button label="comprehensive">综合应用</el-radio-button>
                        </el-radio-group>
                        <div class="stage-popover-hint">进阶及以上阶段不会再用"入门/打基础"话术。</div>
                      </div>
                    </el-popover>
                  </span>
                </div>
                <el-input v-model="config.course_topic" maxlength="10" show-word-limit
                  style="width:220px" placeholder="≤10 字" @blur="autoSaveShared" />
              </div>
            </div>

            <div class="preview-section">
              <div class="preview-section-head">
                <span>🎯 知识点预览</span>
                <span v-if="batchResults.length === 0" class="preview-hint">最多 5 条，每条 ≤15 字；留空则由 AI 自动生成</span>
                <span v-else class="preview-hint">已生成草稿，如需修改请到第 3 步统一编辑</span>
              </div>
              <div v-if="batchResults.length === 0" class="kp-tags">
                <el-tag v-for="(kp, i) in sharedContent.knowledge_points" :key="i"
                  closable :disable-transitions="false" @close="removeKp(i)">
                  {{ kp }}
                </el-tag>
                <el-input v-if="kpInputVisible" ref="kpInputRef" v-model="kpInputValue"
                  class="kp-tag-input" size="small" maxlength="15" show-word-limit
                  @keyup.enter="confirmKp" @blur="confirmKp" />
                <el-button v-else size="small" @click="showKpInput"
                  :disabled="sharedContent.knowledge_points.length >= 5">
                  + 添加
                </el-button>
              </div>
              <div v-else class="kp-tags">
                <el-tag v-for="(kp, i) in sharedContent.knowledge_points" :key="i">{{ kp }}</el-tag>
                <span v-if="sharedContent.knowledge_points.length === 0" class="workflow-hint">留空，将由 AI 自动生成</span>
              </div>
            </div>

            <div class="preview-section">
              <div class="preview-section-head">
                <span>👥 生成对象与五维评分（{{ selectedGenerateIds.length }}/{{ studentList.length }} 人）</span>
                <span>
                  <el-button link type="primary" size="small" @click="selectAllGenerate(true)">全选</el-button>
                  <el-button link size="small" @click="selectAllGenerate(false)">清空</el-button>
                </span>
              </div>
              <div class="workflow-hint" style="margin-bottom:10px;">
                勾选本课生成课评的学生；拖动滑块为该生录入五维评分（0–5，默认 3）。课评会参考评分，以委婉鼓励的语气生成。
              </div>
              <div class="generate-student-card-grid">
                <div v-for="s in studentList" :key="s.id" class="generate-student-card"
                  :class="{ 'is-checked': generateChecked[s.id] }">
                  <div class="gsc-head">
                    <el-checkbox v-model="generateChecked[s.id]">
                      <b>{{ s.name }}</b>
                    </el-checkbox>
                    <span class="gsc-level">{{ s.base_level || '入门' }}</span>
                  </div>
                  <score-panel
                    v-if="generateChecked[s.id] && dimensions.length"
                    :batch-id="null"
                    :student-id="s.id"
                    :dimensions="dimensions"
                    :scores="scoreMap[s.id] || {}"
                    @change="onScoreLocalChange"
                  />
                  <div v-else-if="!generateChecked[s.id]" class="gsc-muted">未勾选，不生成课评</div>
                </div>
                <div v-if="studentList.length === 0" class="workflow-hint warn">
                  该班级暂无学生，请先到「班级管理」添加。
                </div>
              </div>
            </div>

            <div class="workflow-inline-panel teacher-observation-panel">
              <div class="workflow-inline-title">👀 教师观察（影响本节课课程评价）</div>
              <div class="workflow-hint" style="margin-bottom:10px;">
                这里只填写教师主观观察，内容会进入每位学生的评价生成；图文、单词、作业类型由模板决定。
              </div>
              <el-input v-model="config.teacher_observation" type="textarea" :rows="3"
                maxlength="500" show-word-limit
                placeholder="例如：学生对循环结构掌握较好，但调试步骤还需要更多耐心；小组协作积极……"
                @blur="autoSaveShared" />
            </div>

            <div class="workflow-export-bar">
              <span>将为 <strong style="color:#409eff;">{{ selectedGenerateIds.length }}</strong> 名学生生成报告</span>
              <el-button type="primary" class="btn-feature" @click="batchGenerate"
                :loading="batchRunning" :disabled="!canGenerate" :title="generateBlockReason">
                🚀 生成报告
              </el-button>
            </div>
            <div v-if="generateBlockReason" class="workflow-disabled-reason">{{ generateBlockReason }}</div>
            <div v-if="batchRunning || batchProgressText" style="margin-top:12px;">
              <div class="workflow-progress-row">
                <span class="workflow-progress-label">{{ batchProgressText || '正在生成...' }}</span>
                <span class="workflow-progress-meta">
                  <span v-if="batchElapsed > 0">已用 {{ batchElapsed }} 秒</span>
                  <el-button v-if="batchRunning && batchTaskId && !batchCancelling" size="mini" type="danger" plain
                    @click="cancelBatchGenerate">取消生成</el-button>
                  <span v-if="batchCancelling" class="workflow-cancelling">正在取消…</span>
                </span>
              </div>
              <el-progress :percentage="batchProgress" :stroke-width="12"
                :status="batchProgress === 100 ? 'success' : undefined" />
              <div class="workflow-progress-hint">AI 生成较慢（可能 1-2 分钟），显示的是真实阶段进度；可随时取消。</div>
            </div>
            <div v-if="batchResults.length > 0" class="workflow-result">
              ✅ 已生成 {{ batchResults.length }} 份报告草稿，点「下一步」检查并修改。
            </div>
          </el-card>

          <!-- 第 3 步：报告图片（默认图 + 识别/上传截图） -->
          <el-card v-if="workflowStep === 3" class="section-card workflow-step-card">
            <template #header>
              <span>🖼️ 报告图片</span>
              <el-button link type="primary" size="small" style="float:right;"
                :disabled="!config.project_folder" @click="rescanScreenshots()">
                从项目 截图/ 重新扫描
              </el-button>
            </template>
            <div class="workflow-hint" style="margin-bottom:14px;">
              报告模板使用两个图片位：<b>作品展示</b>（首页）与<b>过程/程序</b>（正文）。默认图来自模板或课程库；
              也可从项目 <code>截图/</code> 目录扫描（按文件名归类），或在下方手动上传。每位学生还能在评价卡片里单独上传，覆盖默认图。
            </div>

            <!-- 默认图：来自模板 / 课程库 -->
            <div class="img-panel-block">
              <div class="img-panel-head">
                <div class="img-panel-title">默认图 <span class="img-panel-sub">模板 / 课程库</span></div>
              </div>
              <div v-if="templateDefaultImages.length" class="screenshot-grid">
                <div v-for="img in templateDefaultImages" :key="img.url" class="screenshot-item">
                  <img :src="img.url" :alt="img.label">
                  <div class="screenshot-caption">{{ img.label }}</div>
                </div>
              </div>
              <div v-else class="img-empty-hint">当前来源未提供默认图；图片位会使用下方上传/扫描的截图。</div>
            </div>

            <!-- 截图：扫描 / 上传 -->
            <div class="img-panel-block">
              <div class="img-panel-head img-panel-head-tabs">
                <div class="img-panel-title">截图 <span class="img-panel-sub">扫描 / 上传</span></div>
                <el-radio-group v-model="screenshotCategory" size="small" class="shot-category-tabs">
                  <el-radio-button value="run">展示</el-radio-button>
                  <el-radio-button value="code">过程/程序</el-radio-button>
                  <el-radio-button value="homework">作业</el-radio-button>
                  <el-radio-button value="general">其他</el-radio-button>
                </el-radio-group>
                <el-upload :http-request="handleScreenshotUpload" list-type="picture-card"
                  class="shot-upload" :show-file-list="false" accept="image/jpeg,image/png,image/webp"
                  :disabled="screenshotUploading">
                  <el-tooltip content="上传到当前分类" placement="top">
                    <el-icon><Plus /></el-icon>
                  </el-tooltip>
                </el-upload>
              </div>
              <div class="img-cat-note">{{ screenshotCategoryNote }}</div>
              <div v-if="screenshotCategory === 'run'" class="screenshot-grid">
                <div v-for="(img, i) in config.run_screenshots" :key="'run-'+i" class="screenshot-item">
                  <img :src="img" alt="展示截图">
                  <el-button class="delete-btn" size="small" circle type="danger" @click="removeScreenshot('run', i)">
                    <el-icon><Close /></el-icon>
                  </el-button>
                </div>
                <div v-if="config.run_screenshots.length === 0" class="empty-category">暂无展示截图</div>
              </div>
              <div v-if="screenshotCategory === 'code'" class="screenshot-grid">
                <div v-for="(img, i) in config.code_screenshots" :key="'code-'+i" class="screenshot-item">
                  <img :src="img" alt="过程/程序截图">
                  <el-button class="delete-btn" size="small" circle type="danger" @click="removeScreenshot('code', i)">
                    <el-icon><Close /></el-icon>
                  </el-button>
                </div>
                <div v-if="config.code_screenshots.length === 0" class="empty-category">暂无过程/程序截图</div>
              </div>
              <div v-if="screenshotCategory === 'homework'" class="screenshot-grid">
                <div v-for="(img, i) in config.homework_screenshots" :key="'hw-'+i" class="screenshot-item">
                  <img :src="img" alt="作业截图">
                  <el-button class="delete-btn" size="small" circle type="danger" @click="removeScreenshot('homework', i)">
                    <el-icon><Close /></el-icon>
                  </el-button>
                </div>
                <div v-if="config.homework_screenshots.length === 0" class="empty-category">暂无作业截图</div>
              </div>
              <div v-if="screenshotCategory === 'general'" class="screenshot-grid">
                <div v-for="(img, i) in config.screenshot_paths" :key="'gen-'+i" class="screenshot-item">
                  <img :src="img" alt="其他截图">
                  <el-button class="delete-btn" size="small" circle type="danger" @click="removeScreenshot('general', i)">
                    <el-icon><Close /></el-icon>
                  </el-button>
                </div>
                <div v-if="config.screenshot_paths.length === 0" class="empty-category">暂无其他截图</div>
              </div>
            </div>
          </el-card>

          <!-- 模板生成内容：按 template.generation.items 逐项检查 -->
          <el-card v-if="workflowStep === 3 && isTemplateDriven" class="section-card workflow-step-card">
            <template #header>
              <span>📄 模板生成内容（{{ currentTemplateName }}）</span>
              <span class="preview-hint" style="float:right;">可直接修改，改动会自动保存并用于导出</span>
            </template>
            <div v-for="item in templateContentItems" :key="item.key" class="generated-field">
              <div class="generated-field-label">
                {{ item.label || item.key }}
                <el-tag size="small" type="info" effect="plain">第 {{ item.page }} 页</el-tag>
              </div>

              <div v-if="item.type === 'tags'" class="kp-tags">
                <el-tag v-for="(v, i) in (sharedContent.generated_fields[item.key] || [])" :key="i"
                  closable :disable-transitions="false" @close="removeGeneratedTag(item.key, i)">{{ v }}</el-tag>
                <el-input v-if="generatedTagKey === item.key" v-model="generatedTagValue"
                  class="kp-tag-input" size="small" maxlength="20"
                  @keyup.enter="confirmGeneratedTag(item.key)" @blur="confirmGeneratedTag(item.key)" />
                <el-button v-else size="small" @click="showGeneratedTagInput(item.key)">+ 添加</el-button>
              </div>

              <div v-else-if="item.type === 'cards'">
                <div v-for="(card, i) in (sharedContent.generated_fields[item.key] || [])" :key="i" class="content-item">
                  <div class="content-item-header">
                    <el-input :model-value="card.kp" size="small" style="width:220px"
                      @input="updateGeneratedCard(item.key, i, 'kp', $event)" />
                    <el-button size="small" type="danger" link @click="removeGeneratedCard(item.key, i)">删除</el-button>
                  </div>
                  <el-input :model-value="card.text" type="textarea" :rows="3" @input="updateGeneratedCard(item.key, i, 'text', $event)" />
                </div>
                <el-button size="small" @click="addGeneratedCard(item.key)">+ 添加条目</el-button>
              </div>

              <div v-else-if="item.type === 'images'" class="workflow-hint">
                图片位：{{ item.image_key || '默认图' }}，来源与替换见上方「报告图片」及每位学生的自定义图。
              </div>
              <div v-else-if="item.type === 'evaluation'" class="workflow-hint">
                逐人检查与修改见下方「学生评价」。
              </div>
              <!-- 核心词汇：填单词/音标/释义/例句，系统内部结构化存储 -->
              <div v-else-if="item.type === 'vocabulary'" class="struct-editor">
                <div class="struct-row">
                  <span class="struct-label">单词</span>
                  <el-input :model-value="vocabValue(item.key, 'word')" placeholder="如 random"
                    @input="updateVocab(item.key, 'word', $event)" />
                </div>
                <div class="struct-row">
                  <span class="struct-label">音标</span>
                  <el-input :model-value="vocabValue(item.key, 'phonetic')" placeholder="如 /ˈrændəm/"
                    @input="updateVocab(item.key, 'phonetic', $event)" />
                </div>
                <div class="struct-row">
                  <span class="struct-label">释义</span>
                  <el-input :model-value="vocabValue(item.key, 'meaning')" placeholder="中文含义"
                    @input="updateVocab(item.key, 'meaning', $event)" />
                </div>
                <div class="struct-row">
                  <span class="struct-label">例句</span>
                  <el-input :model-value="vocabValue(item.key, 'example')" type="textarea" :rows="2"
                    placeholder="一句英文例句" @input="updateVocab(item.key, 'example', $event)" />
                </div>
              </div>

              <!-- 课后拓展：填目标/提示/要求，系统内部结构化存储 -->
              <div v-else-if="item.type === 'homework'" class="struct-editor">
                <div class="struct-row">
                  <span class="struct-label">任务目标</span>
                  <el-input :model-value="homeworkValue(item.key, 'goal')" type="textarea" :rows="2"
                    placeholder="这道练习要完成什么" @input="updateHomework(item.key, 'goal', $event)" />
                </div>
                <div class="struct-row">
                  <span class="struct-label">完成提示</span>
                  <el-input :model-value="homeworkValue(item.key, 'hint')" type="textarea" :rows="2"
                    placeholder="给学生的思路提示" @input="updateHomework(item.key, 'hint', $event)" />
                </div>
                <div class="struct-row">
                  <span class="struct-label">达标要求</span>
                  <div class="kp-tags">
                    <el-tag v-for="(c, i) in homeworkCriteria(item.key)" :key="i" closable
                      :disable-transitions="false" @close="removeHomeworkCriterion(item.key, i)">{{ c }}</el-tag>
                    <el-input v-if="hwCriterionKey === item.key" v-model="hwCriterionValue"
                      class="kp-tag-input" size="small"
                      @keyup.enter="confirmHomeworkCriterion(item.key)" @blur="confirmHomeworkCriterion(item.key)" />
                    <el-button v-else size="small" @click="showHomeworkCriterionInput(item.key)">+ 添加</el-button>
                  </div>
                </div>
              </div>

              <!-- 程序逻辑与流程：步骤名/说明两列表格，可增删行 -->
              <div v-else-if="item.type === 'table'" class="struct-editor">
                <div v-for="(row, i) in tableRows(item.key)" :key="i" class="table-row-editor">
                  <el-input :model-value="row.key" size="small" placeholder="步骤名"
                    @input="updateTableRow(item.key, i, 'key', $event)" />
                  <el-input :model-value="row.value" size="small" placeholder="说明"
                    @input="updateTableRow(item.key, i, 'value', $event)" />
                  <el-button size="small" type="danger" link @click="removeTableRow(item.key, i)">删除</el-button>
                </div>
                <el-button size="small" @click="addTableRow(item.key)">+ 添加步骤</el-button>
              </div>

              <el-input v-else :model-value="sharedContent.generated_fields[item.key] || ''" type="textarea" :rows="2"
                @input="updateGeneratedField(item.key, $event)" />
            </div>
          </el-card>

          <!-- 知识点概括（AI 生成后显示，仅第 3 步） -->
          <el-card v-if="workflowStep === 3 && !isTemplateDriven && sharedGenerated" class="section-card">
            <template #header>
              <span>🎯 知识点概括（≤5条，每条≤15字）</span>
              <el-button size="small" type="warning" link style="float:right"
                :disabled="batchRunning" @click="regenerateField('knowledge_points')">
                {{ regeneratingFields['knowledge_points'] ? '生成中...' : '重新生成' }}
              </el-button>
            </template>
            <div class="kp-tags">
              <el-tag v-for="(kp, i) in sharedContent.knowledge_points" :key="i"
                closable :disable-transitions="false" @close="removeKp(i)">
                {{ kp }}
              </el-tag>
              <el-input v-if="kpInputVisible" ref="kpInputRef" v-model="kpInputValue"
                class="kp-tag-input" size="small" maxlength="15" show-word-limit
                @keyup.enter="confirmKp" @blur="confirmKp" />
              <el-button v-else size="small" @click="showKpInput"
                :disabled="sharedContent.knowledge_points.length >= 5">
                + 添加
              </el-button>
            </div>
          </el-card>

          <!-- 能力提升（AI 生成后显示） -->
          <el-card v-if="workflowStep === 3 && !isTemplateDriven && sharedGenerated" class="section-card">
            <template #header>
              <span>💪 能力提升</span>
              <el-button size="small" type="warning" link style="float:right"
                :disabled="batchRunning" @click="regenerateField('ability_improvement')">
                {{ regeneratingFields['ability_improvement'] ? '生成中...' : '重新生成' }}
              </el-button>
            </template>
            <el-input v-model="sharedContent.ability_improvement" type="textarea" :rows="2"
              show-word-limit placeholder="输入能力提升" @blur="autoSaveShared" />
          </el-card>

          <!-- 内容概述（AI 生成后才显示） -->
          <el-card v-if="workflowStep === 3 && !isTemplateDriven && sharedContent.content_items && sharedContent.content_items.length > 0" class="section-card">
            <template #header>
              <span>📝 内容概述</span>
              <el-button size="small" type="warning" link style="float:right"
                :disabled="batchRunning" @click="regenerateField('content_summary')">
                {{ regeneratingFields['content_summary'] ? '生成中...' : '重新生成' }}
              </el-button>
            </template>
            <div v-for="(item, i) in sharedContent.content_items" :key="i" class="content-item">
              <div class="content-item-header">
                {{ item.kp }}
                <el-button size="small" type="danger" link @click="removeContentItem(i)">删除</el-button>
              </div>
              <el-input v-model="item.text" type="textarea" :rows="3"
                maxlength="200" show-word-limit @blur="autoSaveShared" />
            </div>
          </el-card>

          <!-- 单词学习（AI 生成后显示） -->
          <el-card v-if="workflowStep === 3 && !isTemplateDriven && sharedGenerated" class="section-card">
            <template #header>
              <span>📖 单词学习</span>
              <el-button size="small" type="warning" link style="float:right"
                :disabled="batchRunning" @click="regenerateField('homework_vocab')">
                {{ regeneratingFields['homework_vocab'] ? '生成中...' : '重新生成' }}
              </el-button>
            </template>
            <el-form label-width="100px" size="small">
              <el-form-item label="单词">
                <el-input v-model="sharedContent.vocabulary.word" style="width:200px" @blur="autoSaveShared" />
              </el-form-item>
              <el-form-item label="音标">
                <el-input v-model="sharedContent.vocabulary.phonetic" style="width:200px" @blur="autoSaveShared" />
              </el-form-item>
              <el-form-item label="释义">
                <el-input v-model="sharedContent.vocabulary.meaning" style="width:300px" @blur="autoSaveShared" />
              </el-form-item>
              <el-form-item label="例句">
                <el-input v-model="sharedContent.vocabulary.example" type="textarea" :rows="2" style="width:400px" @blur="autoSaveShared" />
              </el-form-item>
            </el-form>
          </el-card>

          <!-- 课后作业（AI 生成后显示） -->
          <el-card v-if="workflowStep === 3 && !isTemplateDriven && sharedGenerated" class="section-card">
            <template #header>
              <span>📚 课后作业</span>
              <el-button size="small" type="warning" link style="float:right"
                :disabled="batchRunning" @click="regenerateField('homework_vocab')">
                {{ regeneratingFields['homework_vocab'] ? '生成中...' : '重新生成' }}
              </el-button>
            </template>
            <!-- 多题模式（兼容老数据：questions 数组） -->
            <div v-if="sharedContent.homework.questions && sharedContent.homework.questions.length > 0">
              <div v-for="(q, qi) in sharedContent.homework.questions" :key="qi"
                style="margin-bottom:16px;padding:12px;border:1px solid #e4e7ed;border-radius:6px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                  <strong>第 {{ qi+1 }} 题</strong>
                  <el-button size="small" type="danger" link @click="removeQuestion(qi)">删除</el-button>
                </div>
                <el-form label-width="80px" size="small">
                  <el-form-item label="题目">
                    <el-input v-model="q.goal" type="textarea" :rows="2" style="width:400px" @blur="autoSaveShared" />
                  </el-form-item>
                  <el-form-item label="思路提示">
                    <el-input v-model="q.hint" type="textarea" :rows="2" maxlength="100" show-word-limit
                      placeholder="1 句话方向性提示（不直接给出答案），留空则不显示"
                      style="width:400px" @blur="autoSaveShared" />
                  </el-form-item>
                </el-form>
              </div>
              <el-button size="small" @click="addQuestion">+ 添加题目</el-button>
            </div>
            <!-- 单题兼容模式（questions 为空时回退） -->
            <el-form v-else label-width="100px" size="small">
              <el-form-item label="作业目标">
                <el-input v-model="sharedContent.homework.goal" type="textarea" :rows="2" style="width:400px" @blur="autoSaveShared" />
              </el-form-item>
              <el-form-item label="思路提示">
                <el-input v-model="sharedContent.homework.hint" type="textarea" :rows="2" maxlength="100" show-word-limit
                  placeholder="1 句话方向性提示（不直接给出答案），留空则不显示"
                  style="width:400px" @blur="autoSaveShared" />
              </el-form-item>
            </el-form>
          </el-card>

          <!-- 学生评价列表 -->
          <el-card class="section-card" v-if="workflowStep === 3 && batchResults.length > 0">
            <template #header>
              <span>⭐ 学生评价（共 {{ batchResults.length }} 人）</span>
              <span style="float:right;display:flex;align-items:center;gap:10px;">
                <el-tag size="small" :type="allEvalSuccess ? 'success' : 'warning'">
                  {{ allEvalSuccess ? '全部成功' : successCount + '/' + batchResults.length + ' 成功' }}
                </el-tag>
                <span class="preview-hint">导出学生已在第 2 步确定</span>
              </span>
            </template>
            <el-alert v-if="!allEvalSuccess"
              title="部分学生评价生成失败，可手动填写或重新生成"
              type="warning" show-icon style="margin-bottom:12px" />
            <div v-for="(r, i) in batchResults" :key="r.student_id" style="margin-bottom:12px;
              padding:12px;border:1px solid #e4e7ed;border-radius:6px;">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
                <strong>{{ r.student_name }}</strong>
                <span>
                  <el-tag v-if="r.error" type="danger" size="small" effect="plain">生成失败</el-tag>
                  <el-tag v-else-if="r.evaluation" type="success" size="small" effect="plain">已生成</el-tag>
                  <el-tag v-else size="info" effect="plain">待填写</el-tag>
                  <el-button v-if="batchId && r.error" size="small" link type="warning"
                    :loading="retryingStudentId === r.student_id"
                    @click="retryEvaluation(r)">重试该生评价</el-button>
                  <el-button v-if="batchId" size="small" link type="primary"
                    @click="exportSingleReport(r)">导出报告</el-button>
                  <el-button v-if="batchId" size="small" link type="info"
                    @click="previewReport(r)">预览</el-button>
                  <!-- P3: 个人展示图 -->
                  <el-upload
                    v-if="batchId"
                    :http-request="(opts) => handleShowcaseUpload(opts, r, 'works')"
                    :show-file-list="false" accept="image/jpeg,image/png,image/webp"
                  >
                    <el-button size="small" link type="warning"
                      title="展示图：显示在本学生报告的展示图位置，覆盖默认展示图">
                      {{ showcasePhotos[r.student_id] ? '🖼️ 替换展示图' : '📷 展示图' }}
                    </el-button>
                  </el-upload>
                  <el-button v-if="showcasePhotos[r.student_id]" size="small" link type="danger"
                    @click="handleShowcaseDelete(r, 'works')">删展示图</el-button>
                  <!-- P3: 过程图 -->
                  <el-upload
                    v-if="batchId"
                    :http-request="(opts) => handleShowcaseUpload(opts, r, 'process')"
                    :show-file-list="false" accept="image/jpeg,image/png,image/webp"
                  >
                    <el-button size="small" link type="warning"
                      title="过程图：显示在本学生报告的过程图位置，覆盖默认图">
                      {{ processPhotos[r.student_id] ? '🖼️ 替换过程图' : '📷 过程图' }}
                    </el-button>
                  </el-upload>
                  <el-button v-if="processPhotos[r.student_id]" size="small" link type="danger"
                    @click="handleShowcaseDelete(r, 'process')">删过程图</el-button>
                </span>
              </div>
              <!-- P3: 已上传的展示图 / 过程图 缩略图 -->
              <div v-if="showcasePhotos[r.student_id] || processPhotos[r.student_id]" style="margin-bottom:6px;display:flex;gap:12px;">
                <div v-if="showcasePhotos[r.student_id]">
                  <div style="font-size:11px;color:#909399;">展示图</div>
                  <img :src="showcasePhotos[r.student_id]"
                    style="max-width:160px;max-height:100px;border-radius:4px;border:1px solid #ebeef5;" />
                </div>
                <div v-if="processPhotos[r.student_id]">
                  <div style="font-size:11px;color:#909399;">过程图</div>
                  <img :src="processPhotos[r.student_id]"
                    style="max-width:160px;max-height:100px;border-radius:4px;border:1px solid #ebeef5;" />
                </div>
                <span v-if="uploadingShowcase[r.student_id]" style="color:#409eff;font-size:12px;">
                  上传中...
                </span>
              </div>
              <!-- 五维评分已在第2步录入，此处只读展示（课评已参考该评分生成） -->
              <div v-if="dimensions.length && (scoreMap[r.student_id] || Object.keys(scoreMap).length)" class="score-readonly">
                <span class="score-readonly-label">五维评分</span>
                <el-tag v-for="d in dimensions" :key="d.id" size="small" type="info" effect="plain">
                  {{ d.name }} {{ (scoreMap[r.student_id] || {})[d.id] != null ? (scoreMap[r.student_id] || {})[d.id] : 3 }}
                </el-tag>
              </div>
              <el-input v-model="r.evaluation" type="textarea" :rows="3"
                maxlength="500" show-word-limit placeholder="输入该学生评价" />
              <div v-if="r.error" style="margin-top:4px;color:#f56c6c;font-size:12px;">{{ r.error }}</div>
            </div>

          </el-card>

          <!-- 第 4 步：确认导出目录 / 人员 / 类型 -->
          <el-card v-if="workflowStep === 4" class="section-card workflow-step-card">
            <template #header>第 4 步 · 确认导出</template>
            <div class="workflow-hint" style="margin-bottom:12px;">
              本步只需确认三件事：导出目录、导出人员、导出类型。课程日期与报告外观已在前两步确定。
            </div>

            <div class="export-settings-grid">
              <div class="export-settings-field" style="grid-column:1 / -1;">
                <div class="export-settings-label">导出目录</div>
                <div style="display:flex;gap:8px;">
                  <el-input v-model="config.output_dir" placeholder="留空使用默认路径" size="default" style="flex:1" />
                  <el-button size="default" @click="browseOutputDir">📂 浏览</el-button>
                </div>
                <div class="sidebar-hint">
                  <div class="sidebar-hint-row">默认：<code>{{ defaultOutputDir }}</code></div>
                  <div class="sidebar-hint-row">导出会创建：<code>{{ outputSubdirHint }}</code></div>
                </div>
              </div>

              <div class="export-settings-field" style="grid-column:1 / -1;">
                <div class="export-settings-label">
                  导出人员（{{ exportableResults.length }}/{{ batchResults.length }} 人）
                  <span style="margin-left:10px;">
                    <el-checkbox v-model="selectAllExport" :indeterminate="exportIndeterminate"
                      :disabled="batchResults.length === 0" @change="onSelectAllExport">全选</el-checkbox>
                  </span>
                </div>
                <div class="generate-student-grid">
                  <div v-for="r in batchResults" :key="r.student_id" class="generate-student-item">
                    <el-checkbox v-model="exportChecked[r.student_id]" :disabled="!!r.error"
                      @change="onExportCheckChange">
                      {{ r.student_name }}
                      <span v-if="r.error" style="color:#f56c6c;font-size:12px;">（生成失败）</span>
                    </el-checkbox>
                  </div>
                  <div v-if="batchResults.length === 0" class="workflow-hint warn">
                    还没有生成报告，请先回到第 2 步生成。
                  </div>
                </div>
              </div>

              <div class="export-settings-field" style="grid-column:1 / -1;">
                <div class="export-settings-label">导出类型 <span style="color:#f56c6c;">*</span></div>
                <el-checkbox-group v-model="exportFormats" style="min-height:32px;display:flex;align-items:center;gap:14px;">
                  <el-checkbox label="word">Word</el-checkbox>
                  <el-checkbox label="pdf">PDF</el-checkbox>
                  <el-checkbox label="long">长图</el-checkbox>
                </el-checkbox-group>
              </div>
            </div>

            <div style="display:flex;align-items:center;gap:10px;margin:10px 0;">
              <el-button size="small" :loading="checking" :disabled="!batchId" @click="runExportCheck">🔍 导出前检查</el-button>
              <el-tag v-if="exportCheckResult && exportCheckResult.ok" type="success" size="small" effect="plain">审查通过</el-tag>
              <el-tag v-else-if="exportCheckResult" type="danger" size="small" effect="plain">审查未通过</el-tag>
              <span v-else style="color:#909399;font-size:12px;">审查所选人员的图片与日期是否齐全</span>
            </div>
            <div v-if="exportIssues.length" class="export-issues">
              <div class="export-issues-title">⚠️ 以下问题会导致导出被拦截，请先补齐：</div>
              <div v-for="(issue, idx) in exportIssues" :key="idx" class="export-issue-row">• {{ issue.message }}</div>
            </div>

            <div class="workflow-export-bar">
              <span>将导出 <strong style="color:#409eff;">{{ exportableResults.length }}</strong> 份（{{ exportFormatLabel }}）；失败项自动跳过</span>
              <el-button type="primary" @click="exportReports"
                :loading="exporting" :disabled="exportableResults.length === 0 || exporting || !exportFormats.length">
                📄 导出（{{ exportFormatLabel }}）
              </el-button>
            </div>
            <div v-if="exporting || exportProgress > 0" style="margin-top:12px;">
              <div class="workflow-progress-label">{{ exportProgressText || '准备导出...' }}</div>
              <el-progress :percentage="exportProgress" :stroke-width="12"
                :status="exportProgress === 100 ? 'success' : undefined" />
            </div>
          </el-card>
        </div>

      </div>

      <!-- 目录浏览器弹窗 -->
      <el-dialog v-model="showDirBrowser" :title="dirBrowserIsGitFolder ? '📂 更正课程目录' : '📂 浏览文件夹'" width="550px">
        <div v-if="dirBrowserIsGitFolder" class="workflow-hint" style="margin-bottom:12px;">
          请选择本节课实际所在的文件夹（截图通常在其中的 <code>截图/</code> 子目录）。选好后会自动重新识别截图。
        </div>
        <div style="margin-bottom:12px;padding:8px 12px;background:#f5f7fa;border-radius:4px;font-size:13px;word-break:break-all;color:#606266;">
          当前位置：<strong>{{ dirBrowserPath || '（常用目录）' }}</strong>
        </div>
        <div v-if="dirBrowserLoading" style="text-align:center;padding:30px;">
          <el-icon class="is-loading" size="24"><Loading /></el-icon>
          <p style="color:#909399;margin-top:8px;">加载中...</p>
        </div>
        <div v-else-if="dirBrowserError" style="color:#f56c6c;padding:16px;">
          {{ dirBrowserError }}
        </div>
        <div v-else class="dir-browser-list">
          <div v-for="item in dirBrowserItems" :key="item.path" class="dir-browser-item"
            :class="{ 'is-parent': item.is_parent }" @click="browseToDir(item.path)">
            <span>{{ item.name }}</span>
          </div>
          <div v-if="dirBrowserItems.length === 0" style="text-align:center;padding:30px;color:#909399;">
            此目录下没有子文件夹
          </div>
        </div>
        <template #footer>
          <el-button @click="showDirBrowser = false">取消</el-button>
          <el-button type="primary" @click="selectDirBrowserPath"
            :disabled="!dirBrowserPath || dirBrowserLoading">选择此文件夹</el-button>
        </template>
      </el-dialog>

      <!-- 课程目标预览弹窗 -->
      <el-dialog v-model="showObjectivesDialog" title="课程目标预览（来自 Git 提交差异）" width="720px">
        <div v-if="objectivesLoading" style="text-align:center;padding:36px;">
          <el-icon class="is-loading" size="24"><Loading /></el-icon>
          <p style="color:#909399;margin-top:8px;">{{ objectivesProgressText }}</p>
        </div>
        <div v-else-if="objectivesError" style="color:#f56c6c;padding:16px;line-height:1.7;">
          {{ objectivesError }}
        </div>
        <template v-else-if="objectivesResult">
          <div style="padding:10px 12px;background:#f5f7fa;border-radius:6px;font-size:12px;line-height:1.8;word-break:break-all;color:#606266;">
            <div>分支：<strong>{{ objectivesResult.branch }}</strong></div>
            <div>最近提交：{{ objectivesResult.last_commit.short_sha }} {{ objectivesResult.last_commit.message }}</div>
            <div>对比提交：{{ objectivesResult.previous_commit ? objectivesResult.previous_commit.short_sha + ' ' + objectivesResult.previous_commit.message : '（无）' }}</div>
            <div>解析到 {{ objectivesResult.added_line_count }} 行新增代码 · {{ objectivesResult.changed_files.length }} 个变更文件</div>
            <div v-if="objectivesResult.lesson_folder" class="obj-folder-row">
              <span>课程目录：</span>
              <strong>{{ config.project_folder || objectivesResult.lesson_folder }}</strong>
              <el-button link type="primary" size="small" @click="openDirBrowser('git-folder')">✏️ 手动更正</el-button>
              <span v-if="!objectivesResult.lesson_folder_exists && !lessonFolderCorrected" style="color:#e6a23c;">（当前工作区不存在，请先切换工作区分支）</span>
            </div>
            <div v-if="lessonFolderCorrected" class="obj-folder-corrected">
              ✅ 已手动更正为 <strong>{{ config.project_folder }}</strong>，截图已按该目录重新识别。
            </div>
            <div v-else class="obj-folder-hint">
              目录识别不准（如刚对上一节课做了修改）？可直接点「手动更正」选对文件夹，确保截图识别正确。
            </div>
          </div>
          <div v-if="objectivesResult.warnings.length" style="margin-top:10px;color:#e6a23c;font-size:12px;line-height:1.7;">
            <div v-for="(w, wi) in objectivesResult.warnings" :key="wi">⚠ {{ w }}</div>
          </div>
          <div style="margin-top:16px;font-size:13px;font-weight:500;">课程目标（可修改）</div>
          <div v-for="(obj, oi) in objectivesResult.objectives" :key="oi" style="display:flex;align-items:center;gap:8px;margin-top:8px;">
            <span style="width:20px;color:#909399;">{{ oi + 1 }}.</span>
            <el-input v-model="objectivesResult.objectives[oi]" maxlength="40" />
          </div>
          <div style="margin-top:18px;font-size:13px;font-weight:500;">写入代码头部的注释（可直接修改）</div>
          <el-input v-model="objectivesCommentDraft" type="textarea" :rows="7"
            style="margin-top:8px;font-family:monospace;" />
          <div style="font-size:12px;color:#909399;margin-top:4px;">
            修改上面的目标后点「按目标重建注释」可同步文本；也可直接在此编辑，写入时以这里的文本为准。
          </div>
          <el-button size="small" link style="margin-top:4px;" @click="rebuildObjectivesComment">
            ↻ 按目标重建注释
          </el-button>
          <div v-if="writeHeaderResult" style="margin-top:12px;padding:10px 12px;background:#f0f9eb;border-radius:6px;font-size:12px;line-height:1.8;color:#67c23a;">
            ✅ 已写入 <b>{{ writeHeaderResult.file }}</b>（{{ writeHeaderResult.language }}）
            <span v-if="writeHeaderResult.previous_comment">，已替换原有头部注释</span>
            <div style="color:#909399;">已备份原文件：{{ writeHeaderResult.backup_path }}</div>
            <div v-if="writeHeaderResult.commit" style="color:#67c23a;">
              ✅ 已并入上次提交 {{ writeHeaderResult.commit.new_sha.slice(0, 8) }}（提交数不变）
              <span style="color:#909399;">：{{ writeHeaderResult.commit.message }}</span>
              <span v-if="writeHeaderResult.commit.needs_force_push" style="color:#e6a23c;">
                ⚠ 该提交已推送到远端，需手动 git push --force-with-lease 同步（工具不会自动推送）
              </span>
            </div>
            <div v-if="!writeHeaderResult.commit && !writeHeaderResult.warning" style="color:#e6a23c;">
              ⚠ 未自动提交：目标文件不在 Git 仓库中或仓库没有提交记录
            </div>
            <div v-if="writeHeaderResult.warning" style="color:#e6a23c;">
              ⚠ {{ writeHeaderResult.warning }}
              <el-button v-if="bindingInfo" link type="warning" size="small" @click="switchToBoundBranch">
                切换到 {{ bindingInfo.branch }}
              </el-button>
            </div>
          </div>
          <div style="margin-top:14px;font-size:13px;font-weight:500;">写入目标文件</div>
          <el-select v-model="headerTargetFile" placeholder="自动识别入口文件" clearable filterable
            style="width:100%;margin-top:8px;" :loading="headerFilesLoading">
            <el-option v-for="f in headerCodeFiles" :key="f" :label="f" :value="f" />
          </el-select>
          <div v-if="headerFilesError" style="font-size:12px;color:#e6a23c;margin-top:4px;">{{ headerFilesError }}</div>
          <div style="font-size:12px;color:#909399;margin-top:4px;">
            写入会替换该文件原有头部注释，原文件自动备份到 data/code-header-backups/；写入后会自动用 git commit --amend 并入上次提交，不新增提交记录。
          </div>
        </template>
        <div v-else style="text-align:center;padding:30px;color:#909399;">暂无内容</div>
        <template #footer>
          <el-button @click="showObjectivesDialog = false">关闭</el-button>
          <el-button :disabled="!objectivesResult" @click="copyObjectivesComment">
            复制注释到剪贴板
          </el-button>
          <el-button type="primary" :disabled="!objectivesResult || !objectivesCommentDraft.trim() || headerWriting"
            @click="writeObjectivesToHeader">
            {{ headerWriting ? '写入并提交中...' : '⬇ 写入原文件并自动提交' }}
          </el-button>
        </template>
      </el-dialog>

      <!-- 切换工作区弹窗 -->
      <el-dialog v-model="showWorkspaceDialog" title="切换工作区分支" width="560px">
        <div style="font-size:13px;line-height:1.7;color:#606266;">
          切换会改变磁盘上仓库的实际检出分支，PyCharm / CLI 中打开的同一仓库也会同步变化。
          请先提交或撤销未提交修改；报告读取仍使用班级绑定分支的只读快照，不受影响。
        </div>
        <el-form label-width="100px" style="margin-top:14px;">
          <el-form-item label="课程仓库">
            <el-select v-model="workspaceRepoPath" filterable style="width:100%;"
              :loading="workspaceReposLoading" @change="onWorkspaceRepoChange">
              <el-option v-for="r in workspaceRepos" :key="r.path"
                :label="r.name + '（当前：' + (r.current_branch || 'detached') + '）'" :value="r.path" />
            </el-select>
          </el-form-item>
          <el-form-item label="目标分支">
            <el-select v-model="workspaceBranch" filterable style="width:100%;">
              <el-option v-for="b in workspaceBranches" :key="b" :label="b" :value="b" />
            </el-select>
          </el-form-item>
        </el-form>
        <div v-if="dialogWorkspaceStatus && dialogWorkspaceStatus.dirty"
          style="color:#e6a23c;font-size:12px;line-height:1.7;">
          ⚠ 当前工作区有未提交改动：{{ dialogWorkspaceStatus.changed_files.slice(0, 3).join('、') }}<span v-if="dialogWorkspaceStatus.changed_files.length > 3"> 等</span>
        </div>
        <template #footer>
          <el-button @click="showWorkspaceDialog = false">取消</el-button>
          <el-button type="primary" :loading="workspaceSwitching"
            :disabled="!workspaceRepoPath || !workspaceBranch" @click="confirmSwitchWorkspace">
            切换分支
          </el-button>
        </template>
      </el-dialog>

      <!-- 预览弹窗 -->
      <el-dialog v-model="showPreviewDialog" title="报告预览" width="90%" top="2vh"
        :close-on-click-modal="false" @closed="previewHtml = ''">
        <div v-if="previewLoading" style="text-align:center;padding:40px;">
          <el-icon class="is-loading" size="24"><Loading /></el-icon>
          <p style="margin-top:12px;color:#909399;">正在生成预览...</p>
        </div>
        <div v-else-if="previewError" style="color:#f56c6c;padding:30px;text-align:center;">
          {{ previewError }}
        </div>
        <iframe v-else-if="previewHtml" :srcdoc="previewHtml" style="width:100%;height:75vh;border:1px solid #dcdfe6;border-radius:4px;" />
        <div v-else style="text-align:center;padding:40px;color:#909399;">暂无预览内容</div>
        <template #footer>
          <el-button @click="showPreviewDialog = false">关闭</el-button>
        </template>
      </el-dialog>
    </div>
  `,

  data() {
    return {
      selectedClassId: null,
      isNoCode: false,

      // 第 2 步：本课要为哪些学生生成报告（默认全选）
      generateChecked: {},

      // 当前 project_folder 是依据哪个「仓库|分支」推断出来的；
      // 绑定或工作区分支变化后要退回仓库根，否则后端会按旧目录做 path-limited 分析。
      objectivesFolderKey: null,
      // Git 识别的课程目录是否被手动更正过（用于 UI 提示 + 避免被自动推断覆盖）
      lessonFolderCorrected: false,

      // 分步向导
      workflowStep: 1,
      dataSourceMode: 'manual',
      // P3: 课程库来源
      courseSearchQ: '',
      courseSearchResults: [],
      courseLessonId: null,
      selectedCourseLesson: null,
      // 课程库逐级目录选择
      courseTreeOptions: [],
      courseCascadePath: [],
      courseCascadeProps: { expandTrigger: 'hover', value: 'value', label: 'label', children: 'children' },
      courseLessonMap: {},
      // P3: 五维评分（batchId → scores）
      dimensions: [],
      scoreMap: {},
      exportProgress: 0,
      exportProgressText: '',
      // 课程日期是否已被教师手动修改（手动后 Git 自动识别不再覆盖）
      courseDateManuallyEdited: false,
      courseAutoIdentified: false,

      // 真实自动保存状态
      autoSaveIntervalSeconds: 30,
      autosaveDirty: false,
      autosaveStatus: 'idle',
      autosaveLastSavedAt: null,
      _autoSaveTimer: null,
      _autosavePending: false,

      // 共享内容
      sharedContent: {
        knowledge_points: [],
        ability_improvement: '',
        content_items: [],
        vocabulary: { word: '', phonetic: '', meaning: '', example: '' },
        homework: { goal: '', hints: [], questions: [] },
        generated_fields: {},
      },
      // 结构化字段(JSON)的本地编辑草稿：输入时即时保存，避免 :value 重渲染覆盖输入
      generatedJsonDrafts: {},
      hwCriterionKey: '',
      hwCriterionValue: '',
      kpInputVisible: false,
      kpInputValue: '',
      regeneratingFields: {},

      // 目录浏览器
      showDirBrowser: false,
      dirBrowserPath: '',
      dirBrowserItems: [],
      dirBrowserLoading: false,
      dirBrowserError: null,
      _dirBrowserMode: 'project',

      // Git 提交差异 → 课程目标预览
      showObjectivesDialog: false,
      objectivesLoading: false,
      objectivesProgressText: '正在分析提交差异并生成目标...',
      objectivesError: '',
      objectivesResult: null,
      objectivesCommentDraft: '',
      headerCodeFiles: [],
      headerTargetFile: null,
      headerFilesLoading: false,
      headerFilesError: '',
      headerWriting: false,
      writeHeaderResult: null,

      // 工作区（Git checkout）状态与切换
      workspaceStatus: null,
      showWorkspaceDialog: false,
      workspaceRepos: [],
      workspaceReposLoading: false,
      workspaceRepoPath: '',
      workspaceBranch: '',
      dialogWorkspaceStatus: null,
      workspaceSwitching: false,

      // 逐学生观察 { student_id: observation_text }
      observations: {},
      createVocabulary: true,

      config: {
        class_id: null,
        course_date: new Date().toISOString().slice(0, 10),
        course_topic: '',
        course_description: '',
        project_folder: '',
        homework_type: 'auto',  // PR1：作业题型 (qa/fill/fix/auto)
        course_stage: 'auto',   // 课程阶段：auto 自动识别 / beginner/basic/advanced/comprehensive 手动覆盖
        teacher_observation: '',
        template_id: 'minimal',
        output_dir: '',
        screenshot_paths: [],
        run_screenshots: [],
        code_screenshots: [],
        homework_screenshots: [],
      },
      classList: [],
      classSummaries: {},
      teacherList: [],
      // 教师栏勾选的内容来源；manual 为默认保底且不可取消
      enabledGenerationMethods: ['manual'],
      _lastScannedFolder: '',
      startingGitClassId: null,
      templateList: [],
      recentTemplateIds: [],  // 最近使用的课程模板 ID（最近在前）
      screenshotUploading: false,
      screenshotCategory: 'run',
      // 模板驱动生成的字段与标签（第 3 步检查）
      templateItems: [],
      _templateLoadSeq: 0,  // 防止旧模板响应覆盖新模板的生成项
      generatedTagKey: '',
      generatedTagValue: '',
      batchDefaultImages: { works: '', process: '' },
      batchRunning: false,
      batchProgress: 0,
      batchProgressText: '',
      batchTaskId: null,
      batchElapsed: 0,
      batchCancelling: false,
      // 课程阶段芯片：后端推断结果 + 手动覆盖时的显示
      courseStageInfo: null,
      stagePopoverVisible: false,
      _stageLoadSeq: 0,
      _batchPollTimer: null,
      _batchStartAt: 0,
      retryingStudentId: null,
      firstStudentId: null,
      studentList: [],
      batchResults: [],
      exporting: false,
      // P4: 导出设置（日期登记 / 格式多选 / 预设 / 审查）
      exportDate: '',
      exportFormats: ['pdf', 'word'],
      exportCheckResult: null,
      checking: false,
      savingAll: false,
      savingAllCount: 0,
      classInfo: '',
      batchId: null,  // BatchReport 的 ID（替代逐个 record_id）
      // 预览
      showPreviewDialog: false,
      previewHtml: '',
      previewLoading: false,
      previewError: '',
      // PR3: 学生展示图（每学生独有）
      // 结构: { [studentId]: { path, uploading } }
      showcasePhotos: {},
      // P3: 学生过程图（每学生独有）
      processPhotos: {},
      // PR3: 各学生上传中标记
      uploadingShowcase: {},
      // 按勾选导出：exportChecked[student_id] = true/false（默认全选）
      exportChecked: {},
      selectAllExport: true,
      exportIndeterminate: false,
    };
  },

  computed: {
    currentTeacherId() {
      return this.$root ? this.$root.currentTeacherId : null;
    },
    /** 目录浏览器是否处于「手动更正 Git 课程目录」模式（供模板使用） */
    dirBrowserIsGitFolder() {
      return this._dirBrowserMode === 'git-folder';
    },
    objectivesCommentBlock() {
      const r = this.objectivesResult;
      if (!r) return '';
      const lines = ['# Course: ' + r.course_title, '# 目标：'];
      (r.objectives || []).forEach((obj, i) => lines.push('# ' + (i + 1) + '. ' + obj));
      return lines.join('\n');
    },
    defaultOutputDir() {
      return this.config.output_dir || '(留空使用默认)';
    },
    outputSubdirHint() {
      return '{上课日期}_{班级名}/PDF(用于打印)/ 与 IMG(用于发送)/';
    },
    currentClass() {
      return this.classList.find(cls => cls.id === this.config.class_id) || null;
    },
    className() {
      return this.currentClass ? this.currentClass.name : '';
    },
    currentClassName() {
      return this.className;
    },
    currentClassPresetTemplate() {
      return this.currentClass ? (this.currentClass.preset_template_id || null) : null;
    },
    currentClassPresetTemplateName() {
      const id = this.currentClassPresetTemplate;
      if (!id) return '';
      const t = this.templateList.find(x => x.id === id);
      return t ? t.name : id;
    },
    /** 最近使用过的课程模板（按使用顺序，过滤掉已失效/阶段模板） */
    recentCourseTemplates() {
      const courseMap = new Map(this.courseTemplateList.map(t => [t.id, t]));
      const result = [];
      for (const id of this.recentTemplateIds || []) {
        if (courseMap.has(id)) {
          result.push(courseMap.get(id));
          if (result.length >= 5) break;
        }
      }
      return result;
    },
    bindingInfo() {
      const c = this.currentClass;
      if (!c || !c.repo_path || !c.branch) return null;
      return {
        repoPath: c.repo_path,
        repoName: String(c.repo_path).split('/').filter(Boolean).pop() || c.repo_path,
        branch: c.branch,
      };
    },
    bindingWarning() {
      const info = this.bindingInfo;
      if (!info || !this.config.project_folder) return '';
      const p = this.config.project_folder.replace(/\/+$/, '');
      const root = info.repoPath.replace(/\/+$/, '');
      if (p !== root && !p.startsWith(root + '/')) {
        return '当前项目文件夹不在绑定仓库内，请从该仓库下重新选择文件夹。';
      }
      return '';
    },
    branchMismatch() {
      const info = this.bindingInfo;
      return !!(info && this.workspaceStatus
        && (!this.workspaceStatus.current_branch || this.workspaceStatus.current_branch !== info.branch));
    },
    workspaceBranches() {
      const repo = this.workspaceRepos.find(r => r.path === this.workspaceRepoPath);
      return repo ? (repo.branches || []) : [];
    },
    studentCount() {
      const c = this.classList.find(cls => cls.id === this.config.class_id);
      return c ? (c.student_count || 0) : 0;
    },
    successCount() {
      return this.batchResults.filter(r => !r.error).length;
    },
    allEvalSuccess() {
      return this.batchResults.length > 0 && this.successCount === this.batchResults.length;
    },
    /** 第 2 步勾选为本课生成报告的学生 ID */
    selectedGenerateIds() {
      return this.studentList
        .filter(s => this.generateChecked[s.id])
        .map(s => s.id);
    },
    /** 未勾选的学生传给后端，避免为其生成报告 */
    excludedStudentIds() {
      return this.studentList
        .filter(s => !this.generateChecked[s.id])
        .map(s => s.id);
    },
    generateBlockReason() {
      if (!this.config.class_id) return '请先选择班级';
      if (this.batchRunning) return '正在生成中，请稍候';
      if (!this.config.template_id) return '请先选择报告模板';
      if (this.selectedGenerateIds.length === 0) return '请先勾选至少一名到课学生';
      // 课程库模式内容来自所选课程，无需填写课程描述；仅「手动填写」模式要求描述。
      if (this.dataSourceMode === 'course') {
        if (!this.courseLessonId) return '请先从课程库选择一节课';
        return '';
      }
      if (this.isNoCode && !String(this.config.course_description || '').trim()) return '请先填写课程描述';
      return '';
    },
    /** 课程报告模板（过滤掉阶段报告模板） */
    courseTemplateList() {
      return (this.templateList || []).filter(t => (t.category || 'course') !== 'stage');
    },
    /** 最近使用的模板排在前面，配合下拉选择使用 */
    sortedCourseTemplates() {
      return [...this.courseTemplateList].sort((a, b) => {
        const ai = this.recentTemplateIds.indexOf(a.id);
        const bi = this.recentTemplateIds.indexOf(b.id);
        return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi);
      });
    },
    canGenerate() {
      return !this.generateBlockReason;
    },
    /** 模板驱动生成：存在 generation.items 生成的字段 */
    isTemplateDriven() {
      return Object.keys(this.sharedContent.generated_fields || {}).length > 0;
    },
    /**
     * 第 3 步逐项检查列表：以本次生成数据(generated_fields)的真实字段为准，
     * 而不是直接展示 templateItems。即便 templateItems 残留了上一个模板
     * （例如从单片机模板切到 Python 模板），也只会显示实际生成过的字段，
     * 不会再冒出「传感器/搭建」等不属于本模板的标签。
     */
    templateContentItems() {
      const fields = this.sharedContent.generated_fields || {};
      const keys = Object.keys(fields);
      if (keys.length === 0) return [];
      const configured = new Map(
        (this.templateItems || []).filter(i => i && i.key).map(i => [i.key, i])
      );
      // 各字段的兜底中文名：当前模板配置里找不到该项时使用
      const fallbackLabel = {
        learn_task: '本节课学习任务', build_task: '本节课搭建任务', flight_task: '本节课飞行任务',
        knowledge_points: '核心知识点', content_items: '代码与算法详解', logic: '程序逻辑与流程',
        structure: '结构拆解与搭建', sensor: '传感器与行为逻辑', growth: '能力成长',
        vocabulary: '核心词汇', homework: '课后拓展', evaluation: '学生评价',
      };
      const fallbackType = {
        knowledge_points: 'tags', growth: 'tags', content_items: 'cards',
        logic: 'table', vocabulary: 'vocabulary', homework: 'homework',
      };
      return keys.map(key => {
        const hit = configured.get(key);
        if (hit) return hit;
        return {
          key,
          label: fallbackLabel[key] || key,
          type: fallbackType[key] || 'text',
          page: 1,
        };
      });
    },
    /** 当前截图分类的说明（与主模板的两个图片位对齐） */
    screenshotCategoryNote() {
      const notes = {
        run: '「展示」对应报告首页的「作品展示」图片位。',
        code: '「过程/程序」对应报告正文的「过程/程序展示」图片位。',
        homework: '作业截图：当前课程模板没有独立的作业图片位，仅内置模板会用到，一般可留空。',
        general: '其他截图：仅在内置模板中作为展示兜底；课程模板不单独展示，一般可留空。',
      };
      return notes[this.screenshotCategory] || '';
    },
    /** 默认图片：课程库默认图 / 已保存批次的默认图 */
    templateDefaultImages() {
      const out = [];
      const lesson = this.selectedCourseLesson || {};
      if (lesson.default_showcase_image) out.push({ label: '展示图', url: lesson.default_showcase_image });
      if (lesson.default_process_image) out.push({ label: '过程图', url: lesson.default_process_image });
      if (!out.length && this.batchDefaultImages.works) out.push({ label: '展示图', url: this.batchDefaultImages.works });
      if (!out.length && this.batchDefaultImages.process) out.push({ label: '过程图', url: this.batchDefaultImages.process });
      return out;
    },
    /** 第 4 步勾选导出的人员（默认全选，失败项自动跳过） */
    exportableResults() {
      return this.batchResults.filter(r => !r.error && this.exportChecked[r.student_id] !== false);
    },
    selectedExportIds() {
      return this.exportableResults.map(r => r.student_id);
    },
    /** P4: 审查问题列表 */
    exportIssues() {
      return this.exportCheckResult && Array.isArray(this.exportCheckResult.issues)
        ? this.exportCheckResult.issues
        : [];
    },
    /** 当前模板显示名（外观由模板决定，预设已合并进模板） */
    currentTemplateName() {
      const t = (this.templateList || []).find(x => x.id === this.config.template_id);
      return t ? t.name : (this.config.template_id || '未选择模板');
    },
    /** P4: 已选格式的可读标签 */
    exportFormatLabel() {
      const labels = { word: 'Word', pdf: 'PDF', long: '长图' };
      const parts = (this.exportFormats || []).map(f => labels[f] || f);
      return parts.length ? parts.join(' + ') : '未选择';
    },
    gitPrepItems() {
      const analysisDone = !!this.objectivesResult;
      const infoDone = !!this.courseAutoIdentified && !!String(this.config.course_topic || '').trim();
      const writeDone = !!this.writeHeaderResult && !!this.writeHeaderResult.file;
      return [
        { key: 'analysis', label: '分析提交', done: analysisDone, note: analysisDone ? '已完成' : '未完成' },
        { key: 'info', label: '课程名/日期/目录', done: infoDone, note: infoDone ? this.config.course_topic : '待识别' },
        { key: 'write', label: '写回代码头部', done: writeDone, note: writeDone ? '已写回' : '可选，可跳过' },
      ];
    },
    nextStepDisabledReason() {
      if (this.workflowStep === 1) {
        if (!this.config.class_id) return '请先选择班级';
        if (this.dataSourceMode === 'text') {
          return String(this.config.course_description || '').trim() ? '' : '请先填写课程描述';
        }
        // 兼容：在第 2 步折叠区单独勾选「纯图文」的老用法
        if (this.isNoCode) return '';
        if (this.dataSourceMode === 'git') {
          if (!this.bindingInfo) return '该班级未绑定仓库/分支，请改用手动目录或到班级管理绑定';
          if (!this.objectivesResult) return '请先点「从提交生成目标」完成分析';
          if (!this.courseAutoIdentified || !String(this.config.course_topic || '').trim()) {
            return '请确认课程名和日期后再生成';
          }
          return '';
        }
        return String(this.config.project_folder || '').trim() ? '' : '请先选择项目文件夹';
      }
      if (this.workflowStep === 2 || this.workflowStep === 3) {
        return this.batchResults.length > 0 ? '' : '请先生成报告草稿';
      }
      return '';
    },
    canGoNext() {
      return this.workflowStep < 4 && !this.nextStepDisabledReason;
    },
    nextStepLabel() {
      return ['', '选择模板', '检查内容', '确认导出'][this.workflowStep] || '';
    },
    autosaveMessage() {
      if (!this.batchId) return '';
      if (this.autosaveStatus === 'saving') return '正在自动保存...';
      if (this.autosaveStatus === 'error') return '自动保存失败，请点「保存修改」重试';
      if (this.autosaveDirty) return '有未保存修改，将自动保存';
      if (this.autosaveLastSavedAt) return '已自动保存 ' + this.autosaveLastSavedAt;
      return '';
    },
    /** AI 已生成共享内容（或从历史批量报告加载）后才展示编辑卡片 */
    sharedGenerated() {
      const sc = this.sharedContent;
      return (sc.knowledge_points.length > 0)
        || !!sc.ability_improvement.trim()
        || (sc.content_items.length > 0)
        || !!sc.vocabulary.word
        || !!(sc.homework.goal || (sc.homework.questions && sc.homework.questions.length > 0));
    },
  },

  watch: {
    sharedContent: { deep: true, handler: 'markAutosaveDirty' },
    batchResults: { deep: true, handler: 'markAutosaveDirty' },
    'config.course_date': 'markAutosaveDirty',
    'config.course_topic': 'markAutosaveDirty',
    'config.course_description': 'markAutosaveDirty',
    'config.teacher_observation': 'markAutosaveDirty',
    'config.homework_type': 'markAutosaveDirty',
    'config.template_id': 'markAutosaveDirty',
    'config.screenshot_paths': { deep: true, handler: 'markAutosaveDirty' },
    'config.run_screenshots': { deep: true, handler: 'markAutosaveDirty' },
    'config.code_screenshots': { deep: true, handler: 'markAutosaveDirty' },
    'config.homework_screenshots': { deep: true, handler: 'markAutosaveDirty' },
    // 进入第 2 步或课程目录变化时，刷新阶段芯片（含判断来源）
    workflowStep(step) {
      if (step === 2) {
        this.loadCourseStage();
        if (!this.dimensions.length) this.loadDimensions();
      }
      if (step === 3 && this.batchId && !this.dimensions.length) this.loadScores();
      if (step === 4) {
        if (!this.exportDate) this.exportDate = this.config.course_date || '';
        this.runExportCheck();
      }
    },
    'config.project_folder': 'loadCourseStage',
  },

  beforeUnmount() {
    this._stopAutoSaveTimer();
    this._stopBatchPolling();
  },

  async mounted() {
    this.Router = Router;
    await this.loadTeachers();
    await this.loadClasses();
    await this.loadClassSummaries();
    await this.loadTemplates();
    // 加载系统设置，预填项目目录 + 输出目录
    await this._loadDefaultProjectDir();
    await this._loadDefaultOutputDir();
    await this._loadAutoSaveSetting();
    await this._loadExportFormats();
    this._startAutoSaveTimer();
    // 检查是否通过 URL 参数加载已有批量报告
    const params = Router.getParams();
    if (params.id) {
      await this.loadExistingBatch(parseInt(params.id));
      await this.refreshWorkspaceStatus();
    }
    // 离开页面期间可能有后台任务在跑，回来后尝试恢复
    this._resumeActiveTask();
  },

  methods: {
    /**
     * 第3步图片栏「从项目 截图/ 重新扫描」按钮（模板可调用）。
     * Vue 3 在浏览器内编译模板时，下划线开头的方法不会挂到模板上下文，
     * 直接 @click="_autoUploadScreenshots" 会抛 ReferenceError 且按钮无反应，
     * 因此用这个公开方法转发。
     */
    rescanScreenshots() {
      return this._autoUploadScreenshots(this.config.project_folder, true);
    },

    async loadTeachers() {
      try {
        const result = await API.teachers.list();
        this.teacherList = result.items || [];
      } catch (e) {
        this.$message.error('加载教师列表失败: ' + e.message);
      }
    },

    async loadClasses() {
      try {
        // 按当前教师过滤：未指定教师时显示全部班级
        const result = await API.classes.list(this.currentTeacherId || undefined);
        this.classList = result.items || [];
      } catch (e) {
        this.$message.error('加载班级列表失败: ' + e.message);
      }
    },

    async onTeacherChange(val) {
      // 写回全局设置（教师页、班级管理页共用），并即时刷新班级列表
      const tid = val || null;
      try {
        await API.settings.save({ current_teacher_id: tid });
        if (this.$root) this.$root.currentTeacherId = tid;
        await this.loadClasses();
        await this.loadClassSummaries();
      } catch (e) {
        this.$message.error('切换教师失败: ' + e.message);
      }
    },

    /** 教师栏勾选的生成方式：manual 永远可用 */
    isModeEnabled(mode) {
      return mode === 'manual' || this.enabledGenerationMethods.includes(mode);
    },

    /** 兜底：当前来源若被教师栏关闭或不可用，回退到永远可用的「手动选择目录」，保证第 1 步总有选中项 */
    _normalizeDataSourceMode() {
      if (!this.isModeEnabled(this.dataSourceMode)) {
        this.dataSourceMode = 'manual';
        this.isNoCode = false;
      }
    },

    /** 教师栏勾选变更后持久化，并确保当前来源仍然可用 */
    async onGenerationMethodsChange(val) {
      const methods = Array.isArray(val) ? val.slice() : [];
      if (!methods.includes('manual')) methods.unshift('manual');
      this.enabledGenerationMethods = [...new Set(methods)];
      if (!this.isModeEnabled(this.dataSourceMode)) {
        this.dataSourceMode = 'manual';
      }
      try {
        await API.settings.save({ generation_methods: this.enabledGenerationMethods });
      } catch (e) {
        this.$message.error('保存生成方式失败: ' + e.message);
      }
    },

    /** 手输项目目录后同样扫描 截图/ 文件夹 */
    onProjectFolderInput() {
      this._autoFillCourseName(this.config.project_folder);
      this._autoUploadScreenshots(this.config.project_folder);
    },

    async loadClassSummaries() {
      const map = {};
      await Promise.all(this.classList.map(async c => {
        try {
          const [latest, drafts] = await Promise.all([
            API.batchReports.list(c.id, { page: 1, page_size: 1 }),
            API.batchReports.list(c.id, { status: 'draft', page: 1, page_size: 1 }),
          ]);
          const first = (latest.items || [])[0] || null;
          map[c.id] = {
            batchId: first ? first.id : null,
            lastTopic: first ? (first.course_topic || '未命名课程') : '',
            lastDate: first ? (first.course_date || '') : '',
            draftCount: drafts.total || 0,
          };
        } catch (_) {
          map[c.id] = {};
        }
      }));
      this.classSummaries = map;
    },

    openClassDraft(batchId) {
      if (!batchId) return;
      this.Router.navigate('batch?id=' + batchId);
    },

    async startFromGit(classId) {
      this.startingGitClassId = classId;
      try {
        await this.onClassSelected(classId);
        if (!this.bindingInfo) {
          this.$message.warning('该班级未绑定仓库/分支，请先到班级管理绑定');
          return;
        }
        this.dataSourceMode = 'git';
        await this.generateObjectives();
      } finally {
        this.startingGitClassId = null;
      }
    },

    async loadTemplates() {
      try {
        const [templates, settings] = await Promise.all([
          API.templates.list(),
          API.settings.get().catch(() => ({})),
        ]);
        this.templateList = templates;
        this.recentTemplateIds = Array.isArray(settings.recent_template_ids)
          ? settings.recent_template_ids : [];
        if (Array.isArray(settings.generation_methods)) {
          const allowed = ['manual', 'text', 'course', 'git'];
          const methods = settings.generation_methods.filter(m => allowed.includes(m));
          if (!methods.includes('manual')) methods.unshift('manual');
          this.enabledGenerationMethods = [...new Set(methods)];
          if (!this.isModeEnabled(this.dataSourceMode)) this.dataSourceMode = 'manual';
        }
      } catch (e) {
        console.error('加载模板列表失败:', e);
      }
      // 兜底：当前选中的若是阶段模板，纠正为第一个课程模板
      const courseList = this.courseTemplateList;
      if (courseList.length > 0 && !courseList.some(t => t.id === this.config.template_id)) {
        this.config.template_id = courseList[0].id;
      }
      this.loadTemplateItems(this.config.template_id);
    },

    /** 根据班级预设 / 最近使用自动选定模板。返回是否发生了切换 */
    _autoPickTemplateForClass(classId) {
      const courseList = this.courseTemplateList;
      if (courseList.length === 0) return false;
      const cls = this.classList.find(c => c.id === classId);
      let picked = null;
      // 优先级 1：班级预设模板
      if (cls && cls.preset_template_id && courseList.some(t => t.id === cls.preset_template_id)) {
        picked = cls.preset_template_id;
      }
      // 优先级 2：最近使用的模板
      if (!picked) {
        const recent = this.recentCourseTemplates;
        if (recent.length > 0) picked = recent[0].id;
      }
      if (picked && picked !== this.config.template_id) {
        this.config.template_id = picked;
        // 必须同步刷新生成项：第3步「模板生成内容」面板用 templateItems 显示标签，
        // 不刷新会残留上一个模板（如从单片机切到 Python 仍显示「搭建/传感器」）。
        this.loadTemplateItems(picked);
        return true;
      }
      return false;
    },

    /** 记录模板到「最近使用」（最近的排最前，去重，最多 8 个），异步持久化 */
    _recordRecentTemplate(templateId) {
      if (!templateId) return;
      const ids = [templateId, ...(this.recentTemplateIds || []).filter(x => x && x !== templateId)].slice(0, 8);
      this.recentTemplateIds = ids;
      API.settings.save({ recent_template_ids: ids }).catch(() => {});
    },

    /** 点击「最近使用」快捷标签选模板 */
    onTemplateSelected(id) {
      if (id === this.config.template_id) return;
      this.config.template_id = id;
      this.onTemplateChange();
    },

    /** 更换模板：已有生成结果时提示需重新生成，并清空旧结果避免错配 */
    async onTemplateChange() {
      await this.loadTemplateItems(this.config.template_id);
      if (this.batchResults.length === 0) return;
      this.$message.warning('模板已更换，请重新生成报告以按新模板内容生成。');
      this.batchResults = [];
      this._stopBatchPolling();
      this.batchRunning = false;
      this.batchTaskId = null;
    },

    async onClassSelected(classId) {
      // 班级绑定可能在「班级管理」里改过（含分支），进入工作台前刷新，
      // 否则 analysis 会拿到切换前的旧绑定，读到的自然是旧分支内容。
      await this.loadClasses();
      this.config.class_id = classId;
      // 按班级预设 / 最近使用自动选定模板
      const tplSwitched = this._autoPickTemplateForClass(classId);
      if (tplSwitched) this.batchResults = [];
      this.workflowStep = 1;
      // 默认聚焦：班级已绑定仓库且教师栏勾选了 Git 时默认 Git 分析，否则默认「手动选择目录」。
      // 必须先判断 isModeEnabled('git')——未勾选时 Git 卡片隐藏，无条件切 git 会让第 1 步无任何选中项。
      this.dataSourceMode = (this.bindingInfo && this.isModeEnabled('git')) ? 'git' : 'manual';
      this._normalizeDataSourceMode();
      // 清空上一节课残留的生成状态：日期/名称/进度/草稿，避免第 2 步沿用旧记录
      this.resetLessonState();
      this.loadFirstStudentId(classId);
      // 预加载评分维度，供第2步五维评分卡片使用（生成前录入）
      if (!this.dimensions.length) this.loadDimensions();
      // 已绑定分支的班级：把项目文件夹切到该班级绑定的仓库工程根目录
      this._applyClassRepoRoot(classId);
      await this.refreshWorkspaceStatus();
      // 若有离开期间启动的后台生成任务，恢复进度或结果
      this._resumeActiveTask();
    },

    _applyClassRepoRoot(classId) {
      const c = this.classList.find(cls => cls.id === classId);
      if (!c || !c.repo_path || !c.branch) {
        this.objectivesFolderKey = null;
        return;
      }
      const root = String(c.repo_path).replace(/\/+$/, '');
      if (!root) return;
      const key = root + '|' + c.branch;
      const current = String(this.config.project_folder || '').replace(/\/+$/, '');
      const inRepo = current === root || current.startsWith(root + '/');
      // 分支变了，或上次留下的目录不在当前仓库内：退回仓库根，
      // 让 git 分析从新分支的最近提交重新推断课程文件夹。
      if (!inRepo || this.objectivesFolderKey !== key) {
        this.config.project_folder = root;
        this.objectivesResult = null;
        this.objectivesError = '';
        this.writeHeaderResult = null;
      }
      this.objectivesFolderKey = key;
    },

    /** 当前目录是否为「仓库根」，是的话后端会按分支重新推断课程目录 */
    _isRepoRootFolder() {
      const info = this.bindingInfo;
      if (!info || !this.config.project_folder) return false;
      const root = String(info.repoPath).replace(/\/+$/, '');
      return String(this.config.project_folder).replace(/\/+$/, '') === root;
    },

    // ===== 工作区分支切换 =====
    async refreshWorkspaceStatus() {
      const info = this.bindingInfo;
      if (!info) {
        this.workspaceStatus = null;
        return;
      }
      try {
        this.workspaceStatus = await API.classes.workspace(info.repoPath);
      } catch (e) {
        this.workspaceStatus = null;
      }
    },

    async openWorkspaceDialog() {
      this.showWorkspaceDialog = true;
      this.workspaceReposLoading = true;
      try {
        const res = await API.classes.repos();
        this.workspaceRepos = res.items || [];
      } catch (e) {
        this.workspaceRepos = [];
        this.$message.error('加载仓库列表失败: ' + e.message);
      } finally {
        this.workspaceReposLoading = false;
      }
      const info = this.bindingInfo;
      // 绑定仓库不在自动发现目录里时，也把它加进候选列表
      if (info && !this.workspaceRepos.some(r => r.path === info.repoPath)) {
        try {
          const [branches, workspace] = await Promise.all([
            API.classes.repoBranches(info.repoPath),
            API.classes.workspace(info.repoPath),
          ]);
          this.workspaceRepos.unshift({
            name: info.repoName,
            path: info.repoPath,
            branches: branches.branches || [],
            current_branch: workspace.current_branch || null,
          });
        } catch (e) {
          // 仓库读取失败时保留原列表，用户仍会看到切换失败提示
        }
      }
      const target = this.workspaceRepos.find(r => r.path === (info && info.repoPath));
      this.workspaceRepoPath = target ? target.path : (this.workspaceRepos[0]?.path || '');
      this.workspaceBranch = target && info && info.branch
        ? info.branch
        : (this.workspaceRepos.find(r => r.path === this.workspaceRepoPath)?.current_branch || '');
      await this._refreshDialogWorkspace();
    },

    async onWorkspaceRepoChange(path) {
      const repo = this.workspaceRepos.find(r => r.path === path);
      this.workspaceBranch = repo
        ? (repo.current_branch || (repo.branches[0] || ''))
        : '';
      await this._refreshDialogWorkspace();
    },

    async _refreshDialogWorkspace() {
      this.dialogWorkspaceStatus = null;
      if (!this.workspaceRepoPath) return;
      try {
        this.dialogWorkspaceStatus = await API.classes.workspace(this.workspaceRepoPath);
      } catch (e) {
        // 状态读取失败不阻止尝试切换，后端会给出明确错误
      }
    },

    async confirmSwitchWorkspace() {
      if (!this.workspaceRepoPath || !this.workspaceBranch) {
        this.$message.warning('请选择仓库和目标分支');
        return;
      }
      if (this.dialogWorkspaceStatus && this.dialogWorkspaceStatus.current_branch === this.workspaceBranch) {
        this.$message.info('当前已在该分支');
        this.showWorkspaceDialog = false;
        return;
      }
      const repoName = String(this.workspaceRepoPath).split('/').filter(Boolean).pop() || this.workspaceRepoPath;
      const from = this.dialogWorkspaceStatus?.current_branch || '未知';
      try {
        await this.$confirm(
          `确定把仓库「${repoName}」从 ${from} 切换到 ${this.workspaceBranch}？PyCharm / CLI 中打开的同一仓库也会切换。`,
          '切换工作区',
          { type: 'warning', confirmButtonText: '确认切换' },
        );
      } catch (e) {
        return;
      }
      this.workspaceSwitching = true;
      try {
        const result = await API.classes.switchWorkspace({
          repo_path: this.workspaceRepoPath,
          branch: this.workspaceBranch,
        });
        this.$message.success(result.switched ? `已切换到 ${result.current_branch}` : `当前已是 ${result.current_branch}`);
        this.showWorkspaceDialog = false;
        this.writeHeaderResult = null;
        // 分支变了，旧目录是上一个分支推断出来的；退回仓库根，
        // 下次「从提交生成目标」会按新分支重新推断课程目录。
        const info = this.bindingInfo;
        if (info && this.workspaceRepoPath === info.repoPath && result.switched) {
          this.config.project_folder = info.repoPath;
          this.objectivesFolderKey = null;
          this.objectivesResult = null;
          this.objectivesError = '';
          this.$message.info('课程目录已重置为仓库根，下次分析会按新分支重新推断');
        }
        await this.refreshWorkspaceStatus();
      } catch (e) {
        this.$message.error('切换失败：' + e.message);
        await this._refreshDialogWorkspace();
      } finally {
        this.workspaceSwitching = false;
      }
    },

    async switchToBoundBranch() {
      const info = this.bindingInfo;
      if (!info) return;
      this.workspaceRepoPath = info.repoPath;
      this.workspaceBranch = info.branch;
      await this._refreshDialogWorkspace();
      await this.confirmSwitchWorkspace();
    },

    async loadFirstStudentId(classId) {
      try {
        // P3: 服务端按班级过滤，避免 200 上限漏人（200+ 学生班级）
        const result = await API.students.list({ class_id: classId, page: 1, page_size: 500 });
        this.studentList = result.items || [];
        this.firstStudentId = this.studentList.length > 0 ? this.studentList[0].id : null;
        // 初始化逐学生观察字典与第 2 步生成勾选（默认全选）
        this.observations = {};
        const checked = {};
        for (const s of this.studentList) {
          this.observations[s.id] = '';
          checked[s.id] = true;
        }
        this.generateChecked = checked;
        if (!this.firstStudentId) {
          this.$message.warning('该班级暂无学生，请先添加学生');
        }
      } catch (e) {
        console.error('加载学生列表失败:', e);
      }
    },

    changeClass() {
      this.backToClassList();
    },

    /** 回到班级选择卡片（保留班级列表与模板设置） */
    backToClassList() {
      this.config.class_id = null;
      this.selectedClassId = null;
      this.workflowStep = 1;
      // 清空上一节课残留的生成状态
      this.resetLessonState();
      this.loadClassSummaries();
    },

    /**
     * 重置「一节课」的生成状态。进入班级、返回班级列表时调用，
     * 保证每次生成都从干净的初始状态开始，不沿用上一次的课程名/日期/进度/草稿。
     */
    resetLessonState() {
      this._stopBatchPolling();
      this.batchId = null;
      this.batchResults = [];
      this.batchProgress = 0;
      this.batchProgressText = '';
      this.batchRunning = false;
      this.batchTaskId = null;
      this.batchElapsed = 0;
      this.batchCancelling = false;
      this.courseStageInfo = null;
      this.stagePopoverVisible = false;
      this._stageLoadSeq++;
      this.exportProgress = 0;
      this.exportProgressText = '';
      this.exporting = false;
      this.exportChecked = {};
      this.selectAllExport = true;
      this.observations = {};
      this.objectivesResult = null;
      this.lessonFolderCorrected = false;
      this.objectivesError = '';
      this.objectivesCommentDraft = '';
      this.writeHeaderResult = null;
      this.showPreviewDialog = false;
      this.previewHtml = '';
      this.previewError = '';
      // 课程名/日期回到默认值，等第 1 步 Git 分析后自动识别
      this.config.course_topic = '';
      this.config.course_date = new Date().toISOString().slice(0, 10);
      this.courseDateManuallyEdited = false;
      this.courseAutoIdentified = false;
      this.autosaveDirty = false;
      this.autosaveStatus = 'idle';
      this.autosaveLastSavedAt = null;
      this._autosavePending = false;
      this.config.course_description = '';
      this.config.teacher_observation = '';
      this.config.course_stage = 'auto';
      // 目录也重置：进班级后由 _applyClassRepoRoot 重新定位到绑定仓库根
      this.config.project_folder = '';
      this.objectivesFolderKey = null;
      // 截图与默认图也必须清空：否则上一节课（如 C++ 课程）扫描/上传的截图会
      // 残留到下一节课，被当成新报告的「作品展示/程序展示」默认图串课。
      this.config.run_screenshots = [];
      this.config.code_screenshots = [];
      this.config.homework_screenshots = [];
      this.config.screenshot_paths = [];
      this.batchDefaultImages = { works: '', process: '' };
      this.selectedCourseLesson = null;
      this.courseLessonId = null;
      this._lastScannedFolder = '';
      this.screenshotCategory = 'run';
      this.resetSharedContent();
    },

    /** 课程日期被教师手动修改：标记为手动，后续 Git 分析不再覆盖 */
    onCourseDateChanged() {
      this.courseDateManuallyEdited = true;
      this.autoSaveShared();
    },

    /** 彻底退出工作台，回到首页 */
    exitWorkbench() {
      this.backToClassList();
      if (this.Router) this.Router.navigate('dashboard');
    },

    /** 第 1 步：手动选择目录（有代码） */
    chooseManualMode() {
      this.dataSourceMode = 'manual';
      this.isNoCode = false;
    },

    /** 第 1 步：纯手动填写（无代码，如机器人编程） */
    chooseTextMode() {
      this.dataSourceMode = 'text';
      this.isNoCode = true;
    },

    chooseGitMode() {
      this.dataSourceMode = 'git';
      this.isNoCode = false;
      if (!this.bindingInfo) {
        this.$message.warning('该班级未绑定仓库/分支，请先到「班级管理」绑定，或改用手动选择目录/手动填写内容');
      }
    },

    // P3: 课程库来源
    chooseCourseMode() {
      this.dataSourceMode = 'course';
      this.isNoCode = true;  // 课程库内容以知识点为准，无需分析代码
      // 目录逐级选择为主入口，懒加载课程树；搜索结果不预先铺开，由用户主动搜索。
      if (!this.courseTreeOptions.length) {
        this.loadCourseTree();
      }
    },
    /** 加载课程树并构建级联选择器选项（方向 › 阶段 › 章 › 课） */
    async loadCourseTree() {
      try {
        const tree = await API.courses.tree();
        const options = [];
        const lessonMap = {};
        for (const t of (tree.types || [])) {
          const tNode = { value: 'type:' + t.name, label: t.name, children: [] };
          for (const st of (t.stages || [])) {
            const stNode = { value: 'stage:' + st.id, label: st.name, children: [] };
            for (const ch of (st.chapters || [])) {
              const chNode = { value: 'chapter:' + ch.id, label: ch.name, children: [] };
              for (const ls of (ch.lessons || [])) {
                const val = 'lesson:' + ls.id;
                chNode.children.push({ value: val, label: ls.name });
                lessonMap[val] = {
                  ...ls,
                  path: { course_type: t.name, stage: st.name, chapter: ch.name }
                };
              }
              if (chNode.children.length) stNode.children.push(chNode);
            }
            if (stNode.children.length) tNode.children.push(stNode);
          }
          if (tNode.children.length) options.push(tNode);
        }
        this.courseTreeOptions = options;
        this.courseLessonMap = lessonMap;
      } catch (e) {
        this.$message.error('加载课程目录失败: ' + e.message);
      }
    },
    /** 级联选择器选中一节课后，走与搜索结果相同的选课逻辑 */
    onCourseCascadeChange(path) {
      if (!path || !path.length) return;
      const lessonVal = path[path.length - 1];
      const ls = this.courseLessonMap[lessonVal];
      if (ls) this.selectCourseLesson(ls);
    },
    async searchCourseLessons() {
      try {
        const q = (this.courseSearchQ || '').trim();
        this.courseSearchResults = await API.courses.search(q, 20);
        if (!this.courseSearchResults.length) {
          this.$message.info('未找到课程，可换关键词或改用其他来源');
        }
      } catch (e) {
        this.$message.error('搜索课程库失败: ' + e.message);
      }
    },
    selectCourseLesson(ls) {
      this.courseLessonId = ls.id;
      this.selectedCourseLesson = ls;
      // 回填知识点（用户可到第 2 步再改）
      if (ls.knowledge_points && ls.knowledge_points.length) {
        this.sharedContent.knowledge_points = [...ls.knowledge_points].slice(0, 5);
      }
      // 课程名回填（≤10 字）
      if (ls.name) {
        this.config.course_topic = ls.name.slice(0, 10);
      }
      this.$message.success('已选择课程：' + ls.name);
    },

    /** 第 2 步：全选 / 清空本课生成人员 */
    selectAllGenerate(val) {
      const checked = {};
      for (const s of this.studentList) checked[s.id] = val;
      this.generateChecked = checked;
    },

    /** Git 目标生成后，若知识点预览为空则自动填入（用户已填过就不覆盖） */
    _syncKpFromObjectives() {
      const result = this.objectivesResult;
      if (!result || !Array.isArray(result.objectives)) return;
      const kps = result.objectives
        .slice(0, 5)
        .map(o => String(o).replace(/[。；;，,、\s]+$/, '').slice(0, 15))
        .filter(Boolean);
      if (!kps.length) return;
      if (JSON.stringify(kps) === JSON.stringify(this.sharedContent.knowledge_points || [])) return;
      // 课程目标已变化（例如从「幽灵射击 2」切到「幽灵射击 3」）：
      // 同步新的知识点，并让上一节课的模板生成内容失效。
      // 否则生成时 existing_content.generated_fields 会把旧字段全量复用，
      // 导致 AI 全部跳过，报告仍按上一节课的内容生成。
      this.sharedContent.knowledge_points = kps;
      if (Object.keys(this.sharedContent.generated_fields || {}).length > 0) {
        this.sharedContent.generated_fields = {};
        this.generatedJsonDrafts = {};
        this.$message.info('课程目标已更新，旧模板内容已清空，请重新生成报告');
      }
    },

    goPrevStep() {
      if (this.workflowStep > 1) this.workflowStep -= 1;
    },

    goNextStep() {
      if (!this.canGoNext || this.workflowStep >= 4) return;
      this.workflowStep += 1;
      window.scrollTo({ top: 0, behavior: 'smooth' });
    },

    resetSharedContent() {
      this.sharedContent = {
        knowledge_points: [],
        ability_improvement: '',
        content_items: [],
        vocabulary: { word: '', phonetic: '', meaning: '', example: '' },
        // PR1：hint（单数字符串）是新字段，hints/goal 保留以兼容老数据
        homework: { goal: '', hint: '', hints: [], questions: [] },
        generated_fields: {},
      };
      this.generatedJsonDrafts = {};
      this.isNoCode = false;
      this.config.course_description = '';
    },

    // ===== 知识点 =====
    showKpInput() {
      this.kpInputVisible = true;
      this.$nextTick(() => {
        if (this.$refs.kpInputRef) this.$refs.kpInputRef.focus();
      });
    },
    confirmKp() {
      const v = this.kpInputValue.trim();
      if (v && !this.sharedContent.knowledge_points.includes(v) && this.sharedContent.knowledge_points.length < 5) {
        this.sharedContent.knowledge_points.push(v);
      }
      this.kpInputValue = '';
      this.kpInputVisible = false;
    },
    removeKp(i) {
      this.sharedContent.knowledge_points.splice(i, 1);
    },

    // ===== 内容项 =====
    removeContentItem(i) {
      this.sharedContent.content_items.splice(i, 1);
    },

    // ===== 作业 =====
    addHint() {
      if (!this.sharedContent.homework.hints) this.sharedContent.homework.hints = [];
      this.sharedContent.homework.hints.push('');
    },
    removeHint(i) {
      this.sharedContent.homework.hints.splice(i, 1);
    },

    // ===== 多题模式 =====
    addQuestion() {
      if (!this.sharedContent.homework.questions) this.sharedContent.homework.questions = [];
      this.sharedContent.homework.questions.push({ goal: '', hint: '' });
    },
    removeQuestion(qi) {
      if (!this.sharedContent.homework.questions) return;
      this.sharedContent.homework.questions.splice(qi, 1);
    },
    addQuestionHint(qi) {
      if (!this.sharedContent.homework.questions) return;
      const q = this.sharedContent.homework.questions[qi];
      if (!q) return;
      if (!q.hints) q.hints = [];
      q.hints.push('');
    },
    removeQuestionHint(qi, hi) {
      if (!this.sharedContent.homework.questions) return;
      const q = this.sharedContent.homework.questions[qi];
      if (!q || !q.hints) return;
      q.hints.splice(hi, 1);
    },

    // ===== 从系统设置加载默认项目目录 =====
    async _loadDefaultProjectDir() {
      if (this.config.project_folder) return; // 已有值不覆盖
      try {
        const s = await API.settings.get();
        if (s.default_project_dir) {
          this.config.project_folder = s.default_project_dir;
        }
      } catch (_) { /* 静默失败，不影响主流程 */ }
    },

    async _loadDefaultOutputDir() {
      if (this.config.output_dir) return;
      try {
        const s = await API.settings.get();
        const real = s.custom_output_dir || s.default_project_dir || '';
        if (real) {
          this.config.output_dir = real;
        }
      } catch (_) { /* 静默失败，不影响主流程 */ }
    },

    async _loadAutoSaveSetting() {
      try {
        const s = await API.settings.get();
        const sec = Number(s.auto_save_interval_seconds);
        if (Number.isFinite(sec) && sec >= 10 && sec <= 120) {
          this.autoSaveIntervalSeconds = sec;
        }
      } catch (_) { /* 使用默认 30 秒 */ }
    },

    // 从系统设置加载导出格式（含长图），让第 4 步默认勾选与设置页一致
    async _loadExportFormats() {
      try {
        const s = await API.settings.get();
        const formats = Array.isArray(s.export_formats) ? s.export_formats : null;
        if (formats && formats.length) {
          const valid = formats.filter(f => ['pdf', 'word', 'long'].includes(f));
          if (valid.length) this.exportFormats = valid;
        }
      } catch (_) { /* 使用默认 pdf + word */ }
    },

    _startAutoSaveTimer() {
      this._stopAutoSaveTimer();
      const sec = Math.max(10, Number(this.autoSaveIntervalSeconds) || 30);
      this._autoSaveTimer = setInterval(() => {
        if (!this.batchId || !this.autosaveDirty) return;
        if (this.savingAll || this.batchRunning || this.exporting) return;
        this.saveAllRecords(true);
      }, sec * 1000);
    },

    _stopAutoSaveTimer() {
      if (this._autoSaveTimer) {
        clearInterval(this._autoSaveTimer);
        this._autoSaveTimer = null;
      }
    },

    markAutosaveDirty() {
      if (!this.batchId) return;
      this.autosaveDirty = true;
      if (this.autosaveStatus === 'saving') {
        this._autosavePending = true;
      } else {
        this.autosaveStatus = 'dirty';
      }
    },

    markAutosaveSaved() {
      if (this._autosavePending) {
        this._autosavePending = false;
        this.autosaveStatus = 'dirty';
        return;
      }
      this.autosaveDirty = false;
      this.autosaveStatus = 'saved';
      this.autosaveLastSavedAt = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    },

    /**
     * 生成目标前自动对齐工作区分支：
     * - 班级未绑定仓库/分支：无需处理；
     * - 当前检出与绑定一致：直接继续；
     * - 不一致（含 detached HEAD）：自动 checkout 到绑定分支后再分析；
     * - 工作区有未提交改动：中止并提示，绝不强制覆盖用户改动。
     * 返回 true 表示可以继续分析，false 表示已把原因写进 objectivesError。
     */
    async _ensureWorkspaceOnBoundBranch() {
      const info = this.bindingInfo;
      if (!info) return true;

      let status;
      try {
        status = await API.classes.workspace(info.repoPath);
        this.workspaceStatus = status;
      } catch (e) {
        // 读取状态失败时仍可继续分析（后端读的是绑定分支只读快照），但要提醒用户
        this.$message.warning('无法读取工作区状态，分析仍按绑定分支快照进行：' + e.message);
        return true;
      }

      if (status.current_branch === info.branch) return true;

      const from = status.current_branch || 'detached HEAD';
      if (status.dirty) {
        const files = (status.changed_files || []).slice(0, 3).join('、') || '（见仓库 git status）';
        this.objectivesError = '工作区有未提交改动（' + files + '），无法自动切换到 '
          + info.branch + '。请先提交或撤销后再点「从提交生成目标」。';
        this.$message.error('无法自动切换工作区：存在未提交改动');
        return false;
      }

      this.objectivesProgressText = '工作区当前为 ' + from + '，正在自动切换到 ' + info.branch + '...';
      try {
        const result = await API.classes.switchWorkspace({
          repo_path: info.repoPath,
          branch: info.branch,
        });
        this.workspaceStatus = result;
        this.writeHeaderResult = null;
        this.$message.success('工作区已自动切换到 ' + info.branch);
        return true;
      } catch (e) {
        this.objectivesError = '自动切换工作区失败（' + from + ' → ' + info.branch + '）：' + e.message;
        this.$message.error('自动切换工作区失败，请先处理未提交改动后重试');
        return false;
      }
    },

    // ===== Git 提交差异 → 课程目标预览 =====
    async generateObjectives() {
      if (!this.config.project_folder) {
        this.$message.warning('请先选择项目文件夹');
        return;
      }
      this.showObjectivesDialog = true;
      this.objectivesLoading = true;
      this.objectivesProgressText = '正在检查工作区分支...';
      this.objectivesError = '';
      this.objectivesResult = null;
      this.lessonFolderCorrected = false;
      this.objectivesCommentDraft = '';
      this.writeHeaderResult = null;
      this.headerTargetFile = null;
      this.headerCodeFiles = [];
      this.headerFilesError = '';
      try {
        // 班级绑定了仓库+分支时，先把真实工作区切到绑定分支，
        // 否则后续按推断出的课程目录写回注释/生成报告会落在不同分支的代码上。
        const ready = await this._ensureWorkspaceOnBoundBranch();
        if (!ready) return;
        // 分支可能刚被切换（手动或自动）：旧目录是上一个分支推断出来的，
        // 必须退回仓库根，否则后端会按旧目录做 path-limited 分析，读到切换前的内容。
        const binding = this.bindingInfo;
        if (binding) {
          const key = binding.repoPath + '|' + binding.branch;
          if (this.objectivesFolderKey && this.objectivesFolderKey !== key) {
            this.config.project_folder = binding.repoPath;
            this.$message.info('分支已变化，已从仓库根重新推断课程目录');
          }
        }
        this.objectivesProgressText = '正在分析提交差异并生成目标...';
        this.objectivesResult = await API.projects.gitObjectives({
          folder: this.config.project_folder,
          class_id: this.config.class_id,
        });
        // 若提交分析推断出了具体课程目录，把工作台也切过去，
        // 避免后续写入注释和生成报告仍从仓库根目录读取。
        // 课程名称：优先用 Git 提交分析出的 course_title（AI 从提交信息提取，最准确）。
        // 用户若已手动填写则不覆盖；清空状态后每次都能重新识别。
        const aiTitle = this.objectivesResult.course_title;
        if (!this.config.course_topic && aiTitle) {
          this.config.course_topic = String(aiTitle).slice(0, 10);
        }
        // 课程日期：用本次分析对应的最后一次提交日期（YYYY-MM-DD），用户可再手动修改。
        const commitDate = this.objectivesResult.last_commit && this.objectivesResult.last_commit.date;
        if (commitDate && !this.courseDateManuallyEdited) {
          this.config.course_date = String(commitDate).slice(0, 10);
        }
        this.courseAutoIdentified = true;
        const lessonFolder = this.objectivesResult.lesson_folder;
        if (lessonFolder && lessonFolder !== this.config.project_folder) {
          this.config.project_folder = lessonFolder;
          // 课程名仍为空时，退回从目录名推断
          this._autoFillCourseName(lessonFolder);
        }
        // Git 方式也必须扫描截图：无论是否推断出子目录，都用最终目录强制扫描一次。
        // 之前仅在 lessonFolder 变化时扫描，导致目录=仓库根时截图始终不出现。
        if (this.config.project_folder) {
          await this._autoUploadScreenshots(this.config.project_folder, true);
        }
        // 记住当前目录是依据哪个分支推断的，分支变化后需要重新推断
        if (binding) {
          this.objectivesFolderKey = binding.repoPath + '|' + (this.objectivesResult.branch || binding.branch);
        }
        // 把目标同步到第 2 步的知识点预览，用户可在生成报告前继续修改
        this._syncKpFromObjectives();
        this.objectivesCommentDraft = this.objectivesCommentBlock;
        await this._loadHeaderCodeFiles();
      } catch (e) {
        this.objectivesError = '生成失败：' + e.message;
      } finally {
        this.objectivesLoading = false;
      }
    },

    async _loadHeaderCodeFiles() {
      this.headerFilesLoading = true;
      this.headerFilesError = '';
      try {
        const result = await API.projects.listCodeFiles({ folder: this.config.project_folder });
        this.headerCodeFiles = result.files || [];
        if (result.error) this.headerFilesError = result.error;
        if (result.entry_file) this.headerTargetFile = result.entry_file;
      } catch (e) {
        this.headerFilesError = '加载代码文件列表失败: ' + e.message;
      } finally {
        this.headerFilesLoading = false;
      }
    },

    rebuildObjectivesComment() {
      this.objectivesCommentDraft = this.objectivesCommentBlock;
    },

    async writeObjectivesToHeader() {
      if (!this.objectivesCommentDraft.trim()) {
        this.$message.warning('注释内容不能为空');
        return;
      }
      this.headerWriting = true;
      this.writeHeaderResult = null;
      try {
        const result = await API.projects.writeHeaderComment({
          folder: this.config.project_folder,
          comment: this.objectivesCommentDraft,
          entry_file: this.headerTargetFile || null,
          class_id: this.config.class_id,
          auto_commit: true,
        });
        this.writeHeaderResult = result;
        this.$message.success(
          result.commit
            ? '知识点注释已写入并并入上次提交（未新增提交记录）'
            : '知识点注释已写入，但未自动提交，请查看结果提示'
        );
        // 用户手动改写了课程目标注释：旧模板内容不再对应新目标，清空以避免生成时全量复用
        const block = (this.objectivesCommentBlock || '').trim();
        if (block && this.objectivesCommentDraft.trim() !== block
            && Object.keys(this.sharedContent.generated_fields || {}).length > 0) {
          this.sharedContent.generated_fields = {};
          this.generatedJsonDrafts = {};
          this.$message.info('课程目标已修改，旧模板内容已清空，请重新生成报告');
        }
      } catch (e) {
        this.$message.error('写入失败：' + e.message);
      } finally {
        this.headerWriting = false;
      }
    },

    async copyObjectivesComment() {
      const text = this.objectivesCommentDraft || this.objectivesCommentBlock;
      if (!text) return;
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
        } else {
          const ta = document.createElement('textarea');
          ta.value = text;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          document.body.removeChild(ta);
        }
        this.$message.success('注释已复制，可粘贴到 main.py 顶部');
      } catch (e) {
        this.$message.error('复制失败：' + e.message);
      }
    },

    // ===== 目录浏览器 =====
    async openDirBrowser(mode = 'project') {
      // 手动更正 Git 目录时，从「 binding 仓库根」开始浏览更方便定位到正确课程目录；
      // 仓库根取不到时退回当前 project_folder / localStorage。
      const isGitCorrect = mode === 'git-folder';
      this._dirBrowserMode = isGitCorrect ? 'git-folder' : 'project';
      this.dirBrowserPath = '';
      this.dirBrowserItems = [];
      this.dirBrowserError = null;
      this.showDirBrowser = true;
      const repoRoot = this.bindingInfo && this.bindingInfo.repoPath;
      const startPath = (isGitCorrect && repoRoot)
        ? repoRoot
        : (this.config.project_folder || localStorage.getItem('lastDirBrowserPath') || '');
      await this.browseToDir(startPath);
    },

    browseOutputDir() {
      this._dirBrowserMode = 'output';
      this.dirBrowserPath = this.config.output_dir || '';
      this.dirBrowserItems = [];
      this.dirBrowserError = null;
      this.showDirBrowser = true;
      const startPath = this.config.output_dir
        || localStorage.getItem('lastOutputDirBrowserPath')
        || '';
      this.browseToDir(startPath);
    },

    async browseToDir(path) {
      this.dirBrowserLoading = true;
      this.dirBrowserError = null;
      try {
        const result = await API.projects.listDir({ path });
        if (result.error) {
          this.dirBrowserError = result.error;
          return;
        }
        this.dirBrowserPath = result.path;
        this.dirBrowserItems = result.items;
        if (result.path) {
          const key = this._dirBrowserMode === 'output' ? 'lastOutputDirBrowserPath' : 'lastDirBrowserPath';
          localStorage.setItem(key, result.path);
        }
      } catch (e) {
        this.dirBrowserError = '加载失败: ' + e.message;
      } finally {
        this.dirBrowserLoading = false;
      }
    },

    selectDirBrowserPath() {
      if (!this.dirBrowserPath) return;
      if (this._dirBrowserMode === 'output') {
        this.config.output_dir = this.dirBrowserPath;
      } else if (this._dirBrowserMode === 'git-folder') {
        this._applyCorrectedLessonFolder(this.dirBrowserPath);
      } else {
        this.config.project_folder = this.dirBrowserPath;
        // 自动识别项目名称：取路径最后一级作为课程名
        this._autoFillCourseName(this.dirBrowserPath);
        // 自动检测 截图/ 文件夹中的截图并上传
        this._autoUploadScreenshots(this.dirBrowserPath);
      }
      this.showDirBrowser = false;
    },

    /**
     * 手动更正 Git 识别出的课程目录。
     * 识别可能指向上一节课（对旧内容做了修改），导致截图扫描落到错误目录。
     * 更正后：同步展示与生效目录、清空旧截图、强制按新目录重扫。
     */
    async _applyCorrectedLessonFolder(folderPath) {
      if (!folderPath) return;
      const prev = this.config.project_folder;
      this.config.project_folder = folderPath;
      this.lessonFolderCorrected = true;
      // 同步展示用目录，避免 UI 仍显示旧的自动识别值
      if (this.objectivesResult) {
        this.objectivesResult.lesson_folder = folderPath;
        this.objectivesResult.lesson_folder_exists = true;
      }
      // 目录变了才清旧截图：避免上一节课的图片残留到新课
      if (folderPath !== prev) {
        this.config.run_screenshots = [];
        this.config.code_screenshots = [];
        this.config.homework_screenshots = [];
        this.config.screenshot_paths = [];
        this._lastScannedFolder = null;
      }
      // 强制扫描新目录，确保截图按更正后的目录识别
      await this._autoUploadScreenshots(folderPath, true);
      this.$message.success('课程目录已更正，截图已按新目录重新识别');
    },

    _autoFillCourseName(folderPath) {
      if (!folderPath || this.config.course_topic) return;
      let name = folderPath.replace(/\/+$/, '').split(/[/\\]/).pop() || '';
      // 去掉前导序号，如 "1."、"21-24."、"33-36."
      name = name.replace(/^\d+(-?\d+)?[.、]\s*/, '');
      // 去掉末尾的括号数字，如 (1) → 豆瓣电影TOP250
      name = name.replace(/\s*\(\d+\)\s*$/, '');
      if (name && name.length <= 20) {
        this.config.course_topic = name;
      }
    },

    async _autoUploadScreenshots(folderPath, force = false) {
      if (!folderPath) return;
      if (!force && folderPath === this._lastScannedFolder) return;
      try {
        const result = await API.projects.scanScreenshots({ folder: folderPath, class_id: this.config.class_id });
        this._lastScannedFolder = folderPath;
        // 从 截图/ 目录扫描：{ run_screenshots, code_screenshots, homework_screenshots, other_screenshots }
        const found = {
          run: (result.run_screenshots || []).map(s => s.url),
          code: (result.code_screenshots || []).map(s => s.url),
          homework: (result.homework_screenshots || []).map(s => s.url),
          other: (result.other_screenshots || []).map(s => s.url),
        };
        const totalShots = found.run.length + found.code.length + found.homework.length + found.other.length;
        // 只有扫描到图片才替换，避免扫描失败时清空用户已手工上传的截图
        if (totalShots > 0) {
          this.config.run_screenshots = found.run;
          this.config.code_screenshots = found.code;
          this.config.homework_screenshots = found.homework;
          this.config.screenshot_paths = found.other;
          this.$message.success(`已扫描到 ${totalShots} 张截图（运行/效果 ${found.run.length} / 代码 ${found.code.length} / 作业 ${found.homework.length} / 其他 ${found.other.length}）`);
        } else if (force) {
          this.$message.warning('项目 截图/ 文件夹中没有找到图片');
        }
      } catch (e) {
        console.debug('自动上传截图扫描（可忽略）:', e.message);
      }
    },

    // ===== 截图上传 =====
    async handleScreenshotUpload(options) {
      this.screenshotUploading = true;
      try {
        const result = await API.assets.uploadScreenshot(options.file);
        const cat = this.screenshotCategory;
        if (cat === 'run') {
          this.config.run_screenshots.push(result.path);
        } else if (cat === 'code') {
          this.config.code_screenshots.push(result.path);
        } else if (cat === 'homework') {
          this.config.homework_screenshots.push(result.path);
        } else {
          this.config.screenshot_paths.push(result.path);
        }
        this.$message.success('截图已上传');
      } catch (e) {
        this.$message.error('截图上传失败: ' + e.message);
      } finally {
        this.screenshotUploading = false;
      }
    },

    removeScreenshot(cat, i) {
      if (cat === 'run') {
        this.config.run_screenshots.splice(i, 1);
      } else if (cat === 'code') {
        this.config.code_screenshots.splice(i, 1);
      } else if (cat === 'homework') {
        this.config.homework_screenshots.splice(i, 1);
      } else {
        this.config.screenshot_paths.splice(i, 1);
      }
    },

    // ===== 模板驱动生成内容（第 3 步检查） =====
    async loadTemplateItems(templateId) {
      if (!templateId) { this.templateItems = []; return; }
      const seq = ++this._templateLoadSeq;
      try {
        const cfg = await API.templates.getConfig(templateId);
        if (seq !== this._templateLoadSeq) return;  // 已有更新请求，丢弃旧响应
        const gen = cfg && cfg.generation;
        this.templateItems = Array.isArray(gen && gen.items) ? gen.items : [];
      } catch (e) {
        console.debug('读取模板生成项失败:', e.message);
        if (seq === this._templateLoadSeq) this.templateItems = [];
      }
    },
    jsonText(value) {
      if (value == null) return '';
      if (typeof value === 'string') return value;
      try { return JSON.stringify(value, null, 2); } catch (_) { return String(value); }
    },
    updateGeneratedField(key, value) {
      this.sharedContent.generated_fields = {
        ...this.sharedContent.generated_fields,
        [key]: value,
      };
    },
    /** 把历史遗留值（dict / JSON 字符串 / 任意文本）安全解析为对象 */
    _coerceObject(value) {
      if (value && typeof value === 'object' && !Array.isArray(value)) return value;
      if (typeof value === 'string' && value.trim()) {
        try {
          const parsed = JSON.parse(value);
          if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) return parsed;
        } catch (_) { /* 纯文本，按下面的方式兜底 */ }
      }
      return {};
    },
    /** 把历史遗留值安全解析为 [{key,value}] 列表 */
    _coerceRows(value) {
      if (Array.isArray(value)) {
        return value.map(r => {
          if (r && typeof r === 'object') {
            return { key: String(r.key ?? r.kp ?? r.name ?? ''), value: String(r.value ?? r.text ?? r.desc ?? '') };
          }
          return { key: '', value: String(r ?? '') };
        });
      }
      if (typeof value === 'string' && value.trim()) {
        try {
          const parsed = JSON.parse(value);
          if (Array.isArray(parsed)) return this._coerceRows(parsed);
        } catch (_) { /* 忽略 */ }
      }
      return [];
    },

    // ===== 核心词汇（vocabulary）结构化编辑 =====
    vocabValue(key, field) {
      const v = this._coerceObject(this.sharedContent.generated_fields[key]);
      const raw = v[field];
      return raw == null ? '' : String(raw);
    },
    updateVocab(key, field, value) {
      const v = { ...this._coerceObject(this.sharedContent.generated_fields[key]) };
      v[field] = value;
      this.updateGeneratedField(key, v);
    },

    // ===== 课后拓展（homework）结构化编辑 =====
    homeworkValue(key, field) {
      const v = this._coerceObject(this.sharedContent.generated_fields[key]);
      const raw = v[field];
      return raw == null ? '' : String(raw);
    },
    updateHomework(key, field, value) {
      const v = { ...this._coerceObject(this.sharedContent.generated_fields[key]) };
      v[field] = value;
      this.updateGeneratedField(key, v);
    },
    homeworkCriteria(key) {
      const v = this._coerceObject(this.sharedContent.generated_fields[key]);
      const list = v.criteria ?? v.hints ?? v.questions ?? [];
      if (Array.isArray(list)) return list.map(x => (x && typeof x === 'object') ? String(x.goal ?? x.text ?? x.value ?? '') : String(x));
      return [];
    },
    showHomeworkCriterionInput(key) {
      this.hwCriterionKey = key;
      this.hwCriterionValue = '';
    },
    confirmHomeworkCriterion(key) {
      const text = String(this.hwCriterionValue || '').trim();
      if (text) {
        const v = { ...this._coerceObject(this.sharedContent.generated_fields[key]) };
        const list = [...this.homeworkCriteria(key), text];
        // 沿用原字段名（有 questions 写 questions，否则 criteria），保证渲染兼容
        if (Array.isArray(v.questions)) v.questions = list;
        else v.criteria = list;
        this.updateGeneratedField(key, v);
      }
      this.hwCriterionKey = '';
      this.hwCriterionValue = '';
    },
    removeHomeworkCriterion(key, i) {
      const v = { ...this._coerceObject(this.sharedContent.generated_fields[key]) };
      const list = this.homeworkCriteria(key);
      list.splice(i, 1);
      if (Array.isArray(v.questions)) v.questions = list;
      else v.criteria = list;
      this.updateGeneratedField(key, v);
    },

    // ===== 程序逻辑表格（table）结构化编辑 =====
    tableRows(key) {
      return this._coerceRows(this.sharedContent.generated_fields[key]);
    },
    addTableRow(key) {
      const list = [...this.tableRows(key), { key: '', value: '' }];
      this.updateGeneratedField(key, list);
    },
    removeTableRow(key, i) {
      const list = this.tableRows(key);
      list.splice(i, 1);
      this.updateGeneratedField(key, list);
    },
    updateTableRow(key, i, field, value) {
      const list = this.tableRows(key);
      if (!list[i]) return;
      list[i] = { ...list[i], [field]: value };
      this.updateGeneratedField(key, list);
    },
    showGeneratedTagInput(key) {
      this.generatedTagKey = key;
      this.generatedTagValue = '';
    },
    confirmGeneratedTag(key) {
      const v = String(this.generatedTagValue || '').trim();
      if (v) {
        const list = [...(this.sharedContent.generated_fields[key] || [])];
        if (!list.includes(v)) list.push(v);
        this.updateGeneratedField(key, list);
      }
      this.generatedTagKey = '';
      this.generatedTagValue = '';
    },
    removeGeneratedTag(key, i) {
      const list = [...(this.sharedContent.generated_fields[key] || [])];
      list.splice(i, 1);
      this.updateGeneratedField(key, list);
    },
    addGeneratedCard(key) {
      const list = [...(this.sharedContent.generated_fields[key] || [])];
      list.push({ kp: '', text: '' });
      this.updateGeneratedField(key, list);
    },
    removeGeneratedCard(key, i) {
      const list = [...(this.sharedContent.generated_fields[key] || [])];
      list.splice(i, 1);
      this.updateGeneratedField(key, list);
    },
    updateGeneratedCard(key, i, prop, value) {
      const list = [...(this.sharedContent.generated_fields[key] || [])];
      if (!list[i]) return;
      list[i] = { ...list[i], [prop]: value };
      this.updateGeneratedField(key, list);
    },

    // ===== AI 重新生成单个字段 =====
    async regenerateField(field) {
      if (!this.isNoCode && !this.config.project_folder) {
        this.$message.warning('请先配置项目文件夹');
        return;
      }
      if (!this.isNoCode && !this.config.course_topic) {
        this.$message.warning('请先填写课程名称');
        return;
      }
      if (this.isNoCode && !this.config.course_description) {
        this.$message.warning('请先填写课程描述');
        return;
      }
      if (!this.firstStudentId) {
        this.$message.warning('该班级暂无学生，无法进行 AI 生成');
        return;
      }
      if (this.isNoCode) {
        this.$message.info('纯图文模式暂不支持独立字段重生成，请直接编辑内容或重新批量生成');
        return;
      }
      this.regeneratingFields = { ...this.regeneratingFields, [field]: true };
      try {
        const meta = await API.projects.scan({ folder: this.config.project_folder, class_id: this.config.class_id });
        const result = await API.ai.regenerate({
          project: meta,
          student_id: this.firstStudentId,
          field: field,
          teacher_observation: this.config.teacher_observation || '',
          knowledge_points: this.sharedContent.knowledge_points,
          // PR1：仅在重新生成作业时携带题型
          ...(field === 'homework_vocab' ? { homework_type: this.config.homework_type || 'auto' } : {}),
        });
        // 后端返回 { field, value }
        const value = result.value;
        if (field === 'knowledge_points') {
          this.sharedContent.knowledge_points = value || [];
        } else if (field === 'content_summary') {
          if (value.content_items) this.sharedContent.content_items = value.content_items;
          if (value.ability_improvement) this.sharedContent.ability_improvement = value.ability_improvement;
        } else if (field === 'homework_vocab') {
          if (value.homework) this.sharedContent.homework = value.homework;
          if (value.vocabulary) this.sharedContent.vocabulary = value.vocabulary;
        }
        this.$message.success('重新生成成功');
      } catch (e) {
        this.$message.error('重新生成失败: ' + e.message);
      } finally {
        this.regeneratingFields = { ...this.regeneratingFields, [field]: false };
      }
    },

    // ===== 批量生成 =====
    async batchGenerate() {
      if (!this.config.class_id) {
        this.$message.warning('请选择班级');
        return;
      }
      // 生成前提交所有未失焦的结构化字段草稿，确保用户手改内容进入 payload
      this.commitAllJsonDrafts();

      // 课程库模式内容来自所选课程，无需课程描述；仅「手动填写」模式要求描述。
      if (this.dataSourceMode !== 'course' && this.isNoCode && !this.config.course_description) {
        this.$message.warning('纯图文模式请填写"课程描述"，AI 将基于此生成报告');
        return;
      }

      // 构建用户已填写的内容（AI 以用户为准，不再生成这些字段）
      const existingContent = {};
      if (this.sharedContent.knowledge_points && this.sharedContent.knowledge_points.length > 0) {
        existingContent.knowledge_points = this.sharedContent.knowledge_points;
      }
      if (this.sharedContent.content_items && this.sharedContent.content_items.length > 0) {
        existingContent.content_items = this.sharedContent.content_items;
      }
      if (this.sharedContent.ability_improvement && this.sharedContent.ability_improvement.trim()) {
        existingContent.ability_improvement = this.sharedContent.ability_improvement;
      }
      if (this.sharedContent.homework) {
        const hw = this.sharedContent.homework;
        if (hw.goal || (hw.questions && hw.questions.length > 0)) {
          existingContent.homework = hw;
        }
      }
      if (this.sharedContent.vocabulary && this.sharedContent.vocabulary.word) {
        existingContent.vocabulary = this.sharedContent.vocabulary;
      }
      if (this.sharedContent.generated_fields && Object.keys(this.sharedContent.generated_fields).length > 0) {
        existingContent.generated_fields = this.sharedContent.generated_fields;
      }

      const payload = {
        class_id: this.config.class_id,
        course_date: this.config.course_date,
        course_topic: this.config.course_topic,
        course_description: this.config.course_description,
        is_no_code: this.isNoCode,
        project_folder: this.isNoCode ? '' : this.config.project_folder,
        teacher_observation: this.config.teacher_observation || '',
        observations: this.observations,
        excluded_student_ids: this.excludedStudentIds,
        create_vocabulary: this.createVocabulary,
        homework_type: this.config.homework_type || 'auto',  // PR1
        course_stage: this.config.course_stage || 'auto',
        template_id: this.config.template_id,
        output_dir: this.config.output_dir || null,
        auto_export: false,
        screenshot_paths: this.config.screenshot_paths,
        run_screenshots: this.config.run_screenshots,
        code_screenshots: this.config.code_screenshots,
        homework_screenshots: this.config.homework_screenshots,
        existing_content: Object.keys(existingContent).length > 0 ? existingContent : null,
        // P3: 课程库来源（后端据此兜底知识点与默认图）
        course_lesson_id: this.dataSourceMode === 'course' ? this.courseLessonId : null,
        works_image: this.dataSourceMode === 'course' && this.selectedCourseLesson
          ? (this.selectedCourseLesson.default_showcase_image || null) : null,
        process_image: this.dataSourceMode === 'course' && this.selectedCourseLesson
          ? (this.selectedCourseLesson.default_process_image || null) : null,
        // 第2步录入的五维评分：仅勾选学生，未改动的维度补默认 3 分
        scores: this._buildScoresPayload(),
      };

      // 记录本次使用的模板到「最近使用」
      this._recordRecentTemplate(this.config.template_id);

      this.batchRunning = true;
      this.batchProgress = 1;
      this.batchProgressText = '正在启动生成任务…';
      this.batchResults = [];
      this.batchCancelling = false;
      this._batchStartAt = Date.now();
      this.batchElapsed = 0;
      this._requestNotifyPermission();

      try {
        // 启动后台任务（真实阶段进度，可取消）
        const started = await API.reports.batchGenerateAsync(payload);
        this.batchTaskId = started.task_id;
        this._saveActiveTask({
          task_id: started.task_id,
          class_id: this.config.class_id,
          course_topic: this.config.course_topic,
          started_at: this._batchStartAt,
        });
        this.batchProgressText = started.students_total
          ? `已排队，共 ${started.students_total} 名学生…` : '已排队…';

        // 轮询真实进度，直到任务结束（传入固定 id，避免被状态清空影响）
        const result = await this._pollBatchTask(started.task_id);
        if (!result) return; // 已取消 / 已中断

        await this._applyBatchResult(result);
        this._clearActiveTask();
        const okCount = (result.success || 0);
        const failCount = (result.failed || 0);
        this._notifyGenerationDone(
          `${this.config.course_topic || '课程'}：${okCount} 份成功${failCount ? `，${failCount} 份失败` : ''}`
        );
      } catch (e) {
        this.batchProgress = 0;
        this.batchProgressText = '';
        this.$message.error('批量生成失败: ' + e.message);
      } finally {
        this.batchRunning = false;
        this._stopBatchPolling();
        // 失败也清理持久化记录（成功在上面已清；取消走 _pollBatchTask 分支后到此）
        if (this._loadActiveTask() && this._loadActiveTask().task_id === this.batchTaskId) {
          this._clearActiveTask();
        }
      }
    },

    /**
     * 轮询后台任务进度，返回最终结果；取消/任务失效返回 null。
     * taskId 在启动时捕获为固定值，避免生成过程中 this.batchTaskId 被清空/改写导致查错任务。
     */
    _pollBatchTask(taskId) {
      const targetId = taskId || this.batchTaskId;
      // 每轮轮询分配独立序号：切班级/换模板/重新生成会让旧轮询静默退出，
      // 避免旧轮询覆盖新进度、重复弹窗，或拿失效 id 查询触发 404。
      const seq = (this._batchPollSeq || 0) + 1;
      this._batchPollSeq = seq;
      return new Promise((resolve, reject) => {
        const isStale = () => seq !== this._batchPollSeq;
        const tick = async () => {
          if (isStale()) return;  // 已被新轮询取代，静默停止
          try {
            // 更新已用时间
            if (this._batchStartAt) {
              this.batchElapsed = Math.floor((Date.now() - this._batchStartAt) / 1000);
            }
            const s = await API.reports.batchTaskStatus(targetId);
            if (isStale()) return;  // await 期间被取代，丢弃这次结果
            this.batchProgress = s.percent || 0;
            this.batchProgressText = s.message || '正在生成...';

            if (s.status === 'done') {
              resolve(s.result || {});
              return;
            }
            if (s.status === 'cancelled') {
              this.$message.warning('已取消生成');
              this.batchProgress = 0;
              this.batchProgressText = '';
              resolve(null);
              return;
            }
            if (s.status === 'failed') {
              reject(new Error(s.error || '后台生成失败'));
              return;
            }
            // 仍在运行，继续轮询（1 秒一次）
            this._batchPollTimer = setTimeout(tick, 1000);
          } catch (e) {
            if (isStale()) return;
            // 任务已不存在/过期（多为服务重启或热重载导致内存任务丢失）：
            // 属于可预期的中断，清理失效记录并给出友好提示，不弹误导性的生成失败错误。
            if (e.status === 404 || /任务不存在或已过期/.test(e.message || '')) {
              this._clearActiveTask();
              this.batchProgress = 0;
              this.batchProgressText = '';
              this.$message.warning('生成任务已中断（服务可能重启），请重新生成');
              resolve(null);
              return;
            }
            reject(e);
          }
        };
        this._batchPollTimer = setTimeout(tick, 400);
      });
    },

    _stopBatchPolling() {
      // 递增序号，使所有在途轮询（含正在 await 的 tick）失效
      this._batchPollSeq = (this._batchPollSeq || 0) + 1;
      if (this._batchPollTimer) {
        clearTimeout(this._batchPollTimer);
        this._batchPollTimer = null;
      }
    },

    // ===== 后台任务持久化：离开页面后任务继续跑，回来可恢复并通知 =====
    _activeTaskKey() {
      return 'crg_active_generation_task';
    },

    _saveActiveTask(meta) {
      try {
        localStorage.setItem(this._activeTaskKey(), JSON.stringify(meta));
      } catch (_) { /* 隐私模式等禁用 localStorage 时静默失败 */ }
    },

    _loadActiveTask() {
      try {
        const raw = localStorage.getItem(this._activeTaskKey());
        return raw ? JSON.parse(raw) : null;
      } catch (_) { return null; }
    },

    _clearActiveTask() {
      try { localStorage.removeItem(this._activeTaskKey()); } catch (_) {}
    },

    /** 生成完成时尝试发浏览器通知（已授权才发，不阻塞主流程） */
    _notifyGenerationDone(message) {
      try {
        if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
        const n = new Notification('课程报告生成完成', { body: message, tag: 'crg-generation-done' });
        setTimeout(() => { try { n.close(); } catch (_) {} }, 8000);
      } catch (_) { /* 通知不可用时静默失败 */ }
    },

    /** 请求浏览器通知权限（在用户点击生成的交互中调用，忽略结果） */
    _requestNotifyPermission() {
      try {
        if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
          Notification.requestPermission();
        }
      } catch (_) {}
    },

    /**
     * 回到工作台时检查是否有离开期间启动的后台任务。
     * 任务在后端独立运行，关页面不影响；这里查询其状态并恢复结果。
     */
    async _resumeActiveTask() {
      if (this._resumingTask) return;
      const meta = this._loadActiveTask();
      if (!meta || !meta.task_id) return;
      this._resumingTask = true;
      try {
        // 跨班级：只恢复同班任务，避免把别的班结果串到当前班级
        if (meta.class_id && this.config.class_id && meta.class_id !== this.config.class_id) {
          this.$notify && this.$notify({
            title: '有未查看的生成任务',
            message: `班级 ${meta.course_topic || meta.class_id} 的报告已在后台生成，请切到该班级查看。`,
            type: 'info',
            duration: 8000,
          });
          return;
        }
        const s = await API.reports.batchTaskStatus(meta.task_id);
        if (s.status === 'running') {
          // 任务仍在后台运行：恢复进度轮询
          this.batchTaskId = meta.task_id;
          this.batchRunning = true;
          this._batchStartAt = meta.started_at || Date.now();
          this.batchProgressText = '后台生成中，已恢复进度…';
          this.$message.info('已恢复后台生成任务');
          const result = await this._pollBatchTask(meta.task_id);
          this.batchRunning = false;
          if (result) {
            await this._applyBatchResult(result);
            this.workflowStep = 3;
          }
        } else if (s.status === 'done') {
          await this._applyBatchResult(s.result || {});
          this.workflowStep = 3;
          this._clearActiveTask();
          this._notifyGenerationDone(`${meta.course_topic || '课程'} 的报告已在后台生成完成`);
        } else if (s.status === 'cancelled') {
          this._clearActiveTask();
          this.$message.info('后台生成任务已取消');
        } else if (s.status === 'failed') {
          this._clearActiveTask();
          this.$message.warning('后台生成任务失败：' + (s.error || '未知错误'));
        } else {
          // 404/已过期（如服务重启）：记录失效，清理
          this._clearActiveTask();
        }
      } catch (e) {
        // 任务查询失败（404 或服务重启），清理失效记录，不干扰当前工作台
        this._clearActiveTask();
      } finally {
        this._resumingTask = false;
      }
    },

    async cancelBatchGenerate() {
      if (!this.batchTaskId || this.batchCancelling) return;
      this.batchCancelling = true;
      try {
        await API.reports.batchTaskCancel(this.batchTaskId);
        this.batchProgressText = '正在取消，请稍候…';
      } catch (e) {
        this.$message.error('取消失败: ' + e.message);
        this.batchCancelling = false;
      }
    },

    /** 把后台任务结果应用到工作台（生成成功后的公共收尾逻辑） */
    async _applyBatchResult(result) {
      this.batchProgress = 100;
      this.batchProgressText = '完成';
      this.batchResults = result.results || [];
      this.initExportChecked();
      this.batchId = result.batch_id || null;
      this.classInfo = result.class_name || '';

      if (this.batchId) {
        await this.loadSharedFromBatch(this.batchId);
        // P3: 加载五维评分（维度 + 已有分数）
        await this.loadScores();
        this.markAutosaveSaved();
      }

      if (this.workflowStep === 2) this.workflowStep = 3;

      const success = result.success || 0;
      const total = result.total || 0;
      if (success === total) {
        this.$message.success(`🎉 全部 ${total} 份报告生成成功`);
      } else {
        this.$message.warning(`生成完成：${success} 成功，${(result.failed || 0)} 失败，可手动编辑评价`);
      }
    },

    /** 单个学生评价失败后重试（无需整批重来） */
    async retryEvaluation(r) {
      if (!this.batchId || this.retryingStudentId !== null) return;
      this.retryingStudentId = r.student_id;
      try {
        const res = await API.reports.retryEvaluation(this.batchId, r.student_id, {
          course_stage: this.config.course_stage || 'auto',
        });
        // 更新本地结果，清除错误标记
        const target = this.batchResults.find(x => x.student_id === r.student_id);
        if (target) {
          target.evaluation = res.evaluation || '';
          target.error = null;
        }
        this.$message.success(`已重新生成 ${res.student_name || r.student_name} 的评价`);
      } catch (e) {
        this.$message.error('重试失败: ' + e.message);
      } finally {
        this.retryingStudentId = null;
      }
    },

    // ===== 保存全部记录（批量更新 evaluations + 共享内容） =====
    async saveAllRecords(silent = false) {
      if (!this.batchId) {
        if (!silent) this.$message.warning('没有可保存的批量报告');
        return;
      }
      if (this.savingAll) return;
      this.savingAll = true;
      this.savingAllCount = 0;
      this.autosaveStatus = 'saving';
      try {
        // 构建 evaluations 字典 { student_id: { name, evaluation } }
        const evaluations = {};
        for (const r of this.batchResults) {
          evaluations[r.student_id] = {
            name: r.student_name,
            evaluation: r.evaluation || '',
          };
        }
        // 同时保存共享内容和截图
        const updateData = {
          evaluations,
          template_id: this.config.template_id,
          course_date: this.config.course_date,
          course_topic: this.config.course_topic,
          course_description: this.config.course_description,
          knowledge_points: this.sharedContent.knowledge_points,
          ability_improvement: this.sharedContent.ability_improvement,
          content_items: this.sharedContent.content_items,
          homework: this.sharedContent.homework,
          vocabulary: this.sharedContent.vocabulary,
          generated_fields: this.sharedContent.generated_fields,
          teacher_observation: this.config.teacher_observation,
          run_screenshots: this.config.run_screenshots,
          code_screenshots: this.config.code_screenshots,
          homework_screenshots: this.config.homework_screenshots,
          screenshot_paths: this.config.screenshot_paths,
        };
        await API.batchReports.update(this.batchId, updateData);
        this.savingAllCount = this.batchResults.length;
        this.markAutosaveSaved();
        if (!silent) this.$message.success('已保存全部内容（含共享信息）');
      } catch (e) {
        this.autosaveStatus = 'error';
        if (!silent) this.$message.error('保存失败: ' + e.message);
      } finally {
        this.savingAll = false;
      }
    },

    /** 加载课程阶段及判断来源，供课程名旁芯片显示（并发用序号防抖） */
    async loadCourseStage() {
      if (!this.config.class_id) { this.courseStageInfo = null; return; }
      const seq = ++this._stageLoadSeq;
      try {
        const info = await API.reports.courseStage(
          this.config.class_id,
          this.isNoCode ? '' : (this.config.project_folder || ''),
          this.config.course_stage || 'auto',
        );
        if (seq !== this._stageLoadSeq) return; // 已有更新的请求，丢弃旧结果
        this.courseStageInfo = info;
      } catch (_) {
        if (seq === this._stageLoadSeq) this.courseStageInfo = null;
      }
    },

    /** 手动切换课程阶段：立即刷新芯片并标记自动保存 */
    onCourseStageChanged() {
      this.stagePopoverVisible = false;
      this.markAutosaveDirty();
      this.loadCourseStage();
    },

    // ===== 导出前自动保存共享内容 =====
    /** 结构化字段改为即时写入 derived fields，无需再提交草稿；保留以兼容调用点 */
    commitAllJsonDrafts() {
      // no-op：vocabulary/homework/table 现由 @input 直接写入 generated_fields
    },

    async autoSaveShared() {
      // 先确保 Vue 的 v-model 更新已处理完毕
      await this.$nextTick();
      this.commitAllJsonDrafts();
      if (!this.batchId) return;
      const hwGoal = this.sharedContent.homework?.goal || '(empty)';
      console.log('[autoSaveShared] 准备保存 homework.goal =', hwGoal);
      try {
        await API.batchReports.update(this.batchId, {
          template_id: this.config.template_id,
          course_date: this.config.course_date,
          course_topic: this.config.course_topic,
          course_description: this.config.course_description,
          knowledge_points: this.sharedContent.knowledge_points,
          ability_improvement: this.sharedContent.ability_improvement,
          content_items: this.sharedContent.content_items,
          homework: this.sharedContent.homework,
          vocabulary: this.sharedContent.vocabulary,
          generated_fields: this.sharedContent.generated_fields,
          teacher_observation: this.config.teacher_observation,
          run_screenshots: this.config.run_screenshots,
          code_screenshots: this.config.code_screenshots,
          homework_screenshots: this.config.homework_screenshots,
          screenshot_paths: this.config.screenshot_paths,
        });
        console.log('[autoSaveShared] 保存成功 homework.goal =', hwGoal);
      } catch (e) {
        console.warn('自动保存共享内容失败:', e);
      }
    },

    // ===== PR3 / P3: 学生图片（展示图 works / 过程图 process） =====
    async handleShowcaseUpload(opts, row, kind = 'works') {
      if (!this.batchId || !row) return;
      const file = opts.file;
      if (!file) return;

      const sid = row.student_id;
      this.uploadingShowcase = { ...this.uploadingShowcase, [sid]: true };
      try {
        // 1) 上传文件（kind 决定存 showcase/ 还是 assets/process/）
        const fd = new FormData();
        fd.append('file', file);
        const upResp = await fetch(
          API.baseURL + `/api/assets/showcase/upload?batch_id=${this.batchId}&student_id=${sid}&kind=${kind}`,
          { method: 'POST', body: fd }
        );
        if (!upResp.ok) {
          const t = await upResp.text();
          throw new Error('上传失败: ' + t);
        }
        const upData = await upResp.json();
        const path = upData.path;

        // 2) 写库
        await fetch(API.baseURL + `/api/batch-reports/${this.batchId}/showcase`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ student_id: sid, path, kind }),
        }).then(r => {
          if (!r.ok) throw new Error('保存失败');
          return r.json();
        });

        const label = kind === 'process' ? '过程图' : '展示图';
        if (kind === 'process') {
          this.processPhotos = { ...this.processPhotos, [sid]: path };
        } else {
          this.showcasePhotos = { ...this.showcasePhotos, [sid]: path };
        }
        this.$message.success(`${row.student_name} ${label}已上传`);
      } catch (e) {
        console.error('图片上传失败', e);
        this.$message.error(`图片上传失败: ${e.message || e}`);
      } finally {
        this.uploadingShowcase = { ...this.uploadingShowcase, [sid]: false };
      }
    },

    async handleShowcaseDelete(row, kind = 'works') {
      if (!this.batchId || !row) return;
      const sid = row.student_id;
      try {
        await fetch(
          API.baseURL + `/api/batch-reports/${this.batchId}/showcase/${sid}?kind=${kind}`,
          { method: 'DELETE' }
        );
        if (kind === 'process') {
          const newPhotos = { ...this.processPhotos };
          delete newPhotos[sid];
          this.processPhotos = newPhotos;
        } else {
          const newPhotos = { ...this.showcasePhotos };
          delete newPhotos[sid];
          this.showcasePhotos = newPhotos;
        }
        this.$message.success(`${row.student_name} 图片已删除`);
      } catch (e) {
        this.$message.error('删除失败: ' + e.message);
      }
    },

    // P3: 评分保存回调（更新本地 scoreMap）
    onScoreSaved(studentId, scores) {
      this.scoreMap = { ...this.scoreMap, [studentId]: scores };
    },
    // P3: 进入第 3 步后加载维度与已有评分
    /** 只加载评分维度（生成前第2步用） */
    async loadDimensions() {
      try {
        const dims = await API.dimensions.list();
        this.dimensions = dims.items || [];
      } catch (e) {
        console.warn('加载评分维度失败', e);
      }
    },

    /** 生成前学生评分变更：写入本地 scoreMap，随生成请求提交 */
    onScoreLocalChange(studentId, scores) {
      this.scoreMap = { ...this.scoreMap, [studentId]: scores };
    },

    /** 组装生成请求的评分：仅勾选学生，每个维度缺省 3 分 */
    _buildScoresPayload() {
      const out = {};
      const ids = this.selectedGenerateIds || [];
      for (const sid of ids) {
        const saved = this.scoreMap[sid] || {};
        const dimMap = {};
        for (const d of this.dimensions) {
          dimMap[d.id] = saved[d.id] != null ? saved[d.id] : 3;
        }
        if (Object.keys(dimMap).length) out[sid] = dimMap;
      }
      return out;
    },

    async loadScores() {
      if (!this.batchId) return;
      try {
        const [dims, data] = await Promise.all([
          API.dimensions.list(),
          API.scores.get(this.batchId),
        ]);
        this.dimensions = dims.items || [];
        this.scoreMap = data.scores || {};
      } catch (e) {
        console.warn('加载评分失败', e);
      }
    },

    // ===== P4: 导出审查 =====
    onExportDateChanged() {
      this.exportCheckResult = null;
    },

    async runExportCheck() {
      if (!this.batchId) return;
      if (!this.exportFormats.length) {
        this.$message.warning('请先勾选至少一种导出格式');
        return;
      }
      this.checking = true;
      try {
        const result = await API.batchReports.checkExport(this.batchId, {
          student_ids: this.selectedExportIds,
          course_date: this.exportDate || this.config.course_date || '',
          formats: this.exportFormats,
        });
        this.exportCheckResult = result;
      } catch (e) {
        this.$message.error('导出前检查失败: ' + e.message);
      } finally {
        this.checking = false;
      }
    },

    _exportPayload(studentIds) {
      return {
        student_ids: studentIds,
        formats: this.exportFormats,
        course_date: this.exportDate || this.config.course_date || '',
        template_id: this.config.template_id,
        output_dir: this.config.output_dir,
        screenshot_paths: this.config.screenshot_paths,
        run_screenshots: this.config.run_screenshots,
        code_screenshots: this.config.code_screenshots,
        homework_screenshots: this.config.homework_screenshots,
      };
    },

    // ===== 导出单个学生（走统一导出接口，遵循格式/预设/日期/审查设置） =====
    async exportSingleReport(row) {
      if (!this.batchId) return;
      await this.autoSaveShared();
      if (!this.exportFormats.length) {
        this.$message.warning('请先在导出设置中勾选至少一种导出格式');
        return;
      }
      // 单份导出也需要日期；未登记时用批次已有日期兜底
      const date = this.exportDate || this.config.course_date || '';
      if (!date) {
        this.$message.warning('请先登记上课日期（导出设置第 4 步）');
        return;
      }
      try {
        const result = await API.batchReports.exportSelected(
          this.batchId,
          this._exportPayload([row.student_id]),
        );
        if (result.blocked) {
          const issue = (result.issues || [])[0];
          this.$message.error(
            '导出被拦截：' + (issue ? issue.message : '请先补齐图片与日期')
          );
          this.exportCheckResult = { ok: false, issues: result.issues || [] };
          return;
        }
        const parts = [];
        if (result.success > 0) {
          const out = (result.results || [])[0] || {};
          if (out.pdf_path) parts.push('PDF');
          if (out.docx_path) parts.push('Word');
          if (out.jpg_path) parts.push('长图');
          this.$message.success(
            row.student_name + ' 报告已导出' + (parts.length ? '（' + parts.join(' + ') + '）' : '')
          );
        } else {
          const err = (result.errors || [])[0];
          this.$message.error(row.student_name + ' 导出失败：' + (err ? err.error : '未知错误'));
        }
      } catch (e) {
        console.error('导出失败:', row.student_name, e);
        this.$message.error(row.student_name + ' 导出失败：' + e.message);
      }
    },

    /**
     * 构建批量报告预览/导出时的 overrides。
     * 把当前 config + sharedContent 全部传给后端，临时覆盖 DB 字段。
     */
    _buildBatchPreviewOverrides() {
      return {
        course_date: this.config.course_date,
        course_topic: this.config.course_topic,
        course_description: this.config.course_description,
        teacher_observation: this.config.teacher_observation,
        knowledge_points: this.sharedContent.knowledge_points,
        ability_improvement: this.sharedContent.ability_improvement,
        content_items: this.sharedContent.content_items,
        homework: this.sharedContent.homework,
        vocabulary: this.sharedContent.vocabulary,
        generated_fields: this.sharedContent.generated_fields,
      };
    },

    // ===== 预览 =====
    async previewReport(row) {
      if (!this.batchId) return;
      const beforeGoal = this.sharedContent.homework?.goal || '(empty)';
      console.log('[previewReport] 保存前 sharedContent.homework.goal =', beforeGoal);
      await this.autoSaveShared();
      const afterGoal = this.sharedContent.homework?.goal || '(empty)';
      console.log('[previewReport] 保存后 sharedContent.homework.goal =', afterGoal);
      this.showPreviewDialog = true;
      this.previewHtml = '';
      this.previewError = '';
      this.previewLoading = true;
      try {
        console.log('[previewReport] 开始调用预览 API, batchId=%s studentId=%s', this.batchId, row.student_id);
        // 把当前 config + sharedContent 作为 overrides 传过去，确保预览即时生效
        const overrides = this._buildBatchPreviewOverrides();
        const html = await API.batchReports.preview(
          this.batchId, row.student_id, this.config.template_id,
          this.config.screenshot_paths, this.config.code_screenshots,
          this.config.homework_screenshots, this.config.run_screenshots,
          overrides, null,
          this.exportDate || this.config.course_date,
        );
        this.previewHtml = html;
      } catch (e) {
        this.previewError = '预览生成失败: ' + e.message;
      } finally {
        this.previewLoading = false;
      }
    },

    async exportReports() {
      const rows = this.exportableResults;
      const ids = rows.map(r => r.student_id);
      if (ids.length === 0 || !this.batchId) {
        this.$message.warning('没有可导出的学生');
        return;
      }
      if (!this.exportDate) this.exportDate = this.config.course_date || '';
      if (!this.exportDate) {
        this.$message.warning('请先在第 2 步填写课程日期');
        return;
      }
      if (!this.exportFormats.length) {
        this.$message.warning('请至少勾选一种导出格式');
        return;
      }
      await this.autoSaveShared();
      this.exporting = true;
      this.exportProgress = 0;
      this.exportProgressText = '导出前审查...';

      // 后端统一审查（防止绕过前端检查）
      let check = null;
      try {
        check = await API.batchReports.checkExport(this.batchId, {
          student_ids: ids,
          course_date: this.exportDate,
          formats: this.exportFormats,
        });
      } catch (e) {
        console.warn('导出前审查请求失败:', e);
      }
      if (check && !check.ok) {
        this.exportCheckResult = check;
        this.exporting = false;
        this.$message.error('导出被拦截：请先补齐图片与日期');
        return;
      }

      const total = ids.length;
      let done = 0;
      let okCount = 0;
      let pdfOk = 0;
      let wordOk = 0;
      let longOk = 0;
      let failed = 0;
      let blocked = false;

      for (const sid of ids) {
        const r = rows.find(x => x.student_id === sid);
        const name = r ? r.student_name : String(sid);
        this.exportProgressText = `正在导出 ${name}（${done + 1}/${total}）...`;
        try {
          const result = await API.batchReports.exportSelected(
            this.batchId, this._exportPayload([sid])
          );
          if (result.blocked) {
            blocked = true;
            this.exportCheckResult = { ok: false, issues: result.issues || [] };
          } else if (result.success > 0) {
            okCount++;
            const out = result.results[0] || {};
            if (out.pdf_path) pdfOk++;
            if (out.docx_path) wordOk++;
            if (out.jpg_path) longOk++;
          } else {
            failed++;
          }
        } catch (e) {
          failed++;
          console.error('导出失败:', name, e);
        }
        done++;
        this.exportProgress = Math.round((done / total) * 100);
      }
      this.exporting = false;
      if (blocked) {
        this.$message.error('导出被拦截：请先补齐图片与日期');
      } else if (failed === 0) {
        this.exportProgress = 100;
        this.exportProgressText = '导出完成，即将返回班级列表...';
        const parts = [];
        if (this.exportFormats.includes('pdf')) parts.push(`PDF ${pdfOk} 份`);
        if (this.exportFormats.includes('word')) parts.push(`Word ${wordOk} 份`);
        if (this.exportFormats.includes('long')) parts.push(`长图 ${longOk} 份`);
        this.$message.success(`已完成 ${okCount} 份报告导出（${parts.join('、')}）`);
        await new Promise(resolve => setTimeout(resolve, 900));
        this.backToClassList();
      } else {
        this.$message.warning(
          `导出完成：成功 ${okCount} 份，失败 ${failed} 项；请检查后重试`
        );
      }
    },

    // ===== 按勾选导出：勾选状态管理 =====
    /** 批量结果生成/加载后初始化勾选（默认全选） */
    initExportChecked() {
      const checked = {};
      for (const r of this.batchResults) {
        checked[r.student_id] = !r.error;
      }
      this.exportChecked = checked;
      this.syncExportHeaderState();
    },
    onExportCheckChange() {
      this.syncExportHeaderState();
    },
    onSelectAllExport(val) {
      for (const r of this.batchResults) {
        if (!r.error) this.exportChecked[r.student_id] = val;
      }
      this.exportIndeterminate = false;
    },
    syncExportHeaderState() {
      const selectable = this.batchResults.filter(r => !r.error);
      const checkedCount = selectable.filter(r => this.exportChecked[r.student_id]).length;
      this.selectAllExport = selectable.length > 0 && checkedCount === selectable.length;
      this.exportIndeterminate = checkedCount > 0 && checkedCount < selectable.length;
    },

    // ===== 从批量报告加载共享内容 =====
    async loadSharedFromBatch(batchId) {
      if (!batchId) return;
      try {
        const batch = await API.batchReports.get(batchId);
        if (!batch) return;
        if (batch.knowledge_points && this.sharedContent.knowledge_points.length === 0) {
          this.sharedContent.knowledge_points = batch.knowledge_points;
        }
        if (batch.ability_improvement && !this.sharedContent.ability_improvement.trim()) {
          this.sharedContent.ability_improvement = batch.ability_improvement;
        }
        if (batch.content_items && this.sharedContent.content_items.length === 0) {
          this.sharedContent.content_items = batch.content_items;
        }
        if (batch.vocabulary && !this.sharedContent.vocabulary.word) {
          this.sharedContent.vocabulary = batch.vocabulary;
        }
        if (batch.homework) {
          const curHw = this.sharedContent.homework;
          if (!curHw.goal && (!curHw.questions || curHw.questions.length === 0)) {
            this.sharedContent.homework = batch.homework;
          }
        }
        if (batch.generated_fields && Object.keys(batch.generated_fields).length) {
          this.sharedContent.generated_fields = batch.generated_fields;
          this.generatedJsonDrafts = {};  // 丢弃旧草稿，避免显示上一个草稿的编辑文本
        }
        if (batch.works_image || batch.process_image) {
          this.batchDefaultImages = {
            works: batch.works_image || '',
            process: batch.process_image || '',
          };
        }
        // 恢复之前保存的 evaluations 到 batchResults
        if (batch.evaluations && this.batchResults.length > 0) {
          for (const r of this.batchResults) {
            const saved = batch.evaluations[String(r.student_id)];
            if (saved && saved.evaluation) {
              r.evaluation = saved.evaluation;
            }
          }
        }
      } catch (e) {
        console.error('加载批量报告共享内容失败:', e);
      }
    },

    // ===== 从草稿管理加载已有批量报告 =====
    async loadExistingBatch(batchId) {
      try {
        const batch = await API.batchReports.get(batchId);
        if (!batch) {
          this.$message.error('批量报告不存在');
          return;
        }
        // 设置班级和基本信息
        this.config.class_id = batch.class_id;
        this.config.course_date = batch.course_date || '';
        this.config.course_topic = batch.course_topic || '';
        this.config.course_description = batch.course_description || '';
        this.config.project_folder = batch.project_folder || '';
        this.isNoCode = !batch.project_folder && !!batch.course_description;
        const hasBranchSource = !!(batch.ai_meta && (
          batch.ai_meta.source_branch
          || (batch.ai_meta.code_analysis && batch.ai_meta.code_analysis.source_branch)
        ));
        this.dataSourceMode = hasBranchSource ? 'git' : (this.isNoCode ? 'text' : 'manual');
        if (!this.isModeEnabled(this.dataSourceMode)) this.dataSourceMode = 'manual';
        this.courseDateManuallyEdited = true;
        this.courseAutoIdentified = !!String(this.config.course_topic || '').trim();
        this.config.template_id = batch.template_id || 'minimal';
        this.config.teacher_observation = batch.teacher_observation || '';
        this.batchId = batch.id;

        // 恢复截图
        if (batch.run_screenshots) this.config.run_screenshots = batch.run_screenshots;
        if (batch.code_screenshots) this.config.code_screenshots = batch.code_screenshots;
        if (batch.homework_screenshots) this.config.homework_screenshots = batch.homework_screenshots;
        if (batch.screenshot_paths) this.config.screenshot_paths = batch.screenshot_paths;

        // 加载班级和学生
        await this.loadFirstStudentId(batch.class_id);

        // 恢复共享内容
        if (batch.knowledge_points) this.sharedContent.knowledge_points = batch.knowledge_points;
        if (batch.ability_improvement) this.sharedContent.ability_improvement = batch.ability_improvement;
        if (batch.content_items) this.sharedContent.content_items = batch.content_items;
        if (batch.vocabulary) {
          if (batch.vocabulary.word) this.sharedContent.vocabulary.word = batch.vocabulary.word;
          if (batch.vocabulary.phonetic) this.sharedContent.vocabulary.phonetic = batch.vocabulary.phonetic;
          if (batch.vocabulary.meaning) this.sharedContent.vocabulary.meaning = batch.vocabulary.meaning;
          if (batch.vocabulary.example) this.sharedContent.vocabulary.example = batch.vocabulary.example;
        }
        if (batch.homework) this.sharedContent.homework = batch.homework;
        if (batch.generated_fields && Object.keys(batch.generated_fields).length) {
          this.sharedContent.generated_fields = batch.generated_fields;
          this.generatedJsonDrafts = {};  // 丢弃旧草稿，避免显示上一个草稿的编辑文本
        }
        this.batchDefaultImages = {
          works: batch.works_image || '',
          process: batch.process_image || '',
        };
        this.loadTemplateItems(this.config.template_id);

        // 从 evaluations 恢复 batchResults：只恢复当时真正生成过的学生，
        // 避免把后来新增或未勾选的学生当成已生成报告误导出。
        let evaluationMap = batch.evaluations || {};
        if (typeof evaluationMap === 'string') {
          try { evaluationMap = JSON.parse(evaluationMap); } catch (_) { evaluationMap = {}; }
        }
        const generatedIds = Object.keys(evaluationMap)
          .map(k => Number(k))
          .filter(n => Number.isFinite(n));
        const generatedSet = new Set(generatedIds);
        this.batchResults = this.studentList
          .filter(s => generatedSet.has(s.id))
          .map(s => {
            const saved = evaluationMap[String(s.id)] || {};
            return {
              student_id: s.id,
              student_name: s.name,
              evaluation: (saved.evaluation || ''),
              error: null,
            };
          });
        const generateChecked = {};
        for (const s of this.studentList) generateChecked[s.id] = generatedSet.has(s.id);
        this.generateChecked = generateChecked;
        this.initExportChecked();
        this.workflowStep = this.batchResults.length > 0 ? 3 : 2;

        // PR3: 恢复每学生展示图
        if (batch.student_showcase_photos && typeof batch.student_showcase_photos === 'object') {
          this.showcasePhotos = { ...batch.student_showcase_photos };
        }
        // P3: 恢复每学生过程图
        if (batch.student_process_images && typeof batch.student_process_images === 'object') {
          this.processPhotos = { ...batch.student_process_images };
        }

        this.markAutosaveSaved();
        this.$message.success('已加载批量报告');
      } catch (e) {
        this.$message.error('加载批量报告失败: ' + e.message);
      }
    },
  },
};
