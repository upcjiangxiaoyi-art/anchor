# 小锚（st-chat-anchor）交接

SillyTavern 第三方扩展，防丢楼。v1.0–1.2.0 在 claude.ai 里写完；v1.2.1 起在 Claude Code 里继续。测试在原版 ST 上跑，`tests/run.sh` 一键起酒馆、跑全部脚本（见下面「测试」）。到 1.2.12 为止用的是 1.19.0（release 分支，提交 06bde93）；2026-12-10 起换成当时最新的 **1.19.1**（提交 82b64a4，2026-11-19 发布），全部脚本通过。**2026-12-30 酒馆已经是 1.20.2，它自己修掉了丢楼根因**，见「没做和没验证的」第 14 条；回归以 1.19.1 为准（根因还在，守门的测试才有意义）。

用户：江。用中文沟通，主要在 iPhone 上用酒馆。她和她的用户长期丢楼，旧插件「聊天记录快速恢复」（作者已弃坑）救不回来。

## 已确认的事实

**丢楼根因（已在原版 1.19.0 复现）**
`public/script.js` 的 `getChat()`：读取 `/api/chats/get` 失败（网络错误或非 2xx）会进 catch，调 `getChatResult()`。此时 `chat` 已被清空，于是塞入开场白并立刻 `saveChatConditional()`，把原文件覆盖成只剩开场白。没有弹窗和报错。
- 从 `openCharacterChat` / `selectCharacterById` 进来时 `chat_metadata` 被重置为 `{}`，没有 integrity，服务器跳过校验。
- 从 `reloadCurrentChatUnsafe` 进来时 `chat_metadata` 没重置，带着有效的旧 integrity，校验照样通过。所以不能用"有没有 integrity"判断是否处于坏状态。
- 群聊同理：`group-chats.js` 的 `loadGroupChat` 遇到非 2xx 返回 `[]`，`getGroupChat` 当成新聊天并 `saveGroupChat`。
- 群聊遇到**网络错误**（fetch 抛异常）则不同：`loadGroupChat` 没有 try/catch，`getGroupChat` 整个中断，不保存、不发 `CHAT_CHANGED`，屏幕留空（0 楼）。这时用户再发一句话就会把空聊天存回去盖掉原文件。
- **读取请求"成功"（HTTP 200）也会走到同一个结局**（2026-11-12 发现并复现，t1 的场景 3、4）：
  - 服务器 `src/endpoints/chats.js` 的 `/api/chats/get` 整个包在 `try { … } catch (error) { return response.send({}) }` 里，`getChatData()` 读不到文件返回 `[]`。也就是服务器读文件时出任何异常，客户端收到的都是 200 + 空对象；`getChat()` 把非数组当成「空的或损坏的聊天文件」，清空 `chat` 后同样进 `getChatResult()`。
  - 响应体下到一半断了、或 JSON 不完整：`response.json()` 抛错，进 catch。手机上几十 MB 的响应体很容易这样，切后台时系统掐掉连接也是这条路。
  - 这两种在 1.2.11 及以前的小锚上**拦不住**（守门只看 fetch 失败和非 2xx），只能靠事后的掉楼检测和快照救。实验：120 楼的聊天、装着 1.2.11，两种情况磁盘都是 120 → 1 楼。1.2.12 补上了（守门第 7 条）。

**截图里的 400**（`The request's body.chat is not an array.`）
旧插件的恢复请求在原版 1.19 上返回 200。只有请求体到达服务器时是空的才会出这句。谁弄丢了请求体，未知。酒馆自己的保存走同一个接口，如果也被这样弄丢会同样失败，这点是猜测，没证实。

**酒馆自带的服务器备份**
`src/endpoints/chats.js` 的 `backupChat`：按角色卡名分组，每个角色留 50 份，10 秒节流。恢复走 `/api/chats/import`。

**用户的服务器环境**（2026-10-08 在 1Panel 终端里一起查的）
- VPS，1Panel；酒馆直接 `node server.js` 跑在 `/root/SillyTavern`，端口 8000，`basicAuthMode: true`，单用户 `default-user`。1Panel 里点重启。
- 访问链：手机 → `huqi.ripple46cc1mm.xyz`（1Panel 的 OpenResty 容器 `1Panel-openresty-xxxx`）→ `/root/huqi-gateway`（她自己的 Node 网关，8121，流式 `req.pipe` 转发，不解析请求体）→ 酒馆 8000。
- 之前「服务器」页 504 的真正原因：OpenResty 默认 `proxy_read_timeout 60s`，备份目录 1.2 GB 酒馆读不完。已把 `www/sites/huqi.ripple46cc1mm.xyz/proxy/root.conf` 加上 `proxy_read_timeout 300s; proxy_send_timeout 300s;`，之后「服务器」页能读出来了。
- **主聊天文件 48 MiB**（韩川央，824 楼，备份键 `____6bb1dc23`）：`extra.stImageAtelier` 17.6 MB（图片扩展 Image Atelier 把每张图的生成提示词原样存在楼里，最大一楼 294 KB；用户说在另一个会话里已把它改掉），`mes` 7.9 MB，`swipes` 7.8 MB，`swipe_info` 1.5 MB，`extra.reasoning` 1.2 MB，小海螺的 `ipe_inject_layers/desc` 各 1.2 MB。酒馆每次保存都整份上传，手机上每发一条就传 50 MB——这是她老丢楼的大背景。
- nginx `client_max_body_size` 原来 50m，离聊天大小只差 1.6 MiB，再聊二十来条保存就会被 413 拒掉。2026-10-08 改成 500m（`conf/nginx.conf`），**但 2026-11-08 又全是 413 了**——1Panel 重写过 nginx.conf，改回了 50m。下次要在 `www/sites/huqi.ripple46cc1mm.xyz/proxy/root.conf` 的 `location` 里也加一行 `client_max_body_size 500m;`（1Panel 不会重写这个文件），并把 `config.yaml` 的 `performance.requestCompression.maxPayloadSize` 改成 `0`（不限）。v1.2.7 起小锚自己会压缩大请求体，不再依赖这两处。
- `config.yaml` 已改：`performance.requestCompression.enabled: true`（小锚 t7 验证过兼容）、`backups.common.numberOfBackups: 10`、`backups.chat.maxTotalBackups: 80`。改完重启，备份 72 → 71、1.2G → 929M。
- 那个 400（`body.chat is not an array`）：网关是流式转发，排除；nginx 上限是 413 不是 400；旧插件已停用。不再追。

## 架构

单文件 `index.js`，不 import 任何酒馆内部模块，只用 `SillyTavern.getContext()`。这是刻意的：旧插件 import 了一堆内部导出，任何一个改名整个插件就加载不了。

**存储**：IndexedDB `ST_ChatAnchor` v1
- `snaps`：一份快照 = 楼层哈希数组 + 元数据哈希，键 `chatKey#ts`
- `blobs`：`[chatKey, hash]` → 该楼的 JSON 字符串。内容寻址，跨快照去重
- `chats`：每个聊天一条，含 `lastCount`（掉楼检测用）和 `alert`
- `log`：事件记录，最多 300 条

**chatKey**：角色聊天 `c|<avatar>|<chat文件名>`，群聊 `g|<chat_id>`。用 avatar 不用角色下标，下标会变。

**快照**：直接序列化内存里的 `ctx.chat`，不从服务器取。逐楼 `JSON.stringify` + cyrb53，每 10ms 让出一次主线程。签名没变就跳过。

