# 分集与事实锁定格式

仅在有完整大纲且需逐集锁定时建立此清单。只查事实、局修以及不限时的逐章稿不需要此表。章中切断时，在 ending 和 knowledge 里记录本季最后一个可用事件与保留信息，另行回读核实。脚本只按章和指定词验证，不能核实整段含义。

在工作区用实际路径和集号替换示例；分批从 1 开始，后续只能接上批通过进度。角色、场景与道具台账存在时附加 --bible work/asset_bible.json。先复审内容，候选稿和断点使用项目独立路径。只读或合稿时不传 --save-tail。

```sh
python -B scripts/qa_pipeline.py --input work/batch.txt --output work/candidate-01-04.txt --project work/project.json --start-ep 1 --end-ep 4 --strict-assets --save-tail work/state.json
python -B scripts/qa_pipeline.py --input work/merged.txt --check-only --project work/project.json --strict-assets
```

每个项目独立 work 目录。原著和已确认的分集方案只读。先把方案的每集章号、秒数、当集动作与尾钩逐条映射进 project.json。文件路径相对该 JSON 所在目录或绝对路径。原著要求 UTF-8 且章节以“第1章”或“第1回”起头。摘要、旧版脚本、网上续更都不能替代原文。

示例是结构说明而不是本剧剧情。将示意字符串换成实值。用 Get-FileHash -Algorithm SHA256 或 sha256sum 获取源文件哈希（小写）。批量创作可先写分批工作稿，在独立的全剧锁定清单齐备后再逐批验收。某批未写的未来剧情不得充作既成事实。

```json
{
  "source": "原著.txt",
  "source_sha256": "原著文件字节的SHA256",
  "plan": "确认大纲.md",
  "plan_sha256": "大纲文件字节的SHA256",
  "total": 1,
  "seconds": 90,
  "tolerance": 6,
  "episodes": [{
    "episode": 1, "seconds": 90, "allowed": [1,2],
    "beat": "拒绝接手旧店", "ending": "她又走了回来",
    "chapter": 2, "quote": "她转头又走了回来",
    "script_anchor": "门槛", "tail_terms": ["钥匙"],
    "change": "把第二章的决定前移作尾钩。钥匙的细节是剧版设计。",
    "knowledge": "姐姐仍不知道妹妹把店保住了。",
    "timing": [{"shot": 3,"seconds": 4.0,"overlap": 1.0,"reason": "门口停顿最后一秒与同期对白重叠"}]
  }],
  "rules": [
    {"start": 1,"end": 1,"required": false,"pattern": "姐姐：我知道店保住了","reason": "消息未公开"},
    {"start": 1,"end": 1,"required": true,"pattern": "门槛|台阶","reason": "保留门口等待的母题"}
  ]
}
```

- 一集至少一条来自指定章正文的原句短锚（6至20字）和剧本词。可再指定结尾最后8行需出现的词，或对关键集分别定义伏笔埋设和回收的正则规则。只在正文中查，不能用人物清单或道具清单充数。
- 每次审查记录谁发现了什么、谁还不知道、道具由谁带入、哪个动作兑现早先承诺。改编差异写明删、并、调序、改写、原创表演的原因；不能把新台词标成原文。比对计划和正文由读者独立复核，哈希只能发现文件变动。
- 语速基准每秒4.2字、句间0.45秒，独立动作每条2.5秒，紧接镜头的画外音已有重叠扣减。timing 可选，shot 是集内从1起的动作行序号；确有长停顿、同期动作或蒙太奇时才重估。以 seconds 减去 overlap 替代该条原时长，不重复扣同一画外音。报告同时保留初估和复估，不倒填数字冒充录音实测。
- 审核失败时报告留在独立文件，禁止发布和推进。重写上一批或修改已锁定项目应使用新工作目录复核受影响批次，不要覆盖旧断点。台账不是脚本正文，绝不上传原文作为证明。
