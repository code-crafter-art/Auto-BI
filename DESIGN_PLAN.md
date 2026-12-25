# Auto-BI 前端样板改造方案（首页 + 工作台）

## 目标
消除"AI 生成"视觉感（紫色光晕、玻璃拟态大彩影、emoji 图标、装饰动画、font-black 滥用），
统一为"墨蓝 + 中性灰"的专业 BI 工具调性（参考 Linear / Stripe / Vercel）。
本次只做**样板**：首页 + 工作台及其渲染链上的核心组件。确认风格后再推广到 admin/pet/其余页面。

## 设计 Token（统一基准）

### 配色映射（旧 → 新）
| 用途 | 旧值 | 新值 | Tailwind |
|---|---|---|---|
| 主色 | `#7c3aed` 紫 | `#2563EB` | blue-600 |
| 主色深(hover/文字) | `#6d28d9` | `#1D4ED8` | blue-700 |
| 主色浅底 | `#ede9fe` | `#EFF6FF` | blue-50 |
| 主色弱文字 | `#c4b5fd` | `#60A5FA` | blue-400 |
| 光晕/渐变 | `#a78bfa` + radial | **删除**，改纯色 | — |
| 画布背景 | `#f1f3f6` / `#0b1020` | `#F8FAFC` 浅色为主 | slate-50 |
| 卡片表面 | `#111827`(深) / white | `#FFFFFF` | white |
| 边框 | `#e2e6ed` | `#E2E8F0` | slate-200 |
| 边框浅 | `#eef0f4` | `#F1F5F9` | slate-100 |
| 正文 | `#1e2330` | `#0F172A` | slate-900 |
| 次要文字 | `#5b6478` | `#64748B` | slate-500 |
| 弱文字 | `#919bac` | `#94A3B8` | slate-400 |
| 成功/在线 | emerald-300/400(发光) | `#16A34A` 克制点缀 | green-600 |

**关键决策**：首页深紫光晕首屏（InitializingScreen / LandingPage）改为**浅色**，去掉所有 radial-gradient 光晕和网格背景，改纯色 `#F8FAFC` / 极淡噪点。

### 字阶收敛
- `font-black`（极粗，满屏滥用）→ `font-semibold`（标题）/ `font-medium`（正文）。仅品牌名/大标题保留 `font-bold`。
- `tracking-[-0.03em]` 极紧字距 → 删除或 `tracking-tight`。
- 层级靠**字号 + 颜色**，不靠极粗字重。

### 圆角收敛
- `rounded-[2rem]` / `[1.5rem]` / `[2.25rem]` / `rounded-3xl`（满屏大圆角）→ 大容器 `rounded-2xl`(16px)，卡片/按钮 `rounded-xl`(12px) 或 `rounded-lg`。
- 胶囊 `rounded-full` 仅保留给标签/小徽章/头像。

### 阴影 / 边框收敛
- 超大彩色投影 `shadow-[0_34px_100px_rgba(0,0,0,0.42)]`、`shadow-[0_18px_45px_rgba(124,58,237,0.36)]` → `shadow-sm`（默认）/ `shadow-md`（hover）。
- 玻璃拟态 `ring-1 ring-white/8` + `bg-white/[0.06]` → 实色 `border border-slate-200` + `bg-white`。
- `backdrop-blur-lg` 玻璃头 → 实色白底 `bg-white`。

### 动画收敛
- 删除装饰性：`animate-pulse-dot`（绿点呼吸）、`animate-border-glow`（边框发光）、`animate-progress`（假进度条装饰）、`animate-rotate-dash`。
- 保留功能性：`animate-fade-in` / `animate-fade-in-up`（入场，缩短到 0.2s）、spinner 加载。
- globals.css 里同步删除对应 keyframes 或保留但不在样板使用。

### emoji → lucide 线性图标
| emoji | lucide 图标 |
|---|---|
| 🤖 | `Bot` |
| 📊 | `BarChart3` |
| ⚡ | `Zap` |
| 🎉 | `PartyPopper`（或直接删除，看语境） |
| ✅ | `CheckCircle2` |
| 🔍 | `Search` |
| 📋 | `ListChecks` / `ClipboardList` |
| 📝 | `FileText` |
| 🐾 | `PawPrint`（首页"我的宠物"按钮） |