v1.2.5 起是**增量**的（用户的主聊天 48 MiB，每次全量 stringify 在手机上要两三秒）：`S.msgCache` 是 WeakMap，消息对象 → `{ fp, hash, sig, len }`；`fingerprint()` 只看长度和键数（`mes` 长度、swipes 数和总长、`extra` 每个键的长度/键数、`swipe_id`、`send_date`、`gen_finished`）。`auto` / `hidden` 快照只重算：最后 30 楼、`S.dirty` 里酒馆事件（MESSAGE_SENT/RECEIVED/EDITED/UPDATED/SWIPED/SWIPE_DELETED/REASONING_*，取事件第一个参数的楼号）标过的楼、指纹变了的楼、blob 不在库里的楼；其余直接用缓存。全量：`load` / `manual` / `pre-restore`、`force`、`MESSAGE_DELETED`（它传的是新楼数不是楼号，所以置 `S.forceFull`）、距上次全量超过 10 分钟（`S.lastFull`）、或 `snapshot(reason, { full: true })`。快照记录里有 `full` / `reused` 两个字段。已知盲区：老楼被没有事件、长度又恰好相同的改动，最多 10 分钟后才会被全量核对发现（t3 的 J4 把这当性能护栏测着）。

**保留**：锁定的 + 最近 N 份 + 24 小时内每小时 1 份 + N 天内每天 1 份。`prune()` 顺带回收无引用的 blob。

**守门**（`installFetchGuard`，包 `window.fetch`）
1. 读取聊天的请求失败 → 给该 chatKey 记一个未确认的标记
2. 未确认期间只拦"当前聊天且 `chat.length <= 1`"的保存
3. 20 秒内等到 `CHAT_CHANGED` → 确认，之后拦这个聊天的所有保存，弹窗让用户重新读取
4. 该聊天再次读取成功 + 下一次 `CHAT_CHANGED` → 清除
5. 20 秒没等到 `CHAT_CHANGED` → 标记作废（说明是别的插件在读，不是酒馆）
6. 例外：读取失败 1 秒后如果当前聊天就是这个 key 且 `chat.length === 0`，直接确认并弹窗（针对上面群聊网络错误那条；别的插件读取失败不会把屏幕清空，不会误伤）。**v1.2.15：弹窗走 `showLoadFailedAlone()`，屏幕上已经有弹窗就不叠。** 酒馆 1.20 起角色聊天和群聊读取失败都走这条路（不发 `CHAT_CHANGED`、屏幕留空），而且酒馆自己已经弹了窗（英文，中文包没翻译），点确定就刷新页面；从失败到刷新，`chatLoadFailed` 锁着保存，那次重读的互斥锁也一直不放，实测小锚弹窗里的「重新读取」点了没反应。所以小锚只挂一条不消失的中文提示。判断不认版本也不认文字：有 `dialog[open]`，或 `document.body.inert`（酒馆点了确定到页面真的刷新之间会设，手机网慢时有好几秒）就等着；连着 1.5 秒都没有才弹小锚自己的（旧酒馆群聊断网时正好开着别的弹窗就是这种）；等的时候已经读回来或换了聊天就算了。角色聊天在旧酒馆上走 `CHAT_CHANGED` 那条路，没动。
7. **读取要盯到响应体读完**（v1.2.12，`trackLoad`）：给读取响应的 `json()` / `text()` 套一层，只看不改，酒馆照常读。`json()` 抛错 → 读取失败（「内容没读完」）；读出来一楼都没有（角色聊天数组第一行是文件头，所以看 `length - 1`；非数组也算）而 `knownFloors(key)` ≥ 2 → 读取失败（「服务器返回的内容是空的，而小锚上次存的是 N 楼」）。`knownFloors` 读 `chats` 表的 `lastCount`（最近一份快照的楼数），读库最多等 0.8 秒，读不到按不知道算（放行）。判定在把结果交还酒馆之前做完，所以酒馆紧接着发的开场白保存一定撞上未确认标记（第 2 条）。第 4 条的「再次读取成功」也改成响应体验证通过之后才算。别的插件发了请求却不读响应体的，60 秒后按成功算。
8. **读取期间的空保存**（v1.2.12，`emptyDuringLoad`）：`S.loading` 记着每个 key 正在进行的读取（发出请求 → 响应体读完）。这期间当前聊天在内存里是空的，这时的保存请求放过去就是拿空聊天盖存档，一律拦下（记录「正在读取，内容还是空的」）。酒馆自己在 `clearChat` 里会取消排队中的保存，但别的扩展不会，小锚自己的补存定时器原来也不会。现在小锚自己发起的保存都先过 `canSaveNow(key)`（是当前聊天且 `chat.length > 0`）。
9. 用户自己把楼删光（`MESSAGE_DELETED` 后只剩 0–1 楼）时不会再有新快照，这时把 `lastCount` 降下来。否则下次读取会被第 7 条当成「读出来是空的」，打开时也会误报掉楼。

第 7 条的已知误伤：在别的设备上清空或删除过这个聊天，而这台设备的小锚还记得有楼 → 弹「没有读取成功」。弹窗里写了这种情况点「解除暂停」，再用快照恢复。

**快照旁的「改了什么」**（v1.2.3）：用户看到同一楼数连着好几份快照（她没滑 swipe），问是不是正常。`describeChange()` 只比两份快照的哈希数组，在列表里写「+N」「改了第 N 楼」「只有聊天设置变了」；点一下 `showWhy()` → `diffSnaps()` 从 blob 里取出变了的楼逐字段比（`keysDiff`，`extra.*` 展开一层），弹窗列出字段名（`FIELD_NAMES` 翻成大白话），并判断是不是只有记账字段（`BOOKKEEPING`：token 计数、生成时间戳、lastInContextMessageId 等）。切后台触发的快照 reason 是 `hidden`，列表里标「切后台时」。调试入口 `ChatAnchor.diff(newId, oldId)`。

用户点开后看到的是 `extra.stImageAtelier`：一个图片扩展（Image Atelier）每隔几分钟往最后一楼的 `extra` 里重写自己的数据，小锚就各存一份。v1.2.4 加了 `settings().ignore`（字段路径列表，`mes` / `extra.xxx` / `meta.xxx`）：`doSnapshot` 里 blob 的哈希仍按完整内容算（内容寻址不能变），但判断"有没有变"的签名用 `stripFields()` 去掉忽略字段后的内容算（`sigs[]` / `metaSig`）。所以忽略的字段单独变了不存快照；真存的时候存完整内容；代价是恢复时这个字段可能是上一次存的旧值。弹窗里有「以后忽略「字段」」按钮（最多列 3 个），设置页有逗号分隔的输入框；两处改完都清 `S.last`，让下一次按新规则重算。

