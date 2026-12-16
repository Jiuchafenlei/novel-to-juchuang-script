# 即梦交接

先分清用户要本地文件、正式资产库、上画布还是生成视频。上传和视频任务不要捆绑。读同级 [即梦工作室](../../jimeng-studio/SKILL.md) 与[工具说明](../../jimeng-studio/references/tools.md)。本流程不走剧创，不自动调用即梦的剧本导入、资产付费分析、角色或场景生图。工作室原生拆解会涉及正文定稿，不是本流程前提。

## 只需本地卡或直接挂参考

1. 本地交付用[逐卡工具](local.md)；没有上画布指令就停止。交接包每卡有 options、镜头 ID、名称对应和待复核项，状态 local_draft。v1.1 只允许纯净参考图进入视频 ref。交接包 assets 下各项 file 为纯净图绝对路径，board.file 为设定板。两者都不是默认首尾帧。旧包需从新验收表重新导出。
2. 要进即梦时先 jimeng_status。每剧单独的既有绝对 workdir，核对账号、空间和项目。沿用已确认画布，否则 jimeng_canvas_list 让用户选择目标或明确新建，再 jimeng_init 绑定。不得读凭据。用 jimeng_model_list / jimeng_model_describe 查**视频**模型、画幅、时长、参考数量和参数，超额先反馈，不静默弃图或改台词。
3. 临上传重跑 pack 至新版，核对源稿、分镜版本和本地文件哈希。逐卡读选图，检查提示词别名与 ref 一一对应、风格与素材一致。例如提示词里的 `{{R002}}` 对应 `R002=file:纯净图绝对路径`。仅当正式库已有经核对的同一纯净图时，可改为同空间 `R002=resource:素材ID` 或 `R002=node:节点key`。不可换成挂着整板的节点。别名不变，首尾帧与普通 ref 不混用。
4. jimeng_node_create 是 upsert。先 list/get 确认没有重复、在制或手工更改。只写用户准许的卡，传 workdir 和对应的 options，补上已核实的视频 model 及必要参数；不要把整个本地 JSON 当成请求。file 引用会上传；写回已有卡需明确授权，更新参考是整组替换。用 jimeng_node_get 回读，逐卡核对 key、模型、提示词、引用对应的真实资源与时长。保留画布链接与映射。直接挂参考不等于正式库已入库。

## 需要正式栏目时

视频引用用的栏目主图选已审纯净图，例如 cast/R002.ref.png。用户指定另存设定板时，单独区分用途和 key。各图使用自己的真实来源与原词；裁切图记录来源和裁切框，不把整板提示词冒充独立生图请求。

- 人物与场景：为每个版本保留独立 key，如 cast/R002。优先按实时 jimeng_schema_get 的 node create 结果及当前 MCP 可用字段直接**绑定已有图**。如 MCP 没有 asset 选项，不要虚构 options.asset；可用 jimeng_resource_upload 后查 ready，同空间已核对的资产 ID 按 schema 经 options.input 的 JSON 字符串传入 role / scene 的 appearance.assetId（同时核对 type、name、key）。或在目标已绑定目录使用官方 CLI 的 `jimeng-novel node create --type role --key cast/R002 --name 林秋日常 --asset file:cast/R002.ref.png`，前提是当前版本支持该语法。只选一种写入方式。不要用 --ref 冒充卡片主图，不运行图片节点。保留完整原词，能写入时逐字回读，未能核实的字段单列。
- 道具：按[正式资产栏目](../../jimeng-studio/references/assets.md)检查浏览器状态并核实 project_id、canvas_id、team_id。使用 jimeng_asset_create，顶层 kind=prop，传唯一 key、名称、绝对 file 或已就绪的 resource_id（二选一），有真实原词才传 prompt。查 get 验证栏目、图片、提示词和 verified。已有项按版本核对，不能用普通图片栏目代替道具。连接失败保留本地交付，标明未写入。
- 任何提交结果不明只查询原 key、asset_id、任务或回执，不改名重试。不用新建画布或再次生图弥补同步失败。

## 用户明确要拍摄时

按选定卡用 jimeng_credit_estimate 报本批总价和余额；明确同意当前费用后，才用 jimeng_node_run（confirmed_paid:true）提交对应视频节点一次。生图费用不包含视频授权。用原 key 和 jimeng_node_result 轮询、下载、审片，按要求合成。分清报价、实扣与未核实。未授权时只交原卡和下一步，不试扣积分。