## 改造范围

### 样板范围（本次改）
1. `src/app/globals.css` — 加 `@theme` token 块、收敛动画、滚动条配色匹配新调性。
2. `src/app/page.tsx`（500 行）— 三部分全改：InitializingScreen 浅色化、WorkspacePicker 浅色卡片收敛、LandingPage 去深紫光晕改浅色 + 简化右侧假 mockup（mac 三色点 + 假播放器 + 假终端 → 精简为真实功能预览或极简示意）。
3. `src/app/workspace/page.tsx`（1107 行）— 三栏配色统一蓝系、收敛圆角/阴影/字重、`⚡` 等内联 emoji 换 lucide。
4. `src/components/omni/PipelinePanel.tsx`（982 行）— emoji 全换 lucide、紫系→蓝系、收敛。
5. `src/components/omni/WorkspacePanel.tsx`（528 行）— 配色统一、收敛。
6. `src/components/omni/InspectorPanel.tsx`（514 行）— 配色统一、收敛。
7. `src/components/omni/GeneratedResultsPanel.tsx`（132 行）— 配色统一、收敛。
8. `src/components/omni/MultiAgentTimeline.tsx`（206 行）— emoji 换图标、配色统一。

### 不在样板范围（保持原样，推广阶段再做）
- `src/app/admin/*`、`src/app/pet/*`、`src/components/fun/*`、`src/components/pet/*`
- `src/components/layout/Header.tsx`、`src/components/layout/Sidebar.tsx`（注：这两个组件本身风格就不一致——Header 紫白玻璃、Sidebar 深蓝灰渐变，且当前未被 workspace/page.tsx 渲染链使用；推广阶段统一）
- `src/components/chat/*`（若 PipelinePanel 内部引用，仅顺带收敛配色，不重写功能）

### 不动的东西
- 所有业务逻辑、状态管理、数据流、交互行为。
- 组件结构与布局（三栏拖拽、移动端适配保持不变）。
- 后端、API、Auth。

## 实施步骤
1. **globals.css**：用 Tailwind v4 `@theme` 定义语义 token（brand/canvas/surface/border/ink/positive），收敛动画 keyframes，滚动条配色。
2. **page.tsx**：重写三部分视觉层。InitializingScreen 去深底改浅色卡片；WorkspacePicker 紫系→蓝系、收敛；LandingPage 去光晕改浅色 hero、简化假 mockup、🐾→PawPrint。
3. **workspace/page.tsx**：紫系 hex→蓝系 hex（按上下文精确替换，不盲目全局替换以免误伤）、收敛圆角/阴影/字重、⚡→Zap。
4. **PipelinePanel.tsx**：emoji→lucide（import 对应图标）、紫系→蓝系、收敛。
5. **WorkspacePanel / InspectorPanel / GeneratedResultsPanel / MultiAgentTimeline**：配色统一、emoji→图标、收敛。
6. **自检**：启动前端 dev，访问 `/` 和 `/workspace`，确认无运行时报错、视觉统一、无残留紫色/emoji/超大阴影。

## 风险与注意
- **Tailwind v4 `@theme` 语法**：须正确写 `@theme { --color-brand: #2563EB; ... }` 才会生成 `bg-brand` 等 utility。先小步验证。
- **硬编码 hex 替换**：`#111827` 既曾用于深色首屏底也用于文字，须按上下文替换，不能盲目全局替换。用 Edit 精确按段替换。
- **前端进程当前未运行**（仅 LunaTV 在 5125），改代码无需停进程；验证时启动 dev 即可。
- **资源受限（4c/4GB）**：dev 模式比 build 轻，验证用 `dev`；避免同时跑 build。
- **包管理器**：实现时确认 lock 文件（pnpm-lock / package-lock）后用对应命令启动。
- 仅改 className / 图标 / CSS，不改逻辑，回归风险低。

## 验证方式
- `cd frontend && <pm> dev`，浏览器开 `/` 和 `/workspace`。
- 肉眼对比：紫色光晕消除、emoji 消失、圆角/阴影收敛、字重克制、蓝系统一。
- 控制台无报错；三栏拖拽、移动端布局、聊天/Agent 流程功能正常。