用户随后又发来四张弹窗：新增楼 + `lastInContextMessageId`（正常收到回复）；`extra.reasoning`/`reasoning_duration`/`token_count`/`gen_finished`/`swipe_info` + 正文（重新生成或换 swipe）；以及两张来自她自己的扩展**小海螺（ipe）**：`extra.ipe_inject_env / ipe_inject_desc / ipe_inject_layers`、`extra.stImageAtelier`、**正文 `mes` 和 `swipes`** 都变了，元数据里 `ipe_img_layers_v1`、`ipe_ledger_v2`、`ipe_ledger_src_v1` 也变了，而且用户没操作、相隔 13 分钟（切后台回来）又来一次。结论：小海螺在页面重载/切聊天时重新注入，且每次写出的正文不完全一样（否则哈希相同不会存）。这类快照是真实内容变化，不该加进忽略列表；真正该改的是小海螺本身（写前比较、注入文本不带时间戳/随机值、重载时不重写、内容没变不调 saveChat——它每改一次正文酒馆就往服务器存一次并生成一份备份，和服务器备份目录撑爆直接相关）。她另一个扩展叫小红霞（arrebol）。小海螺的仓库不在这个会话里，她会另开会话处理。弹窗提示语 v1.2.4 之后会按情况区分：新增/删除楼、重新生成、别的扩展写的字段（并指出它是否也改了正文）。

**体检**（v1.2.8）：用户的用户都是超长楼层，楼数砍不了，但 50 MB 里正文只占 8 MB，大头是扩展塞进 `extra` 的数据。`checkup()` 在内存里逐楼 `JSON.stringify`，按顶层字段和 `extra.*` 分项用 `TextEncoder` 精确数字节（一开始用总字节/总字符的平均比例换算，用户瘦身前后对比时发现没动过的 `mes` 从 15.6 变 13.5 MB——成分一变比例就变，已改成逐字段精确）；`ST_OWN` 列出酒馆自己的字段，其余 `extra.*` 算"扩展写的"并汇总成 `extBytes`；最重的 5 楼及各自最重的字段；大于 1 MB 时用 `CompressionStream` 流式估一个 gzip 后的大小（和「大聊天保存时压缩」发出去的一致）。入口在「当前」页聊天名下面，弹窗带「复制报告」（`checkupText()` 纯文本）。几十 MB 的聊天要 stringify 两三遍，手机上几秒，所以是手动触发。

**瘦身**（v1.2.9）：用户真实的 55 MB 聊天体检结果——正文 15.5 MB，`swipes` 也是 15.5 MB（和正文一样大：酒馆给每条 AI 回复都存 `swipes: [mes]`，基本不是备选而是副本），`stImageAtelier` 12.8 MB，`swipe_info` 2.9、`reasoning` 2.7、`ipe_inject_*` 4.7 MB。`slimPlan()` 只看最近 `SLIM_KEEP`（50）楼以前的楼：`swipes.length <= 1` 算"重复副本"（连 `swipe_info`、`swipe_id` 一起删）。**酒馆渲染每条 AI 回复时 `updateSwipeCounter`/`isMessageSwipeable` 会调 `ensureSwipes` 把 `swipes: [mes]` 补回来**（默认渲染最近 100 楼，往上翻会渲染更多），所以副本只对没被渲染到的老楼真正瘦下去，翻过的楼会随下次保存写回——对话框和 README 里都写明了；这也是为什么测试里第二次 slim 只清备选，`extra.reasoning/reasoning_duration/reasoning_type` 算思维链，`swipes.length > 1` 算备选（默认不清）。别的扩展的 `extra.*` 不碰。`slim()`：先 `takeSnapshot('pre-slim', { force, lock })`，改内存对象，`S.forceFull = true`，`saveChat()`（走小锚的压缩），保存确认成功才 `reloadCurrentChat()`。入口在体检弹窗的「瘦身…」按钮，对话框里三个勾选框实时算清完多大。

**v1.2.10 的「0 楼」**：用户瘦身后点体检，报告写「0 楼 325 KB」（325 KB 是元数据），再点一次就正常。原因：酒馆 `reloadCurrentChat` = `reloadChatMutex.update`，`SimpleMutex.update` 在已经有一次重读进行中时**立刻返回**，所以 `await reloadCurrentChat()` 不是"读完了"的信号；而且就算正常走完，手机上重读几十 MB 要好几秒，这期间 `chat` 是空的，用户完全可能在这时点体检。改法：`waitReloaded(key, expectCount)` 轮询 `ctx().chat.length` 回到预期楼数（上限 120 秒，用户切走聊天就退出），`slim` / `restoreInPlace` 重读后都等它；`checkup` / `slim` 在空聊天上直接抛「聊天现在是空的，多半是还在重新读取」；`slim` 改内存前核对 `msgs.length === plan.total`；瘦身进行中的提示用 `toastHold()` 挂到结束。t3 的 M11（`/api/chats/get` 慢 2.5 秒，slim 返回时楼数要完整）和 M13（重读进行中 0 楼时体检/瘦身要拒绝）测这个。

**标签段落**（v1.2.11）：用户的预设让模型把思考过程写在正文里，包在 `<灵魂梳理>…</灵魂梳理>` 这类自定义标签里。酒馆只在推理格式的前后缀正好设成这对标签且开了自动解析时才把它挪进 `extra.reasoning`，否则它就是正文的一部分，体检算正文、瘦身的「思维链」一项碰不到。`settings().slimTags`（字符串，逗号分隔，`parseTags()` 去掉尖括号/斜杠并去重）；`tagRegex(names)` 生成 `<(a|b)(?:\s[^>]*)?>[\s\S]*?</\1\s*>\n?`（第 1 组是标签名，缺结尾标签的不匹配）；`stripTagBlocks(str, re)` 返回 `{ out, n }`，段落在开头时把它留下的空行也去掉，去掉后正文空了返回 null（不留空楼）。`slimPlan` 多了 `tags`（名字数组，默认取设置）和 `dropTags`，`plan.tags = { names, floors, count, bytes }`；备选（`swipes.length > 1`）里的段落也算也清，只有一份副本的 swipes 不重复计（多半随「重复副本」一起删）。`slim()` 先删 swipes 再清标签段落，剩下的 swipes 也一起清。体检 `checkup()` 不认标签名，逐楼先用 `CLOSE_TAG_RE` 找出有结尾的标签名，再按这些名字配对（直接用通用正则会被 `<br>` 这类没结尾的标签拖成 O(n²)），返回 `tagStats`（按字节数前 5），报告和弹窗只列 10 KB 以上的。瘦身对话框第四行有输入框，`d.tagStats` 里 10 KB 以上的标签以小圆片列出，点一下填进去并重新计数（350ms 防抖），输入框内容无论确认还是取消都存进设置。t3 的 M14–M22 测这一段（每段约 5 KB，否则达不到 10 KB 的显示门槛）。

