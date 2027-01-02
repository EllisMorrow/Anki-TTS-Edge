# 更新日志 / Changelog

## v2.9.16 (2027-01-02)

### 🔊 在线语音依赖升级 / Online speech dependency update

- **edge-tts 升级至 7.4.3**：将 `edge-tts` 从 `7.3.1` 升级至 `7.4.3`（PR #18）。改善长中文/日文无空格文本的切分（改为按标点切分，减少句中停顿），修复提前退出 `stream()` 未立即关闭连接的问题，并使 `X-Timestamp` 请求头不再依赖系统区域设置；空白文本现明确抛出 `NoAudioReceived`。
  **Upgrade edge-tts to 7.4.3**: Upgraded `edge-tts` from `7.3.1` to `7.4.3` (PR #18). Improves splitting of long Chinese/Japanese text (splits after punctuation to avoid mid-sentence pauses), closes connections promptly when leaving `stream()` early, makes `X-Timestamp` locale-independent, and raises `NoAudioReceived` for blank text.
- **安全告警评估**：核查 Pillow `CVE-2026-137940`（`ImageMath` 溢出异常，当前上游尚无已发布修复版本）；本项目仅使用 `PIL.Image.open()` 加载本地固定托盘图标，未使用 `ImageMath` 或解析外部图片，因此不受影响。`Flet` / `flet-desktop` 保持 `0.28.3`，`Pillow` 保持 `13.0.0`，无用户数据格式迁移。
  **Security alert triage**: Reviewed Pillow `CVE-2026-137940` (`ImageMath` overflow exception; no patched release published yet). This app only uses `PIL.Image.open()` on the bundled static tray icon and does not use `ImageMath` or parse untrusted images, so it is unaffected. `Flet` / `flet-desktop` remain pinned to `0.28.3`, `Pillow` remains at `13.0.0`, and no user-data format migration is required.

## v2.9.15 (2026-12-03)

### ✨ 缩放细节与列表布局优化 / UI scaling & list layout polish

- **主页语音搜索框缩放修复**：搜索框前缀放大镜改用带缩放 `size` 的 `ft.Icon` 与等比 `prefix_icon_size_constraints`，并启用 `dense=True` 与紧凑内边距，修复低缩放下放大镜图标顶满边框的问题。
  **Home voice search scaling fix**: Switched the search field prefix icon to a scaled `ft.Icon` with proportional `prefix_icon_size_constraints`, `dense=True`, and compact padding so the icon no longer crowds the border at lower UI scales.
- **声音列表顶部大片留白修复**：移除为强行居中首尾项而追加的半视口上下 `padding`，保持常规列表边距；中间选中项仍居中定位，首尾选中项自然贴边且保持在可视区域内，消除超高窗口下的半屏空白。
  **Voice list blank-space fix**: Removed the half-viewport top/bottom padding used to force-center edge items; mid-list selections still center while first/last selections clamp naturally to the list edges and remain visible without huge gaps in tall windows.
- **设置页局部间距收紧**：为设置页单行数字输入框统一启用 `dense=True` 与紧凑内边距，微调历史缓存浮动标签字号，并局部收紧按钮内边距与分组间距（保留原生开关、滑块及全局图标按钮主题不变）。
  **Settings local spacing polish**: Enabled `dense=True` with compact padding on single-line numeric inputs, slightly increased the floating max-files label size for low-scale legibility, and tightened local button/group spacing while preserving native switches, sliders, and global icon-button themes.
- 更新列表居中滚动断言并新增 70% / 100% / 150% 三档缩放回归测试（合计 88 项单元测试）；框架、依赖版本及用户数据格式保持不变。
  Updated voice-scroll assertions and added a 70% / 100% / 150% scaling regression test (88 unit tests total); framework, dependency versions, and user-data formats remain unchanged.

## v2.9.14 (2026-12-03)

### ✨ 界面缩放、交互修复与体验优化 / UI scaling, interaction fixes & UX improvements

- **界面缩放补齐**：补全下拉菜单展开项、提示文字、滑块数值气泡、Tooltip、确认弹窗、滚动条、分割线、按钮高度以及划词悬浮球（Tkinter 独立进程）的 `ui_scale_percent` 缩放支持，并移除主页滑块上覆盖全局缩放主题的局部主题设置。
  **UI scaling coverage**: Extended `ui_scale_percent` scaling to dropdown menu options, hint/suffix/label text, slider value indicators, tooltips, confirmation dialogs, scrollbars, dividers, button heights, and the standalone Tkinter selection satellite, and removed the local slider theme wrapper on the Home view that overrode page-level scaling.
- **通知、深色模式与多语言修复**：改用 Flet 0.28.3 的 `page.open(ft.SnackBar(...))` 修复全局提示不显示的问题；修复深色模式下状态栏浅色背景与朗读高亮对比度不足及切主题后列表行背景残留；补齐 45+ 条中英文词条，`HistoryView` 切语言后同步重绘已渲染记录。
  **Notifications, dark mode & i18n fixes**: Switched `show_message()` to Flet 0.28.3's `page.open(ft.SnackBar(...))`; improved dark-mode status bar and word-highlight contrast plus live voice-row re-theming on theme switch; added 45+ bilingual translation keys and refreshed rendered history rows on language switch.
- **主页、历史与剪贴板交互修复**：修复历史试听覆盖主页草稿的问题（新增「载入到主页」与「复制音频」按钮）；删除无关历史记录不再打断当前音频播放；剪贴板自动生成遇并发占用时改为明确提示未处理；修复单语音模式点击另一列已选语音无法切换活动列、离线模式收起文本框复活在线筛选行以及矮窗口展开滚动冲突。
  **Home, history & clipboard interaction fixes**: Preserved Home drafts during history preview (adding dedicated Load-to-Home and Copy-Audio buttons); deleting unrelated history entries no longer interrupts current playback; clipboard auto-generation now notifies when skipped due to an active generation; fixed single-voice slot switching on already-selected voices, offline collapse reviving online filters, and compact-height expand/scroll conflicts.
- **悬浮球多屏定位与定时器修复**：跟踪并取消悬浮球旧定时器，防止迟到回调误隐藏新弹出的悬浮球；增加 Windows 虚拟多屏边界裁剪，并使用 Tk `+X+Y` 左上角锚点（如 `+-500+-100`）修复左侧/上方副屏负坐标偏移错误。
  **Satellite multi-monitor positioning & timer fixes**: Tracked and cancelled stale idle/state timers so late callbacks cannot hide a newly shown satellite; clamped coordinates to Windows virtual multi-monitor bounds and used explicit Tk `+X+Y` top-left anchors (e.g. `+-500+-100`) so negative secondary-monitor coordinates position accurately.
- **效率增强与输入校验**：主页新增语音关键词搜索、「仅看收藏」筛选、`Ctrl+Enter` 快捷生成、语言筛选与语速/音量记忆及实时数值显示、生成中禁用按钮及离线模式禁用滑块提示；设置页数字输入增加仅数字过滤、回车提交与越界修正回写。
  **Productivity & input validation**: Added voice keyword search, Favorites-only toggle, `Ctrl+Enter` quick generate, persisted language filters and rate/volume sliders with live values, button disabling while generating, and disabled-slider tooltip in offline mode; added numeric filters, submit handling, and bounds clamping in Settings.
- 新增 14 项 UI 与悬浮球回归测试（合计 87 项单元测试，含真实 Tk 负坐标定位测试）；框架、依赖版本及用户数据格式保持不变。
  Added 14 UI and satellite regression tests (87 unit tests total, including real-Tk negative coordinate verification); framework, dependency versions, and user-data formats remain unchanged.

## v2.9.13 (2026-12-03)

### 🔒 剪贴板快照完整性修复 / Clipboard snapshot integrity fix

- **剪贴板读取失败保护**：修复划词快照中已枚举格式读取抛异常或返回不可保存数据时仍被标记为 `complete=True` 的问题。现在仅在确认存在可替代且已成功捕获的格式（如 `CF_UNICODETEXT` 替代 `CF_TEXT`/`CF_OEMTEXT`/`CF_LOCALE`，`CF_DIBV5`/`CF_DIB` 替代 `CF_BITMAP`/`CF_PALETTE`）时才视为完整；否则标记 `complete=False`，划词流程在模拟 `Ctrl+C` 前直接退出，且恢复函数在快照不完整时绝不调用 `EmptyClipboard()`，同时不污染剪贴板监听的 `previous_clipboard_content`。
  **Clipboard read-failure guard**: Fixed an issue where an enumerated clipboard format that failed to read or returned unserializable data still left the snapshot marked `complete=True`. Snapshots now stay complete only when every uncaptured format has a lossless substitute that was successfully captured; otherwise `complete=False`, selection capture exits before simulating `Ctrl+C`, restore never calls `EmptyClipboard()` on incomplete snapshots, and monitor state is left untouched.
- 新增 3 项回归测试（合计 73 项单元测试），覆盖仅图片读取失败、文字成功但图片读取失败以及可替代格式场景；框架、依赖版本及用户数据格式保持不变。
  Added 3 regression tests (73 unit tests total) covering image-only read failure, text-success with image read failure, and substitutable format rules; framework, dependency versions, and user-data formats remain unchanged.

## v2.9.12 (2026-12-02)

### 🔒 数据安全与可靠性修复 / Data safety & reliability fixes

- **剪贴板快照与划词保护**：划词取词改为保存与还原剪贴板全部可序列化格式（包含 `CF_DIB` / `CF_DIBV5` / `PNG` 图片、HTML、文件列表与纯文本），避免清掉剪贴板中的图片；遇到无法无损恢复的格式或终端窗口时跳过模拟 `Ctrl+C`，避免清空内容或向终端发送中断信号。修复 64 位 Windows `SendInput` 结构体尺寸、Satellite 子进程重启竞态以及剪贴板明文写入日志的问题。
  **Clipboard preservation & selection hardening**: Selection capture now preserves and restores serializable clipboard formats including `CF_DIB` / `CF_DIBV5` / `PNG` images, HTML, file lists, and text, and skips destructive `Ctrl+C` simulation for non-restorable formats or terminal windows. Fixed the 64-bit Windows `SendInput` struct size, satellite process restart races, and plaintext clipboard logging.
- **历史持久化一致性**：删除记录、清空历史和超出上限淘汰时，改为先原子落盘 `history.json` 索引，成功后再删除对应音频与元数据；索引保存失败时自动回滚并保留原音频。
  **History persistence consistency**: Record removal, clear-all, and overflow eviction now persist `history.json` atomically before deleting audio and metadata files, rolling back and preserving audio on write failure.
- **本地 Kokoro 安全与回退边界**：校验 `install_state.json` 路径必须位于受控安装目录内并限制下载仅使用 `https://`，为安装/校验/卸载增加操作锁；防护 `-` 开头文本被解析为命令行参数；取消、超时或超长文本不再触发在线 Edge 自动回退。
  **Local Kokoro safety & fallback boundaries**: Enforce managed-directory containment for `install_state.json` paths, require `https://` downloads, serialize install/check/uninstall operations, guard leading-dash text against CLI flag parsing, and prevent fallback to online Edge on cancellation, timeout, or oversized text.
- **音频生成、对齐与主流程稳定性**：在线音频与时间戳改为临时文件原子替换并在取消时清理残缺文件；修复 `.wav` 文件被误当时间戳 JSON 读取、Unicode 大小写扩长导致的对齐越界崩溃、无音频设备启动崩溃、离线点读状态被清空/潜在锁泄漏、默认离线音色（`sid=0`）缓存恒失效、托盘开关切换失灵与跨线程 UI 更新、缺失报错翻译键以及 HTML 清理误删不等式等问题。
  **Audio, alignment, and runtime stability**: Use atomic writes with cancellation cleanup for online audio/timestamps; stop reading `.wav` files as timestamp JSON; fix Unicode case-expansion `IndexError` in alignment, missing-audio-device startup crashes, offline point-read identity loss and lock release safety, `sid=0` cache misses, tray restart and cross-thread UI updates, missing error translations, and math inequality stripping during HTML cleanup.
- 新增 20 项回归测试（合计 70 项单元测试）；框架、依赖版本及用户数据格式保持不变。
  Added 20 regression tests (70 unit tests total); framework, dependency versions, and user-data formats remain unchanged.

## v2.9.11 (2026-11-06)

- **Windows 退出**：完成现有清理后解除关闭拦截并正常关闭窗口，避开 Flet 0.28.3 的销毁等待；防止重复关闭事件再次执行清理，保留关闭到托盘行为。
  **Windows shutdown**: After existing cleanup, disable close interception and close normally to avoid the Flet 0.28.3 destroy delay. Guard against reentrant shutdown while preserving close-to-tray behavior.
- **启动**：界面和缓存音色不再等待在线语音依赖导入；后台线程预加载依赖，首次请求按需等待，避免在界面线程中执行该导入。
  **Startup**: Render the interface and cached voices before importing online speech dependencies. Preload in a worker thread; requests await loading as needed without importing on the UI thread.
- 增加启动导入、异步加载、生成参数/音频/时间戳和退出清理回归检查；依赖版本及用户数据格式不变。
  Add regression checks for startup imports, async loading, synthesis parameters/audio/timestamps, and shutdown cleanup. Dependency versions and user-data formats remain unchanged.

## v2.9.10 (2026-11-02)

- **在线语音兼容性**：将 edge-tts 从 7.2.8 升级至 7.3.1，支持 Sec-MS-GEC v2 令牌，并修复受系统语言影响的服务器日期解析。
  **Online speech compatibility**: Upgrade edge-tts from 7.2.8 to 7.3.1 for Sec-MS-GEC v2 tokens and locale-independent server date parsing.
- Windows 发布包内置新版依赖；Flet 与 flet-desktop 保持 0.28.3，无用户数据格式迁移。
  The Windows package bundles the updated dependency. Flet and flet-desktop remain at 0.28.3; no user-data format migration.

## v2.9.9 (2026-10-25)

### 🔒 安全与兼容性 / Security and compatibility

- **安全更新**：将 Pillow 从 12.3.0 升级至 13.0.0，以修复上游安全漏洞；源码运行最低要求提升至 Python 3.11。Flet 与 flet-desktop 继续固定为 0.28.3。
  **Security update**: Upgraded Pillow from 12.3.0 to 13.0.0 to fix upstream security vulnerabilities; source runs now require Python 3.11 or newer. Flet and flet-desktop remain pinned to 0.28.3.
- **托盘图标**：解码后及时关闭图标文件，并新增正常、缺失和损坏图标的回归检查。
  **Tray icon**: Close the icon file after decoding and add regression checks for valid, missing, and damaged icons.

## v2.9.8 (2026-09-28)

### ✨ 界面优化 / Interface improvements

- **声音页**：收紧输入区、筛选器、声音列表及参数区之间的留白，并将展开按钮贴近文本框下边缘中央；声音列表仍使用剩余空间。
  **Voice page**: Reduced excess spacing around the input, filters, voice lists, and sliders, and moved the expand button to the input's lower center. Voice lists still use the available space.
- **生成历史**：优化记录文字和元信息的层级、长文本显示与空状态；保留播放、删除和清空操作。
  **History**: Improved record hierarchy, long-text display, and the empty state while retaining play, delete, and clear actions.
- **设置页**：按用途整理设置分组，将本地语音引擎状态与相关操作放在一起，保持原有设置入口与自动保存行为。
  **Settings**: Grouped controls by purpose and placed local-engine status beside its actions while preserving settings access and automatic saving.

## v2.9.7 (2026-09-28)

### 🔧 修复 / Fixes

- **界面缩放一致性**：开关、下拉框、输入框、按钮、滑块及声音列表现在与文字和间距一起按比例缩放，修复低缩放比例下部分原生控件仍维持原尺寸的问题。`30%` 至 `200%` 的设置范围不变。
  **Consistent interface scaling**: Switches, dropdowns, text fields, buttons, sliders, and voice-list controls now scale with text and spacing. This fixes native controls remaining oversized at low scale settings while preserving the `30%` to `200%` range.

## v2.9.6 (2026-09-27)

### ✨ 新功能 / Features

- **声音收藏**：声音列表 1、2 共用本地收藏记录；悬停时显示星标，点击收藏或取消收藏。经微软声音目录确认不再提供的声音会从列表与收藏中移除。
  **Voice favorites**: Both voice lists share locally saved favorites. A star appears on hover and toggles the favorite. Voices confirmed absent from Microsoft's catalog are removed from the lists and favorites.

### 🔧 修复 / Fixes

- **已选声音定位**：重启或切回声音页时，两列分别将已选声音居中显示，靠近列表首尾的声音也可居中。
  **Selected voice position**: After a restart or returning to the Voice page, each list centers its selected voice, including voices near either end.

## v2.9.5 (2026-09-09)

### ✨ 新功能 / Features

- **应用内界面缩放**：设置页支持输入 `30%` 至 `200%` 之间的自定义缩放比例，统一调整文字、图标、间距和关键固定区域；短窗口会启用可滚动紧凑布局，设置在下次启动时生效。
  **In-app interface scaling**: Interface scaling now accepts a custom value between `30%` and `200%` for text, icons, spacing, and key fixed regions. Short windows use a scrollable compact layout, and the setting applies on the next launch.

## v2.9.4 (2026-09-09)

### ✨ 新功能 / Features

- **应用内界面缩放**：设置页新增 `80% / 90% / 100% / 110% / 120%` 五档缩放，统一调整文字、图标、间距和关键固定区域；短窗口会启用可滚动紧凑布局，设置在下次启动时生效。
  **In-app interface scaling**: Added `80% / 90% / 100% / 110% / 120%` presets for text, icons, spacing, and key fixed regions. Short windows use a scrollable compact layout, and the setting applies on the next launch.

## v2.9.3 (2026-08-09)

### 🔧 修复 / Fixes

- **本地引擎安装链加固**：下载失败会清理残留 `.part`，SHA-256 必须是严格的 64 位十六进制值；解压前完整验证成员，拒绝路径穿越、绝对路径、链接与设备文件。
  **Hardened local-engine installation**: Failed downloads remove partial files, SHA-256 values must be exact, and archives are fully validated before extraction to reject traversal, absolute paths, links, and device entries.

- **本地引擎信任与卸载边界**：持久化 manifest 不再能覆盖内置下载地址或文件布局；卸载会清除运行时、模型、缓存、下载和状态，且不允许删除安装根目录之外的路径。
  **Bounded local-engine trust and uninstall**: Persisted manifests cannot override bundled download sources or layout, and uninstall removes all provider artifacts without deleting outside its install root.

- **用户数据写入与删除安全**：设置、历史和声音缓存改为同目录原子替换；历史删除拒绝音频目录外路径，深度清理同时覆盖应用生成的 WAV。
  **Safer user-data writes and deletion**: Settings, history, and voice cache use atomic replacement; history deletion is contained to the audio directory, and deep cleanup includes generated WAV files.

- **缓存、许可证与工程维护**：Kokoro 缓存身份现在包含语速、音量和音高；补全 GPL-3.0-only/NOTICE 及发布包携带，固定直接依赖，新增 Windows CI 与 Dependabot，并更新仓库所有者链接。
  **Cache, licensing, and maintenance**: Kokoro cache identity now includes rate, volume, and pitch; GPL/NOTICE packaging, direct dependency pins, Windows CI, Dependabot, and repository-owner links are corrected.

## v2.9.2 (2026-03-17)

### 🔧 修复 / Fixes

- **换声音后再次播放会重新生成**：播放按钮的缓存判定现在会包含 `引擎 + 声音/音色(sid) + 语速/音量/音高 + 文本`，避免“文本没变但换声音仍播放旧音频”的问题。
  **Voice switch now takes effect on next play**: Playback cache validation now includes engine + voice/sid + rate/volume/pitch + text, preventing stale audio when switching voices without changing text.

- **离线点读恢复（通过重新合成）**：离线 Kokoro 无时间戳时，播放界面仍提供可点击文本覆盖层；点击某字/词会停止当前播放并重新合成从该位置开始的文本后播放（不写入历史、不复制到剪贴板）。
  **Offline point-read restored (via re-synthesis)**: When offline Kokoro has no timestamps, the UI still provides a clickable text overlay. Clicking a character/word stops current playback and re-synthesizes the suffix from that position, without writing history or copying to clipboard.

- **离线点读忙时断路器 + 长文本保护**：点读生成中会拒绝后续点击；文本过长时自动禁用点读覆盖层并提示，避免 UI 卡顿。
  **Busy-state circuit breaker + long-text guard for offline point-read**: Rejects additional clicks while generating, and disables the overlay for very long text to prevent UI lag.

## v2.9.1 (2026-03-16)

### 🔧 修复 / Fixes

- **离线音色列表改为官方 Kokoro v1.1 目录**：离线模式下声音列表不再显示微软 voice，而是按“美式女声 / 英式女声 / 中文女声 / 中文男声”分组展示 Kokoro sid，并新增“离线语音音效听”外链入口。
  **Offline voice catalog now matches official Kokoro v1.1**: Offline mode no longer shows Microsoft voices. It groups Kokoro sid voices by US/UK English female and Chinese female/male, and adds an external “offline voice demos” link.

- **修复引擎切换后仍播放旧音频造成误判**：切换在线/离线时会停止播放、清空当前音频状态并提示重新生成，避免“选了在线但像本地在读”的错觉。
  **Fix stale playback after engine switch**: Switching engines now stops playback and clears current audio state to avoid confusing stale audio with the new engine.

- **点读/跳句在离线模式给出明确提示**：离线引擎 V1 不产出时间戳，点读与跳句会提示“不支持”，在线模式则增加 seek 兼容 fallback，降低跳转失败概率。
  **Point-read / sentence jump now behaves predictably**: Offline V1 has no timestamps so point-read/jump shows a clear “not supported” message. Online mode adds a seek fallback to reduce jump failures.

- **Edge 失败错误更可诊断**：在线生成失败不再只显示 `debug_edge_tts_internal_error`，而是透传真实异常信息，便于定位 voice/网络问题。
  **More diagnosable Edge failures**: Online errors now propagate the real exception instead of a generic `debug_edge_tts_internal_error`.

## v2.9.0 (2026-03-16)

### ✨ 新功能 / Features

- **离线引擎（Kokoro 本地边车）**：新增 `local_kokoro` Provider，可在设置页一键下载/校验/卸载并切换在线/离线；下载链路强制 SHA256 校验并内置健康检查；安装目录固定到 `%APPDATA%/Anki-TTS-Edge/providers/kokoro/`。
  **Offline engine (Local Kokoro sidecar)**: Added `local_kokoro` provider with one-click download/validate/uninstall and online/offline switch from Settings. Downloads are SHA256-verified with built-in healthcheck, installed under `%APPDATA%/Anki-TTS-Edge/providers/kokoro/`.

- **TTSProvider 抽象层**：统一主生成入口，并在返回结构中预留 `timestamps`（离线 V1 返回空，未来可无痛补齐）。
  **TTSProvider abstraction**: Unified the generation pipeline and reserved `timestamps` in the return structure (offline V1 returns empty; future upgrades won't require main-logic refactors).

### 🔧 修复 / Fixes

- **离线运行时更稳的默认下载项**：默认下载 `*-win-x64-*-MT-Release.tar.bz2` 运行时包（含可用的 `sherpa-onnx-offline-tts.exe`），并通过 manifest `version` 自动升级旧 manifest，避免卡死/缺依赖导致不可用。
  **More reliable offline runtime default**: Default download now uses the `*-win-x64-*-MT-Release.tar.bz2` runtime bundle (includes a working `sherpa-onnx-offline-tts.exe`) and auto-upgrades older manifests by version to avoid hangs/missing-dependency failures.

- **模型文件名兼容**：自动识别 `model*.onnx`（如 `model.int8.onnx`），避免解压成功但校验失败。
  **Model filename compatibility**: Auto-detects `model*.onnx` (e.g. `model.int8.onnx`) to prevent "extracted but not found" validation failures.

## v2.8.2 (2026-03-13)

### 🔧 修复 / Fixes

- **监听语义正式拆分**：设置项现在区分“复制后生成音频”“鼠标划选生成音频”“双语音模式”“划词双语音模式”，首页双生成按钮与划词卫星双点不再共享同一个旧字段。
  **Monitoring semantics split cleanly**: Settings now distinguish between copy-triggered generation, mouse-selection generation, dual voice mode, and selection dual voice mode. The home view A/B buttons and the selection satellite A/B dots no longer depend on the same legacy flag.

- **设置页分组与文案重排**：按“播放 / 声音模式 / 划词模式 / 复制模式 / 窗口 / 存储 / 维护”重排设置页，并将“鼠标划选生成音频”更名为“划词单语音模式”，与“划词双语音模式”并排。
  **Settings page regrouped and renamed**: Reorganized settings into Playback, Voice Mode, Selection Mode, Copy Mode, Window, Storage, and Maintenance, and renamed the selection single-toggle to “Selection Single Voice Mode” so it sits next to the dual-selection toggle.

- **修复 Ctrl+C 复制后只填文本不生成的问题**：剪贴板监听现在会走统一生成入口，自动使用最新声音生成音频，并按自动播放设置决定是否立即朗读。
  **Fix copied text only filling the input without generating audio**: Clipboard monitoring now goes through the unified generation pipeline, uses the latest voice automatically, and respects autoplay for immediate playback.

- **修复生成后 MP3 文件到剪贴板失效**：文件剪贴板写入改为带重试的 `CF_HDROP` 方案，并在写入前抑制内部监听，避免刚生成的 MP3 再反向干扰文本监听。
  **Fix broken “put MP3 on clipboard after generation” flow**: File clipboard writes now use a retrying `CF_HDROP` path and suppress the internal monitor before writing so generated MP3 copies no longer feed back into text monitoring.

- **修复历史页按钮失效**：历史项外层不再吞掉“播放 / 删除”按钮事件，清空全部改回标准 `page.dialog` 链路。
  **Fix inactive history controls**: The outer history item container no longer swallows Play/Delete clicks, and Clear All now uses the standard `page.dialog` flow.

- **降低划词提示与监听延迟**：划词优先尝试直接读取当前控件选区，失败时才退回 `Ctrl+C`，同时降低卫星与监听轮询延迟。
  **Reduce selection prompt latency**: Selection capture now first tries direct control selection access before falling back to `Ctrl+C`, and both satellite and monitor polling have been tightened for faster response.

- **修复划词与复制链路串扰**：划词捕获不再复用剪贴板生成回调，内部选区读取和外部 `Ctrl+C` 生成被彻底拆分，避免未点 `GO` 自动生成以及系统剪贴板被划词流程污染。
  **Fix cross-talk between selection and clipboard flows**: Selection capture no longer reuses the clipboard-generation callback. Internal selection reads and external `Ctrl+C` generation are now split cleanly, preventing auto-generation without `GO` and avoiding clipboard pollution from the selection flow.

- **修复 A / B 与声音列表 1 / 2 的语义错位**：双语音状态从“latest / previous”迁移为稳定的 `left / right` 槽位，首页和划词卫星统一固定为 `A -> 声音列表 1`、`B -> 声音列表 2`。
  **Fix A/B mapping drift against Voice List 1 / 2**: Dual-voice state now uses stable `left / right` slots instead of the rotating `latest / previous` model, so both the home screen and the selection satellite now consistently map `A -> Voice List 1` and `B -> Voice List 2`.

- **新增运行时自检脚本**：添加 `tools/flet_runtime_selfcheck.py`，在打包前验证视图构造、设置联动、历史页回调和当前 Flet 运行时签名，减少“进程活着但界面已经报错”的漏检。
  **Add runtime self-check script**: Added `tools/flet_runtime_selfcheck.py` to validate view construction, settings coupling, history callbacks, and the active Flet runtime signature before packaging, reducing false positives where the process stays alive but the UI is already broken.

- **修复划词模式仍会扰乱系统剪贴板**：内部划词回退复制不再回放整份原始剪贴板句柄，而是只恢复用户真正可见的安全格式，降低文本复制/粘贴被污染的概率。
  **Fix selection mode still disturbing the system clipboard**: Internal selection fallback no longer replays the entire raw clipboard payload and instead restores only safe user-visible formats, reducing the chance of corrupting normal copy/paste behavior.

- **修复 MP3 文件到剪贴板“能写不能粘”**：文件剪贴板改为标准 `CF_HDROP + Preferred DropEffect` 结构，并在本地验证可读回。
  **Fix MP3 clipboard writes that could not actually paste**: File clipboard writes now use the standard `CF_HDROP + Preferred DropEffect` structure and were locally validated by round-trip reads.

- **优化重复生成耗时**：相同文本/声音/参数的请求现在直接命中本地音频缓存，避免重复走 `edge-tts` 生成。
  **Improve repeated generation latency**: Identical text/voice/parameter requests now hit a local audio cache instead of regenerating through `edge-tts`.

- **修复非“声音”页时后台功能像失效**：复制后生成、划词生成、历史页播放/删除不再依赖当前 `HomeView` 已挂载，隐藏页状态更新统一走安全刷新链路。
  **Fix background features appearing broken outside the Voices tab**: Clipboard generation, selection generation, and history play/delete no longer assume the Home view is currently mounted; hidden view updates now go through a safe refresh path.

- **修复反复划词导致卡死和高占用**：划词流程新增忙时断路器，在卫星窗等待点击或划词生成进行中时直接忽略新的划词触发，避免后台捕获与生成堆积。
  **Fix repeated selection causing freezes and high CPU/memory use**: The selection flow now has a busy-state circuit breaker that ignores new selection triggers while the satellite is awaiting input or generation is already running.

- **修复历史页右上角“清空全部”无响应**：历史清空确认框切换到当前 Flet 运行时兼容的 `page.open(dialog) / page.close(dialog)` 链路，避免旧式 `page.dialog` 打开方式在打包版中看起来无反应。
  **Fix the unresponsive “Clear All” action in the history header**: The history confirmation dialog now uses the runtime-compatible `page.open(dialog) / page.close(dialog)` flow instead of the legacy `page.dialog` pattern that appeared inert in packaged builds.

## v2.8.1 (2026-03-13)

### 🔧 修复 / Fixes

- **修复打包版启动时缺失 `flet_desktop` 运行时**：将 `flet` 与 `flet-desktop` 固定到同一版本，并在 PyInstaller 构建中显式收集 `flet_desktop` 模块与资源，解决 EXE 启动后立即报 `ModuleNotFoundError: No module named 'flet_desktop'` 的问题。
  **Fix missing `flet_desktop` runtime in packaged builds**: Pinned `flet` and `flet-desktop` to the same version and explicitly collected `flet_desktop` in PyInstaller so the EXE no longer fails on startup with `ModuleNotFoundError: No module named 'flet_desktop'`.

- **修复主题配色与当前 Flet 运行时不兼容导致的启动异常**：主题构造改为兼容模式，遇到旧版 `ColorScheme` 不支持的字段时自动降级，解决 `surface_variant` 触发的启动错误。
  **Fix startup error caused by ColorScheme incompatibility**: Theme creation now falls back gracefully when older Flet runtimes do not accept newer `ColorScheme` fields, fixing the startup failure triggered by `surface_variant`.

- **修复视图类写入只读 `page` 属性导致的启动异常**：`HomeView`、`HistoryView`、`SettingsView` 改用私有页面引用，兼容当前 Flet 控件基类的只读属性约束。
  **Fix startup error caused by writing to the read-only `page` property**: `HomeView`, `HistoryView`, and `SettingsView` now store the host page in a private reference instead of assigning to Flet's read-only `page` property.

- **修复首屏和页面交互的强延迟**：语音列表改为“优先本地缓存、命中缓存时再后台刷新”，顶部三页切换改为单宿主视图切换，托盘与卫星轮询改为惰性/降频启动，长文本播放不再无上限构建逐词高亮控件。
  **Fix severe UI latency on startup and page interactions**: Voice loading now prefers local cache and only refreshes in the background when cache exists, the top navigation uses a single hosted view instead of a three-page stack, tray/satellite work is lazily initialized or throttled, and long playback sessions no longer build unbounded per-word highlight controls.

---

## v2.8 (2026-03-13)

### 🔧 修复 / Fixes

- **修复安装后缺依赖直接崩溃**：补齐 `pynput` 与 `pywin32` 依赖，并同步更新打包入口，避免按 README 安装后因监听或文件剪贴板模块缺失而无法启动。
  **Fix startup crashes caused by missing dependencies**: Added `pynput` and `pywin32` to the runtime requirements and updated the packaging entry so fresh installs no longer fail before launch.

- **修复托盘/卫星恢复主窗口失效**：移除残留旧版 Flet 窗口 API，统一切换到 `page.window.*` 新接口，恢复托盘显示/隐藏与卫星双击唤醒链路。
  **Fix tray/satellite window restore flow**: Removed legacy Flet window calls and standardized on the current `page.window.*` API so tray restore and satellite double-click bring the main window back reliably.

- **修复历史回放状态串音**：播放历史记录时现在会同步刷新文本与时间戳，避免沿用上一条音频的高亮、句导航与播放状态。
  **Fix state leakage when replaying history**: History playback now refreshes the active text and timestamps so highlighting, sentence navigation, and playback state always match the selected record.

- **修复历史缓存只删记录不删文件**：达到历史上限时会同步删除被淘汰记录对应的音频和 `.timestamps.json`，磁盘占用不再无限增长。
  **Fix cache trimming leaving orphaned files**: When history exceeds the configured limit, the app now deletes the evicted audio file and matching `.timestamps.json` instead of only trimming the JSON list.

- **修复音频文件秒级重名覆盖**：输出文件名改为“微秒时间戳 + 短 UUID”，高频连续生成不会再静默覆盖前一个文件。
  **Fix silent audio overwrite on rapid generation**: Output filenames now use a microsecond timestamp plus a short UUID, preventing collisions during back-to-back generations.

- **修复主题与设置持久化不一致**：统一使用 `appearance_mode` 存储主题，并兼容旧版 `theme_dark` 设置迁移；同时解除剪贴板监听与划词监听的错误绑定。
  **Fix inconsistent settings persistence**: Theme storage now uses a single `appearance_mode` key with compatibility migration from `theme_dark`, and clipboard monitoring is no longer incorrectly coupled to selection monitoring.

- **修复播放监控并发竞态**：播放、高亮与暂停恢复监控改为单实例运行，避免多个后台协程同时修改 UI 和播放状态。
  **Fix playback monitor race conditions**: Playback/highlight monitoring is now single-instance, preventing multiple background tasks from mutating the UI and playback state at the same time.

### 📚 文档 / Docs

- **新增架构文档**：补充 `ARCHITECTURE.md`，固化主流程、状态边界、持久化规则与本轮修复决策，降低后续维护成本。
  **New architecture document**: Added `ARCHITECTURE.md` to document the runtime flow, state boundaries, persistence rules, and the decisions behind this stabilization pass.

---

## v2.7 (2026-03-01)

### ✨ 新功能 / Features

- **快捷打开数据目录**：在设置界面新增“打开数据目录”按钮（存储了音频、历史记录、配置文件等），方便高级管理。
  **Quick access to data directory**: Added a new "Open Data Directory" button in Settings to easily access audio files, history, and config files.

---

## v2.6 (2026-03-01)

### ✨ 改进 / Improvements

- **中性配色主题**：浅色/深色模式均改为 Slate 蓝灰色系，无强烈色彩倾向，视觉中性专业，适合所有用户。
  **Neutral color theme**: Both light/dark modes now use a Slate blue-grey palette with no strong color bias — clean, professional, and universally comfortable.

- **设置即改即存**：移除"保存设置"按钮，所有设置项修改后立即生效并自动保存，减少不必要的点击。
  **Instant settings save**: Removed the "Save Settings" button. All setting changes now take effect and are saved immediately, eliminating unnecessary clicks.

- **README 核心特性精简**：核心特性小节不再堆积更新日志条目，仅保留软件功能的简洁描述。
  **README features cleanup**: The Core Features section now contains only clean feature descriptions, not changelog entries.

---

## v2.5 (2026-03-01)

### ✨ 新功能 / Features

- **用户数据统一管理**：所有用户生成的文件（设置、历史、音频、日志、语音缓存）迁移至 `%APPDATA%/Anki-TTS-Edge/`，目录使用英文命名（`audio/`、`logs/`），全球通用。首次启动自动迁移旧数据。
  **Centralized user data**: All user-generated files (settings, history, audio, logs, voice cache) moved to `%APPDATA%/Anki-TTS-Edge/` with English-named directories (`audio/`, `logs/`). Automatic one-time migration from old paths on first launch.

- **深色/浅色主题重新设计**：浅色模式采用暖色调 Teal 主色 + Stone 中性色，深色模式采用高对比 Teal-400 + Stone-900 背景，视觉更舒适自然。UI 控件全面使用语义化颜色 token（`primary`、`surface`、`primaryContainer`），主题切换无色彩断裂。
  **Theme redesign**: Light mode uses warm Teal-600 primary + Stone neutral surfaces; dark mode uses vibrant Teal-400 + Stone-900 backgrounds. All UI components now use semantic color tokens for seamless theme switching.

---

## v2.4 (2026-03-01)

### ✨ 新功能 / Features

- **即点即读精确定位**：点击文段中任意单词/字符时，直接从该位置开始播放，不再跳转到句首，定位更精确。
  **Precise click-to-play**: Clicking any word/character in the text now starts playback from that exact position instead of jumping to the sentence start, providing more precise control.

### 📦 构建 / Build

- **构建方式切换为 onedir 模式**：从 PyInstaller 单文件 (onefile) 切换为文件夹 (onedir) 模式，大幅提升 Windows 下的启动速度（消除杀毒软件扫描导致的延迟）。
  **Switch to onedir build**: Changed from PyInstaller single-file (onefile) to folder (onedir) mode, significantly improving Windows startup speed by eliminating antivirus scan delays.

---

## v2.3 (2026-03-01)

### 🔧 修复 / Fixes

- **修复 TTS 生成失败**：升级 `edge-tts` 至 7.2.7，修复微软 API 认证令牌过期导致的 403 错误，恢复所有语音的正常生成能力。
  **Fix TTS generation failure**: Upgraded `edge-tts` to 7.2.7, resolving 403 errors caused by expired Microsoft API authentication tokens. All voices are now functional again.

- **修复单词高亮跟随失效**：适配 `edge-tts` 7.x API 变更（`boundary` 参数默认值从 `WordBoundary` 改为 `SentenceBoundary`），显式传入 `boundary='WordBoundary'` 以恢复单词级时间戳和实时高亮。
  **Fix word-level highlight sync broken**: Adapted to `edge-tts` 7.x API change where the `boundary` parameter default changed from `WordBoundary` to `SentenceBoundary`. Now explicitly passes `boundary='WordBoundary'` to restore word-level timestamps and real-time highlighting.

- **修复重复函数定义** (`handle_generate_a`)：删除 `main.py` 中残留的重复函数定义。
  **Fix duplicate function definition** (`handle_generate_a`): Removed leftover duplicate definition in `main.py`.

- **修复窗口事件双重绑定**：移除旧 API 的事件绑定 (`page.on_window_event`)，仅保留新 API (`page.window.on_event`)，避免窗口关闭/最小化事件被触发两次。
  **Fix double window event binding**: Removed legacy API binding (`page.on_window_event`), keeping only the new API (`page.window.on_event`) to prevent duplicate event triggers on close/minimize.

- **修复 `MonitorManager.stop()` 缺失**：添加 `stop()` 方法作为 `stop_monitors()` 的别名，修复应用重启时的 `AttributeError`。
  **Fix missing `MonitorManager.stop()`**: Added `stop()` as an alias for `stop_monitors()`, fixing `AttributeError` on app restart.

- **修复卫星轮询中无效的 `locals()` 检查**：`satellite_loop` 中的 `monitor_manager` 是闭包变量，`locals()` 永远无法检测到它，已改用 `hasattr()` 检查。
  **Fix invalid `locals()` check in satellite loop**: `monitor_manager` is a closure variable, so `locals()` could never detect it. Replaced with `hasattr()`.

### ⚡ 优化 / Improvements

- **窗口缩放防抖**：拖拽调整窗口大小时，设置文件不再每帧写入磁盘，改为 300ms 防抖延迟写入，大幅降低 I/O 压力。
  **Window resize debounce**: Settings are no longer written to disk on every resize frame. Added 300ms debounce to significantly reduce I/O during window dragging.

- **日志改为追加模式**：剪贴板监控日志从覆盖模式 (`filemode='w'`) 改为 `RotatingFileHandler` 追加模式，保留历史诊断信息，文件上限 1MB 自动轮转。
  **Log rotation**: Clipboard monitor logging changed from overwrite mode (`filemode='w'`) to `RotatingFileHandler` with 1MB cap, preserving diagnostic history.

- **消除裸异常捕获**：全项目 14 处 `except: pass` 替换为 `except Exception`，避免吞掉关键错误信息。
  **Eliminate bare excepts**: All 14 instances of `except: pass` replaced with `except Exception` across the project to prevent silently swallowing critical errors.

- **删除死代码**：移除 `audio_gen.py` 中不再被调用的 `generate_audio` 和 `generate_audio_edge_tts_async` 函数及未使用的 `threading` 导入，代码行数减少 40%。
  **Remove dead code**: Removed unused `generate_audio` and `generate_audio_edge_tts_async` functions along with the unused `threading` import from `audio_gen.py`, reducing file size by 40%.

---

## v2.2 (2026-02-26)

- 历史记录深度清理：自动扫描音频目录，清除孤立的音频文件和配套数据文件。
  Deep history cleanup: Automatically scans audio directory and removes orphaned audio and metadata files.

## v2.1

- 高亮跟随朗读，即点即读，智能导航。
  Real-time word highlighting, click-to-play, smart sentence navigation.

## v2.0

- 全新 Flet (Flutter) 重构，现代化 UI。
  Full Flet (Flutter) rewrite with modern UI.