**v1.2.12 的瘦身改动**（用户说目前很稳、问有什么可改进，下面几条她点头后做的）：
- **标签段落要先过预览**。1.2.11 的隐患：瘦身对话框把 `tagStats` 里的大标签都做成可点的按钮，`<content>` 这种故事正文也在里面，说明还把它们统称为思考过程，点错一下老楼的故事就被清了。现在 `plan.tags.per` 记每个标签的楼数、字节数和最靠后一楼的例子，`plan.tags.sample` 是那一楼删完剩下的正文；点「开始瘦身」后 `confirmTags()` 用 `tagPreviewHtml()` 先展示，「返回」回到瘦身对话框（同一个 DOM 元素重新弹，填的和勾的都还在）。`BODYISH`（content、正文、body、story…）这类名字不做成按钮，手填了在预览里红字提醒。体检的说明改成「正文由这些标签段落组成…故事本身那一段不要填」。
- **副本只算酒馆不会补回去的楼**。瘦身完会重新读取，酒馆只显示最近 `power_user.chat_truncation` 楼（默认 100，0 = 全部；从 `ctx().powerUserSettings` 取），显示出来的楼马上被 `ensureSwipes` 补回副本。`shownFrom(total)` 算出显示的第一楼，`slimPlan` 里从这楼起的单份 swipes 记进 `dup.skipped`，不算、不删。之前这些楼删了又被补回，数字虚高，下面的提示也会永远不为零。
- **字节数不重复计**。`plan.tags.bytes` 只算正文里的段落和不会被删的 swipes 里的；会随「重复副本」「备选」一起删的 swipes 里的段落记在 `tags.inDup` / `tags.inAlt`，那一项不清时才加进来（`slimTagBytes(plan, picks)`、`slimBytes(plan, picks)`）。用户会拿「清完约 A → B」和下一次体检对，所以要准。
- **选项记忆**。`settings().slimLast = { dup, reasoning, alt, tags }` 只在确认并做完一次瘦身后写入（`runSlim`），对话框的默认勾选沿用它。`slimTags`（输入框预填）也改成真的用过之后才记，填了又取消的不留（之前是确认取消都存）。
- **一步瘦身**。「当前」页体检按钮下有 `[data-slim-hint]`，`updateSlimHint()` 在面板画完后算（缓存在 `S.slimHint`，签名含聊天 key、楼数、显示范围、最新快照时间、选项，一分钟过期），可清的达到 `S.slimHintMin`（1 MiB）才显示。按钮 `slim-quick` → `quickSlim()`：有 `slimLast` 就只弹一个确认框（列出各项、带标签预览、可「改选项…」），没有就直接开瘦身对话框（这时没有体检结果，`scanTags()` 现算标签统计）。不做全自动：瘦身会改正文并重新读取聊天。
t3 的 M1b、M10、M10b、M23–M32 测这些。

**补存**：保存请求失败 → 记录状态码和响应体，`S.lastSave` 里记这一段连续失败的起点和次数（`{ ok: false, at, detail, status, since, fails }`）。`scheduleRetry`：先按 `S.retryQuick`（3 / 8 / 20 秒）试三次；还不行且 `isTransient(status)`（0 即网络错误、408、429、500、502、503、504）就按 `S.retrySlow`（1 / 2 / 5 分钟，之后一直 5 分钟，最多约两小时）慢慢试，每次先 `serverReachable()`（GET `/csrf-token`）探路，服务器没回来就不上传，免得把几十 MB 白传一遍；413、401、403、400 这类要人处理的不再自动试。回到页面（`visibilitychange`）和 `online` 事件也各触发一次（`retryIfFailing`）。integrity 错误不重试，酒馆自己会弹窗。

**一直存不上时**（v1.2.12；起因是 413 那次用户只看到一条几秒就消失的提示，要翻「记录」才知道原因）：`saveStateChanged` 在第 4 次失败或失败满 30 秒后挂一条不消失的 toast（`S.saveToast`，点了打开面板，这一段失败期间不再弹）。面板顶部的 `[data-save-slot]` 里是常驻横幅（`saveBannerHtml`，哪一页都显示；`updateSaveBanner` 只改这一块，不重画面板，免得打断用户在设置页打字）：从几点起、试了几次、原因、怎么办、「现在再存一次」。`explainSave(ls)` 把状态码翻成大白话（`why` / `todo` / `refresh`）；只有 CSRF 失效（403 且响应里有 csrf）是必须刷新页面的。存上以后横幅和 toast 自动消失，记录里写「补存成功（之前 N 次没存上，前后约 M 分钟）」。

**守门自检**（v1.2.13）：守门、补存、压缩都靠包住 fetch、认出 `/api/chats/get` 和 `/api/chats/save`。酒馆哪天换了地址、换了发请求的办法，或者别的扩展接管了 fetch，小锚就成了摆设，而且不会有任何报错。所以自己核对（状态在 `S.watch`）：
- fetch 包装里每认出一个请求就 `noteSeen(info)`：读取记进 `loadSeen`（聊天键的集合），保存记下时间 `saveSeenAt`（只算键等于当前聊天的）。
- **读取**：`onChatChanged` 一开头调 `checkLoadSeen(info)`。聊天键和上一次 `CHAT_CHANGED` 时不一样（真的换了聊天），而 `loadSeen` 里没有这个键 → 记一次没看到，连续 2 次就提醒；看到一次就清零并撤掉提醒。每次核对完清空 `loadSeen`。不算的情况：启动后的第一次（`prevKey` 还是 `undefined`，那次读取可能发生在小锚装好之前）、同一个聊天的重读、别的扩展手动发的 `CHAT_CHANGED`（键没变）、没开聊天。
- **保存**：`MESSAGE_SENT` 时调 `expectSave()`。酒馆里打字发送是**先存再发事件**（`sendMessageAsUser`），`/send` 是**先发事件再存**，所以不看先后：记下这次的时间 `lastArm`，过 `S.watchWaitMs`（20 秒）再看「上一次核对的那条消息之后，有没有见过这个聊天的保存请求」（`saveSeenAt >= 上一次的 lastArm`）。同一时刻只挂一个定时器。连续 3 次没看到就提醒；`noteSeen` 一看到保存就清零并撤掉提醒。因为第一次核对可能还算着出问题之前见过的那次保存，实际要发 4 条才提醒。只用 `MESSAGE_SENT`：`MESSAGE_RECEIVED` 在打开只有 1 楼的聊天时也会发（`first_message`），而且别的扩展爱手动发它。
- 保存这头除了「酒馆换了办法」，还能抓到酒馆自己的毛病：1.19.x 的 `saveChatConditional` 如果卡在某个不返回的 await 上（比如 integrity 弹窗一直没人处理），`isChatSaving` 一直是 true，之后每次保存都在等锁超时后**悄悄跳过**（开发分支给它加了 60 秒硬超时）。
- 提醒的样子：`setWatchWarn(kind, on)` 写一条「自检」记录、挂一条不消失的 toast（点了打开面板）；面板顶部横幅 `watchBannerHtml()` 和「一直存不上」的横幅共用 `[data-save-slot]`（`topBannerHtml()`）。读取那条说明守门不起作用、快照和恢复照常、让用户更新小锚或复制记录；保存那条让用户先立即快照、看有没有没处理的弹窗、不行就刷新再用快照恢复。
- 「设置」页第一行写着这次打开页面以来看到读取、保存各几次（`[data-watch-line]`）。「复制记录」最上面多两行 `diagLine()`：小锚版本、酒馆版本（`stVersion()` 读 `/version`）、自检计数、浏览器答没答应长期保留快照（`navigator.storage.persisted()`）、UA。
- t3 的 P 组：从一个 iframe 里拿没被包过的 fetch，让聊天相关的请求绕过小锚，模拟「别的脚本接管了 fetch」。t6、t7 结尾各有一项「自检全程没有误报」。

**v1.2.14：副本要核对过才算副本**（用户拿 GPT 审源码的结论来，要求独立核实后修）。之前 `swipes.length <= 1` 就当成重复副本删掉。真实酒馆里就会不一致：流式回复在 `finalizeIntermediaryMessage` 里先 `syncMesToSwipe` 再发 `MESSAGE_RECEIVED`，扩展收到事件后改的只有 `mes`（用假模型接口在 1.19.1 和 1.20.2 上都复现了；非流式是先发事件再同步，没这个问题；界面里手动编辑酒馆会同步，也没问题）。现在 `isDupSwipe(m)`：恰好一条、是字符串、和 `mes` 严格相等；`swipe_id` 没有或是 0；`swipe_info` 没有、是空的，或者只有一条且里面每一项都能在楼里找到一样的（`sameValue` 逐项比，不拼 JSON）。`SWIPE_INFO_STALE`（思维链三项、token 数）不一样也放行：那是酒馆自己的，它以楼里的为准、下次滑动就覆盖；而且以前瘦身清过思维链、当时还在显示范围里的楼，swipe_info 里会剩一份旧思维链，不放行就再也清不掉。其余对不上的整楼 swipes 留着，记进 `plan.dup.differ`（界面上没显示）。`slimPlan` 和 `slim()` 动手前的复核用同一个函数；备选也复核「还是不是多于一条」；没动的从楼数、字节数里减掉，一楼都没动就不保存不重读。留着的副本里有用户点名的标签段落，照清（算在 `tags.bytes` 里）。

**大请求体自动压缩**（v1.2.7，v1.2.14 改过判断和压法，见这段末尾）：2026-11-08 用户的保存全部 413——上个月改的 nginx 500m 被重置回 50m（1Panel 会重写 nginx.conf），聊天刚过 50 MiB。酒馆自己的 `compressRequest` 只压 `minPayloadSize`（256kb）到 `maxPayloadSize`（**默认 8mb**）之间的请求体，且 worker 3 秒超时，所以几十 MB 的聊天一直裸着发。服务器端是 `bodyParser.json({ limit: '500mb' })`，`inflate` 默认开，无条件接受 `Content-Encoding: gzip`。于是守门的保存分支改走 `sendSave()`：请求体是字符串（酒馆没压过）且超过 `S.gzipAbove`（4 MiB）就用 `CompressionStream('gzip')` 压一遍再发，头里加 `Content-Encoding: gzip`（`classify` 在压缩前已经从字符串里拿到了文件名）；服务器回 400/415 且不是 integrity 错误 → 置 `S.gzipBroken`，原样重发一次，之后不再压；任何异常都原样发。设置 `gzipSaves` 默认开。本机 43.3 MB 的测试聊天：压到 4.7 MB，压缩 + 本地上传共 1.5 秒（测试文本重复度高，真实聊天估计压到 15–25%）。注意「恢复成新聊天」走 multipart 的 `/api/chats/import`，压不了，大聊天在反代限制没放开前只能用「覆盖当前聊天」。
v1.2.14 改了两处。一是判断：之前拿 `body.length`（字数）和 4 MiB 比，中文一个字 3 字节，9 MB 的纯中文都不压；现在 `utf8AtLeast()` 先看字数（字数 ≥ 阈值一定够，字数 × 3 < 阈值一定不够），夹在中间的才用 `new Blob([str]).size` 数一次。二是压法：`gzipText()` 每 131072 个字切一块（不切断代理对），编码一块压一块，块之间用 `MessageChannel` 让出主线程（`setTimeout` 切后台会被拖成一秒一次）。GPT 建议的 `new Blob([body])` 也量了，页面进程的内存和卡顿都没有改善（51 MB、4 倍慢：老写法 +212 MB、最长卡 5.1 秒；Blob +213 MB、5.1 秒；分块不让出 +87 MB、5.9 秒；分块加让出 +88 MB、0.1 秒）。

**恢复**
- 新聊天：`/api/chats/import`（multipart，文件字段名必须是 `avatar`），再 `openCharacterChat`
- 覆盖当前：先存一份锁定的"恢复前"快照 → `chat.splice` → `updateChatMetadata(meta, true)` 并沿用当前 integrity → `ctx.saveChat()` → 确认保存成功才 `reloadCurrentChat()`，再 `waitReloaded()` 等楼数真正回来（见「瘦身」一段末尾）

**服务器备份**（v1.2.0，「服务器」页）：`/api/backups/chat/get` 列出、`/api/backups/chat/download` 下载，再走 `importToCharacter()`。文件名 `chat_<key>_<YYYYMMDD-HHMMSS>.jsonl`，`backupKeyOf()` 复刻了服务器的 `getBackupKey`（非 ASCII 名字带 sha256 前 8 位），用来把备份对回角色卡。SHA-256 是纯 JS 实现，因为云酒馆常用 http，浏览器不给 `crypto.subtle`。文件名里的时间是服务器本地时间，只用来排序和原样显示。

`/api/backups/chat/get` 在**服务器端**把 backups 目录里每一份文件都用 readline 串行读一遍（`src/endpoints/backups.js` → `getChatInfo`），本机实测约 100MB/s：200 份 182MB 要 1.9 秒，几 GB 就是几十秒到几分钟，直接走 http://ip:端口 又没有反代超时。1.2.0 的面板 `await` 死等这个接口，期间 `P.busy` 为 true，点别的页签都排队，用户越点「刷新」越叠加扫描——这就是 1.2.0「服务器页一直卡死」的原因。1.2.1 改成：`serverBackups()` 是后台任务，`S.srvJob` 保证同一时刻只有一个请求（刷新、切页都不会再发），`S.srvTimeoutMs` 用 AbortController 超时，失败记在 `S.srvLast` 并保留上一次的列表，面板从不 await 它：没结果时返回「正在读取…已等 N 秒」占位（`tickServerWait` 每秒只改那个 span），读完 `finally` 里 `refreshPanel()` 自动显示。

用户装上 1.2.1 后看到的是 **HTTP 504**：反代（60 秒）等不到酒馆。1.2.2 再改：读到的列表存进 localStorage（`chat_anchor_srv_list`，preview 截到 60 字），打开面板先用它，30 分钟内不自动重读（`SRV_TTL`），刷新页面也不用重读；超时默认 5 分钟；502/504/超时时在面板里直接给三步处理办法（删旧备份、config.yaml 里 `backups.common.numberOfBackups` 调小并设 `backups.chat.maxTotalBackups`、反代 `proxy_read_timeout` 加大），并提醒点「再试一次」前等两分钟（代理放弃了酒馆还在读，叠加扫描会拖慢整个酒馆）。接口本身没有分页、没有按角色过滤，扩展端没法绕过。

**旧插件备份救援**（v1.1.0）：只读打开旧插件的 IndexedDB `ST_ChatBackup`（`backups_meta` / `backups_content`，键 `[chatKey, timestamp]`，内容是整份 jsonl 字符串），在「全部聊天」页顶部列出，可预览、导出、导入成新聊天。库不存在时不会顺手建空库；每次读完就关连接。

`importToCharacter()`：先切到目标角色再导入。酒馆第一次打开角色时才建聊天目录，目录不存在时 `/api/chats/import` 返回 200 + `{error:true}`。

**调试入口**：`window.ChatAnchor`（`open / snapshot / list / stats / log / restoreInPlace / restoreAsNew / checkup / slim / slimPlan / quickSlim / explainSave / canSaveNow / legacy / server / state`）。还有 `diag()`（复制记录用的那两行）。测试用的旋钮都在 `state` 上：`srvTimeoutMs`（服务器列表超时）、`retryQuick` / `retrySlow`（补存间隔）、`watchWaitMs`（自检等保存的时间）、`slimHintMin`（瘦身提示门槛）、`gzipAbove`。

## 不要破坏的约定

- 不 import 酒馆内部文件。
- 所有写库操作走 `enqueue()` 排队，否则 `prune` 会和正在写的快照打架。
- 守门的任何异常都必须放行原请求。误拦一次正常保存比漏拦更糟。
- 未确认的标记不能拦楼数大于 1 的保存。测试 I 就是防这个。
- 每次调用 `ctx()` 重新取，`chatMetadata` 的引用会被 `updateChatMetadata` 换掉。
- 界面颜色只用酒馆主题变量。文案用大白话，按钮写清楚点了会发生什么。

## 测试

`tests/` 全部走环境变量，没有写死的路径：

```bash
# 准备一次：克隆 ST release 分支并装依赖
git clone --depth 1 --branch release https://github.com/SillyTavern/SillyTavern.git ~/st && (cd ~/st && npm install --omit=dev)
pip install playwright   # Chromium 用 Playwright 自带的，或设 CHROMIUM_PATH 指向现成的
# 云端会话里：容器换了以后这些都要重来（克隆、npm install、pip）。先用 add_repo 给 SillyTavern/SillyTavern 开只读，
# 克隆到它指定的 /home/user/sillytavern/sillytavern；pip 的 playwright 版本要和容器里 node 的 playwright 一致（pip install playwright==<那个版本>）。

# 跑全部（起酒馆 → t1 t3 t4 t5 t6 t9 t10 → 关酒馆）
ST_DIR=~/st tests/run.sh
# 只跑一个；KEEP_ST=1 跑完不关酒馆；ST_PORT / ST_DATA / ST_USER 也可改
ST_DIR=~/st KEEP_ST=1 tests/run.sh t5
```

`run.sh` 会把本仓库符号链接进 `$ST_DIR/public/scripts/extensions/third-party/st-chat-anchor`，端口上已有酒馆就直接用。每个脚本自己改 `settings.json`（跳过首次向导、决定小锚启不启用、清掉小锚自己的设置让每轮从默认值开始）、清掉 `data/<用户>/chats/default_Seraphina`。截图和日志在 `tests/out/`（已 gitignore）。

- `stlib.py`：公共库。iPhone 视口 390×844 + 触摸；`Fault` 用 Playwright 路由让某个接口断网 / 返回指定状态码和内容（回调里不能 sleep，会卡住同步 API）；`Hold` 把请求按住不放、调 `release()` 才放行（请求已经过了小锚的 fetch 包装，用来造「正在读取」的那几秒）；`slow_fetch` 在页面里给 fetch 加延迟模拟慢服务器（延迟发生在小锚的包装**之前**，这期间小锚还不知道有读取）；磁盘聊天文件读写；`Checks` 计数。
- `t1_rootcause.py`：不装小锚复现根因，四个场景（断网 reload / 502 openCharacterChat / 200 + 空对象 / 200 但 JSON 不完整），16 项。
- `t3_anchor.py`：A 自动快照，B 去重和跳过，C 断网读取失败，D 502 读取失败，I 第三方读取失败不误拦（含 21 秒等标记作废），E 保存失败补存，F 掉楼检测和覆盖恢复，G 恢复成新聊天，H 面板（含「改了什么」标签、弹窗、忽略字段），J 增量重算，K 大请求体自动压缩，L 体检，E 里还有一直存不上时的横幅、慢速补存、网络恢复时马上补存（E7–E14），N 读取期间的空保存，O 读取返回 200 但内容是空的 / 没读完（含两条不误伤：新聊天、用户自己删光），M 瘦身（含 M11/M13 重读慢、重读中 0 楼，M14–M22 标签段落，M23–M32 预览和一步瘦身），P 守门自检（P1–P6），145 项，约 8 分钟。
- `t4_legacy.py`：旧插件备份救援，8 项。
- `t5_server.py`：服务器备份页。前 7 项是 1.2.0 的（中文文件名角色卡 `韩川央.png` 自动复制、跑完删掉），然后是 1.2.1 的慢服务器不卡面板 / 只发一个请求，1.2.2 的刷新页面后直接用记住的列表 / 504 给处理办法，最后是超时提示保留旧列表，21 项。
- `t6_group.py`：群聊根因复现 + 守门（断网、502 两条路径）+ 掉楼 + 两种恢复 + 自检没有误报，34 项，约 3 分钟。用户说群聊优先级低，但代码已经验证过能跑。
- `t7_compression.py`：酒馆开了 `requestCompression` 时的守门、补存、覆盖恢复，以及酒馆压过的请求体小锚不重复压、自检没有误报，15 项。要另起一个实例：`ST_COMPRESS=1 ST_PORT=8124 ST_DATA=/tmp/st-data2 ST_DIR=~/st tests/run.sh t7`（run.sh 会从 default/config.yaml 生成开了压缩、minPayloadSize 2kb 的配置）。
- `t8_perf.py`：几千楼的性能基线，只打印数字，阈值很宽。`FLOORS=5000 tests/run.sh t8`。
- `t9_slim_gzip.py`（1.2.14）：S 一楼一种情况核对副本判断（29 种）、预估字节数、面板 / 对话框 / 一步瘦身的数字、落盘逐楼比对、计划之后被改的楼不动；Z 阈值上下各一字节、中英 Emoji、块边切在 Emoji 中间、解压一致、各种退路、9 MB 中文聊天真实落盘。62 项，约 40 秒。不依赖酒馆的丢楼缺陷，1.19.1 和 1.20.2 都能跑。
- `t10_load_popup.py`（1.2.15、1.2.16）：读取失败时只有一个弹窗，以及保存算在哪个聊天头上（后者 4 项，两种酒馆都跑）。弹窗部分按酒馆版本选一半跑：≥ 1.20 是五条失败路径（角色断网 / 502 / 内容截断，群聊断网 / 502），含刷新被拖住 6 秒时不冒出第二个弹窗，连后面一共 30 项，约 1 分半；< 1.20 是「正好开着别的弹窗」的等待和取消，一共 10 项。页面刷新被 `Hold` 按住时 Playwright 的 `click` / `evaluate` 会一直等，要让页面自己点、自己采样进 `sessionStorage`。

注意事项：`/send`、`/sendas`、`/cut` 用来模拟发消息、回复、删楼（走 `ctx.executeSlashCommandsWithOptions`）。角色卡 PNG 里记着「当前聊天名」，酒馆打开角色时按它建聊天，所以导入类检查要按 `ctx.chatId` 核对文件，不能数目录里的文件。toast 会盖住面板顶部的页签，计时的点击要先 `toastr.remove()`。路由回调里不能对 gzip 请求体读 `post_data`（会抛 UnicodeDecodeError，请求就永远不放行）。**路由回调只在 Python 正在调 Playwright 的时候才执行**：还有请求没处理完时要等，用 `pg.wait_for_timeout()`，不能用 `time.sleep()`（那几秒里被拦的请求会一直挂着，回调的计数也不会动）。**不要挂 `page.on('request'/'response')`**：Playwright 会把每个请求的请求体整个传给 Python，几十 MB 的聊天保存一次就让 `evaluate` 卡 30 秒，测出来的时间全是假的（`stlib.Console` 因此只挂 console 和 pageerror）。

## 没做和没验证的

1. 「服务器」页在用户环境里已经能读出来了（反代超时 300 秒 + 备份裁到 929 MB）。本机只用 200 份 / 182MB 测过（1.9 秒）。
2. 群聊：守门和两种恢复在 1.19.0 上跑通了（t6）；`openGroupById` 路径只试了 502。用户说群聊没几个人玩，先不花力气。
3. iOS Safari / App 壳：没实测。重点看导出时的 `navigator.share`、切后台时的快照、IndexedDB 会不会被系统清掉。
4. 400 的来源：见上面「用户的服务器环境」，不再追。
5. `requestCompression` 已验证（`tests/t7_compression.py`，13 项）：请求体确实是 gzip（看到 Content-Encoding 和 1f8b 魔数），守门退回"当前聊天"后不误拦、断网仍拦、覆盖恢复能确认保存成功、补存正常。
6. 性能基线（`tests/t8_perf.py`，3000 楼、角色楼带 2 个 swipe、7.8MB 文件，本机 Chromium 141）：酒馆打开 1.4 秒；小锚首次快照把全部楼层写进 IndexedDB 再花 1.7 秒（期间最长的长任务 360ms，含酒馆自己的渲染）；之后内容没变的重算 127ms、改一楼 114ms（含整理），都没有 >50ms 的长任务；连续 15 份快照平均 132ms/份，13 份快照共 3012 个 blob、约 8.3MB；恢复成新聊天 3.1 秒、覆盖恢复 3.2 秒；面板打开 226ms。手机上没量过，预计慢 3–5 倍。
7. 上游报告：草稿在 `docs/upstream-bug-report.md`，还没发到 SillyTavern 的 issues。2026-11-12 把「请求返回 200 也会盖掉存档」的两种情况写进去了。发之前要先在最新版酒馆上重新验证，草稿由她去贴（这个会话碰不了上游仓库）。
8. 小海螺（ipe）每次重载/切后台重写正文且内容不一样，导致小锚不停存快照、酒馆不停往服务器存。要在小海螺的仓库里改成幂等（见上面「改了什么」一段）。可用 `ChatAnchor.diff(newId, oldId)` 验证改完后两次注入是否还有差异。用户说 Image Atelier 已在另一个会话里改过。
   2026-11-09 体检「钟小叶」887 楼 19.8 MB：正文 15.9 MB 里 `<draw>` 段落 9.9 MB（439 楼，每条回复约 22 KB，是小海螺让模型写在正文里的画图指令），`<content>` 5.2 MB 才是故事本身；`extra.ipe_inject_layers` 1.9 MB。清 `<draw>` 前让她去小海螺那边确认三件事：显示已生成的图不依赖正文里的 `<draw>`、重载/切聊天不再往 mes/swipes 里重写、以后画图指令生成完就从正文收走并把大数据放自己的文件。2026-11-12 用户说都处理好了（这边没验证）。之后她在瘦身里填 `draw` 清老楼；清完再体检，若 `<draw>` 的数字又长回来就是重写没改干净。
9. 50 MB 的聊天：v1.2.5 改成增量重算（见「快照」一段）。用户 2026-11-09 实测瘦身：843 楼 55.3 MB → 30.5 MB，压缩后上传 22.1 → 10.6 MB；swipe 副本 15.6 → 0.8 MB（剩的是最近 50 楼 + 渲染过的），思维链 2.8 → 0.13 MB。生图插件和小海螺的数据（约 15 MB）还在，等它们迁移。
10. 大聊天基线（`FLOORS=824 WORDS=1500 EXTRA_KB=40 tests/run.sh t8`，43.3 MB，本机 Chromium）：改前没变化重算 458 ms（27.5 MB 时）、每份快照 400 ms；改后没变化重算 17 ms、改一楼 17 ms、连续 15 份平均 31 ms/份。首次打开仍要全量：酒馆打开 2.5 秒 + 小锚首次快照 1.3 秒。`loadSnapData` 改成按 chatKey 整批 `getAll` 再挑，43 MB 读出来 0.37 秒（原来逐楼 get）。覆盖恢复 6.7 秒，其中酒馆自己的上传 3.5 秒 + 重载 2.3 秒；恢复成新聊天 3.8 秒。之前测出的「35 秒」是测试工具的假象（见测试注意事项）。
11. 用户两次问「还有什么可改进的」，她点头的都做了：2026-11-12 → 1.2.12（标签段落预览、存不上时的横幅、一步瘦身，顺带补了守门第 7、8 条）；2026-12-10 → 1.2.13（在最新版酒馆上重跑测试、守门自检）。她当时说「目前大家用着都不错」。**提过但还没做的**：
    - 让用户都升到 1.2.12 以上（更早的版本拦不住守门第 7 条那两种情况）。`manifest.json` 的 `auto_update` 现在是 false；酒馆文档说打开后「酒馆自己的版本变了的时候」会自动更新扩展。这是分发方式的决定，等她拿主意，没动。
    - 帮助页（给她的用户看的几个大白话问答）。
    - 体检记住上一次的结果，下次直接写出涨了多少、哪一项涨的。
    - 瘦身可选清老楼里别的扩展留下的 `extra.*`（要她先确认那些扩展不再读老楼里的数据）。
    - 上游报告（第 7 条）。
    - 请她在 iPhone 上试一次导出（`navigator.share`）。
    **她明确否决的**：增量保存（在服务器上装配套插件，只传变了的楼）。她说风险太大，不要再提，除非她自己问起。
    顺带核对过：自动锁定的快照（掉楼前 / 恢复前 / 瘦身前）在 `chooseKeep` 里只护最新 8 份，她每次瘦身攒下的「瘦身前」不会无限增长。
12. 1.2.12 守门第 7 条在用户的真实环境里还没遇到过触发（刚发布）。如果她或她的用户看到「没有读取成功…服务器返回的内容是空的」的弹窗，让她把「记录」页复制过来：要分清是服务器真读不出文件（酒馆日志里会有报错）、还是误伤（在别处清空过聊天）。
13. `restoreInPlace` 仍然用 `!c.chat.length` 判断「正在重新读取」。聊天真的是空的（没有开场白的角色、被清空的聊天）时没法覆盖恢复，只能用「恢复成新聊天」。可以改成看 `S.loading`，没动。
14. **酒馆下一个版本要留意的**（2026-12-10 看的开发分支 staging，提交 c96a1d0，版本号还是 1.19.1）。读取和保存聊天的流程没变（`getChat` / `getChatResult` 原样，根因还在），小锚依赖的接口都在。有两处和小锚沾边：
    - 服务器在 integrity 强制覆盖（`force: true`）之前，会先把原文件另存成 `chat_pre_overwrite_<key>_<时间>.jsonl`，和普通备份放在一起，「服务器」页也会列出来。小锚的 `backupKeyOf` 对文件名的解析会把它的 key 认成 `pre_overwrite_<key>`，对不上角色卡。到时候要把这个前缀认出来、标成「覆盖前」——这种备份正是最值钱的。
    - `saveChatConditional` 加了 60 秒硬超时：上传超过 60 秒时它先返回，请求还在后台继续。`slim` / `restoreInPlace` 是 `await saveChat()` 之后立刻看 `S.lastSave` 判断存没存上的，这种情况会误判成「还没存上」（不会丢东西，只是不自动重读）。压缩后一般传不了 60 秒，先不动。
    同一天把 1.2.13 放到这份开发分支上跑了全部脚本（另建 worktree、单独的端口和数据目录）：t1 16、t3 145、t4 8、t5 21、t6 34、t7 15，共 239 项全过。所以下一个版本如果和这份代码差不多，小锚不用改。
    新版本发布后：重搭环境、跑全部脚本；自检（1.2.13）就是为了万一没人跑测试时也能发现。
    **2026-12-30：正式版到了 1.20.2（ee4bd4f），和上面看的开发分支差别很大：**
    - **酒馆自己修掉了丢楼根因**。`getChat()` 读取失败（断网、非 2xx、JSON 不完整）不再塞开场白，改成 `reloadAfterChatLoadError()`：弹「Chat could not be loaded」，点 OK 就刷新页面；服务器 `/api/chats/get` 出异常也改成回 500，不再是 200 + 空对象。之后 `saveChatConditional()` 返回一个永远不结束的 Promise。读出来是空的（200 + 空对象）时仍会塞开场白，但保存带 `newChat` 标记，服务器发现文件已经存在就拒绝覆盖（实测磁盘 301 楼还在）。
    - 所以在 1.20.2 上：t1 复现不出根因（该失败）；t3 的 C 段会一直卡住（`await ctx.saveChat()` 不返回），C、D、O 三段要摘掉才能往下跑；N1 不通过是因为酒馆读取期间自己就不保存了。
    - 弹窗叠在一起的问题 1.2.15 改了（见「守门」第 6 条）。
    - **v1.2.16 改了**：1.20 的角色聊天保存请求体结尾是 `…,"force":false,"new_chat":false}`，`classify()` 认 `avatar_url` 的正则原来只允许后面跟 `force`，认不出文件名，一律退回「当前聊天」。实测两个后果：`/checkpoint-create` 给存档点文件的保存成功，被当成当前聊天「补存成功」，这一段失败和补存定时器被清掉（不过酒馆建完存档点会马上再存一次当前聊天，失败会重新记上，所以旧版最后也补得上，只是多一条假记录）；切到新聊天、新聊天还在读取时，上一个聊天还没发完的保存会被当成空保存拦下。现在后面跟几个简单开关（true / false / null / 整数）都认得，以后酒馆再加也不怕。群聊的 id 在请求体开头，一直没问题。测试在 t10 最后一段，两种酒馆都跑。
      **没管到的**：酒馆开了 `requestCompression` 时（她的服务器开着，默认只压 256 KB–8 MB 的），请求体到小锚手里已经是 gzip，读不出文件名，还是退回当前聊天，1.19.1 和 1.20.2 都一样，一直如此。实测后果只是那条假的「补存成功」，服务器恢复后 10 秒内都补上了。要改得先解压，她同意先不动。
    - 还没做：`chat_pre_overwrite_` 前缀已经进了正式版，「服务器」页还没认它；t1 / t3 / t6 要按酒馆版本分开写期望值；上游报告（第 7 条）基本不用发了。
    - 1.2.14 的回归：1.19.1 上全过（t1 16、t3 145、t4 8、t5 21、t6 34、t7 15、t9 62，共 301 项）；1.20.2 上 t4 8、t5 21、t9 62 全过，t3 摘掉 C、D、O 三段后 122/124，拿 1.2.13 跑同一份也是同样的 122/124（N1 见上；P1 数读取次数，摘掉三段后次数不够）。1.20.2 上的 t6、t7 没跑。
    - 1.2.15 的回归：1.19.1 上 t1 16、t3 145、t4 8、t5 21、t6 34、t7 15、t9 62、t10 6 全过；1.20.2 上 t9 62、t10 26 全过，t3 摘段版还是 122/124（同样两项）。
    - 1.2.16 的回归：1.19.1 上 t1 16、t3 145、t4 8、t5 21、t6 34、t7 15、t9 62、t10 10 全过；1.20.2 上 t9 62、t10 30 全过，t3 摘段版还是 122/124（同样两项）。t1 场景 1、2 原来用 `time.sleep` 等，机器忙时会假失败，改成和场景 3、4 一样了。随后补跑了 1.20.2 上的 t6、t7（摘掉根因复现和读取失败几段，只在 scratchpad 里改的）：20/20、12/12。压缩开着时的读取失败在 1.20.2 上没测。
15. **手机负荷对照**（2026-12-11）。用户问新改的小锚会不会增加手机负荷（她强调只是问问，不一定是小锚的问题）。实际量了，结论是不会。做法：`git archive 0cd0531` 导出 1.2.11，把酒馆 `third-party/st-chat-anchor` 的符号链接在新旧两版之间切换；51.3 MB 的模拟聊天（824 楼，角色楼正文是 `<content>` + 22 KB 的 `<draw>`，`extra` 里 40 KB，带 swipe 副本和思维链）；用 CDP `Emulation.setCPUThrottlingRate` 把处理器调慢 4 倍模拟手机；`PerformanceObserver('longtask')` 数主线程被占的时间；新旧交替各跑三轮。脚本没进仓库（在当时的 scratchpad 里），要重做照这段写。数字（4 倍慢）：
    - 发一条消息到写进磁盘：不装小锚约 11.6 秒；1.2.11 约 6.2 秒；1.2.13 约 6.2 秒。主线程长任务合计：不装约 5.9 秒；新旧版都约 4.9 秒（三轮均值 4.93 对 4.95）。也就是每条消息那五秒主要是酒馆把整个聊天 stringify 再准备上传，装不装小锚都在；小锚的压缩是替换了原样上传的那部分，不是叠加。
    - 打开聊天：不装 8.0 秒；1.2.11 8.0–8.5 秒；1.2.13 8.4–8.6 秒，同一版本多跑几次也有 ±0.3 秒，分不出新旧。小锚的首次快照在酒馆打开完之后约 1.7 秒落库，长任务比不装多约 0.9 秒，新旧版一样（这是 1.0 就有的全量那一遍）。
    - 挂着不动 20 秒：三种情况长任务都是 0。内存：同一时点新旧版一样（112–113 MB）。
    - 新版唯一多出来的：打开面板的「当前」页时算瘦身提示。列表出现慢约 0.1 秒；提示本身默认选项 0.3 秒、带标签段落 1.5 秒（`slimPlan`，10 毫秒一片，没有超过 50 毫秒的长任务），算一次缓存一分钟，面板不开不算。
    - 拆开量（4 倍慢，51 MB）：`JSON.stringify` 约 1.0 秒，`TextEncoder.encode` 约 1.4 秒，`CompressionStream` 约 1.9 秒，其中有一个 2.6 秒的长任务（流的管道在微任务里一口气跑完，中间不让出主线程）。
    没做的优化（她没要求，都是老行为）：压缩时用 `new Blob([body])` 代替先 `TextEncoder.encode` 可以省一次 50 MB 的拷贝，或者挪进 Worker；打开聊天时的全量那一遍可以推到空闲时再做。iPhone 上的 Safari 没量过，上面只说明新旧版的相对差别。
16. **1.2.14 的负荷对照**（2026-12-30）。42.7 MB 的模拟聊天、4 倍慢、1.19.1，新旧各跑两批共 9 次。保存一次：总耗时持平（旧 6.9–8.3 秒，新 6.4–8.6 秒）；主线程最长一次被占 旧 3.5–4.9 秒 → 新 0.7–1.1 秒（剩下的是酒馆自己 stringify）；长任务合计 旧约 5.6–6.9 秒 → 新 1.2–2.4 秒；页面进程内存峰值 旧 277–287 MB → 新多数 215–246 MB（刚打开后的第一次没省，约 288 MB）。算瘦身计划新旧都是约 0.3 秒。新增的开销：4–12 MB 的中文聊天以前不压、现在会压，每 10 MB 按 4 倍慢约 1.2 秒（分成小块，不卡），换来上传小一截。
