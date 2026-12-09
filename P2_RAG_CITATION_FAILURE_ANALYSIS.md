# P2.7 历史引用失败分析

11 道指定问题用于开发。P2.6 归档代码按当前原索引重放。以已有金标准原文标记解析到实际片段 ID。在最终验收留出之外单独计分。

| 题号 | 前五金标准名次 前→后 | 直接引用 前→候选→后 | 初步归因 |
| --- | --- | --- | --- |
| communication_p23_holdout/H02 | — → — | 0/1 → 1/1 → 0/1 | 前五漏召回，问答候选未优先选成因，转引一般沟通提示。 |
| communication_p23_holdout/H05 | 5 → 5 | 0/1 → 1/1 → 0/1 | 实物动作证据位于候选尾部，回答选了一般简短指令。 |
| communication_p23_holdout/H09 | 2 → 2 | 0/1 → 1/1 → 0/1 | 看清姿势的对应照明证据进入前五，回答指向一般视听建议。 |
| safety_p24_holdout/H02 | 2 → 2 | 0/1 → 1/1 → 0/1 | 召回离家诱因，选择了通用防走失或发现走失后的内容。 |
| safety_p24_holdout/H03 | 3 → 3 | 0/1 → 1/1 → 0/1 | 召回视觉误认的证据，选择了普通防跌内容。 |
| safety_p24_holdout/H07 | 2 → 2 | 0/1 → 1/1 → 0/1 | 召回用药清单，选择了另一段居家安全资料。 |
| nutrition_sleep_p25_validation/V01 | 2 → 2 | 0/1 → 1/1 → 0/1 | 进一步评估进入前五，选择了一般营养风险概述。 |
| caregiver_support_p26_holdout/H03 | 5 → 5 | 0/1 → 1/1 → 0/1 | 具体拆分、派任务的原文进入前五，答案只引用一般家庭分工。 |
| caregiver_support_p26_cross/X01 | 2／— → 1／4 | 0/2 → 1/2 → 1/2 | 旧合并时只覆盖分工。新回答的夜间灯光来自另一份较相关原文，严格金标准仍不匹配。 |
| caregiver_support_p26_cross/X02 | 5／1 → 4／1 | 1/2 → 1/2 → 1/2 | 旧前五已覆盖双侧，旧答案固定只引用早醒。新版本也引用短期照护，但来源范围比指定原文窄，严格计为漏引。 |
| caregiver_support_p26_cross/X03 | —／— → 1／4 | 0/2 → 1/2 → 1/2 | 旧前五两侧都漏检，新版本识别两方面。沟通侧的等待表达证据与指定 NHS 片段不同，严格计为漏引。 |

p2.7.1 单库和联合重排使开发题完整引用为 8/11。p2.7.2 为避免单库留出退化，保留旧单库排序，开发题完整引用仍为 0/11，至少一方面严格命中由 1/11 增至 3/11。三道旧跨题的新输出均含两个实际摘录，但各有一方面选择了金标准之外的来源。人工审阅保留原标签，未把新来源补进独立评测。

未发现伪造引用 ID 或映射错位。本服务采用原文摘录，因此未调用生成模型，也没有生成模型上下文窗口截断。旧版最多选择一个支持片段，新版在各子问题的重排池选择，优先为每个方面保留一个可追溯片段。

## 按题追踪

下方列出实际询问、预设证据、当次答复与引用。精确的每次 Top-K ID、旧版选择候选池和新版每个子问题重排池见相邻 JSON。用片段 ID 可回查绑定原文。

### communication_p23_holdout/H02

- 问题　阿尔茨海默病患者为何会刚问过一件事又问一次？
- 金标准 ID　`comm-7c4908bed6d94f2f3ab5:1bf94bbc84a53287`
- 旧版 Top-5　`comm-49894953c2e4389a51a7:8bfbb9824e4e7294`、`comm-49894953c2e4389a51a7:6cf38daef50164fb`、`comm-0a4b46301f206121999b:acced522eaab6962`、`comm-49894953c2e4389a51a7:c3677a637551b8e1`、`comm-49894953c2e4389a51a7:a86c1fcdaf8ae5eb`
- 新版 Top-5　`comm-49894953c2e4389a51a7:8bfbb9824e4e7294`、`comm-49894953c2e4389a51a7:6cf38daef50164fb`、`comm-0a4b46301f206121999b:acced522eaab6962`、`comm-49894953c2e4389a51a7:c3677a637551b8e1`、`comm-49894953c2e4389a51a7:a86c1fcdaf8ae5eb`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:acced522eaab6962`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:acced522eaab6962`。

### communication_p23_holdout/H05

- 问题　长者理解指令有困难，能不能拿毛巾这样的物品配合动作？
- 金标准 ID　`comm-0a4b46301f206121999b:acced522eaab6962`、`comm-deb2b2f322925c11aa15:e6f38c5a6cc78571`
- 旧版 Top-5　`comm-0a4b46301f206121999b:7f23b1b7fc200f00`、`comm-7c4908bed6d94f2f3ab5:f7e6564c39479b03`、`comm-49894953c2e4389a51a7:8bfbb9824e4e7294`、`comm-49894953c2e4389a51a7:c3677a637551b8e1`、`comm-deb2b2f322925c11aa15:e6f38c5a6cc78571`
- 新版 Top-5　`comm-0a4b46301f206121999b:7f23b1b7fc200f00`、`comm-7c4908bed6d94f2f3ab5:f7e6564c39479b03`、`comm-49894953c2e4389a51a7:8bfbb9824e4e7294`、`comm-49894953c2e4389a51a7:c3677a637551b8e1`、`comm-deb2b2f322925c11aa15:e6f38c5a6cc78571`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:7f23b1b7fc200f00`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:7f23b1b7fc200f00`。

### communication_p23_holdout/H09

- 问题　视力变差时怎样让认知障碍老人更容易看清对方的姿势？
- 金标准 ID　`comm-deb2b2f322925c11aa15:2d722b94b7705cd0`、`comm-7c4908bed6d94f2f3ab5:f13a49758e26d578`
- 旧版 Top-5　`comm-0a4b46301f206121999b:5c1dd6a17b36617b`、`comm-deb2b2f322925c11aa15:2d722b94b7705cd0`、`comm-7c4908bed6d94f2f3ab5:f13a49758e26d578`、`comm-0a4b46301f206121999b:6ee67bcff267b585`、`comm-deb2b2f322925c11aa15:c449e31fa67cc66b`
- 新版 Top-5　`comm-0a4b46301f206121999b:5c1dd6a17b36617b`、`comm-deb2b2f322925c11aa15:2d722b94b7705cd0`、`comm-7c4908bed6d94f2f3ab5:f13a49758e26d578`、`comm-0a4b46301f206121999b:6ee67bcff267b585`、`comm-deb2b2f322925c11aa15:c449e31fa67cc66b`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:5c1dd6a17b36617b`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `comm-0a4b46301f206121999b:5c1dd6a17b36617b`。

### safety_p24_holdout/H02

- 问题　长者总想出门，怎样寻找离家的诱因，降低日后迷路风险？
- 金标准 ID　`safe-6331bb886a26c9410da1:1d751ce71e4ebd3b`、`safe-6331bb886a26c9410da1:14bfe0407cb58aa3`
- 旧版 Top-5　`safe-6331bb886a26c9410da1:3a24a4931f548554`、`safe-6331bb886a26c9410da1:1d751ce71e4ebd3b`、`safe-6331bb886a26c9410da1:b6bfca1c5411859d`、`safe-6331bb886a26c9410da1:14bfe0407cb58aa3`、`safe-6331bb886a26c9410da1:a3945c33ed9b96d2`
- 新版 Top-5　`safe-6331bb886a26c9410da1:3a24a4931f548554`、`safe-6331bb886a26c9410da1:1d751ce71e4ebd3b`、`safe-6331bb886a26c9410da1:b6bfca1c5411859d`、`safe-6331bb886a26c9410da1:14bfe0407cb58aa3`、`safe-6331bb886a26c9410da1:a3945c33ed9b96d2`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-6331bb886a26c9410da1:3a24a4931f548554`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-6331bb886a26c9410da1:3a24a4931f548554`。

### safety_p24_holdout/H03

- 问题　认知障碍长者会误把地毯看成障碍物吗？怎样减少绊倒？
- 金标准 ID　`safe-2bc83871e3f037173301:fcfa6b550c49b37a`
- 旧版 Top-5　`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`、`safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`、`safe-2bc83871e3f037173301:fcfa6b550c49b37a`、`safe-e5cc203cfd825cf210a7:bcb658ea6072c418`、`safe-2bc83871e3f037173301:48bc397c8cad72dc`
- 新版 Top-5　`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`、`safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`、`safe-2bc83871e3f037173301:fcfa6b550c49b37a`、`safe-e5cc203cfd825cf210a7:bcb658ea6072c418`、`safe-2bc83871e3f037173301:48bc397c8cad72dc`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-e5cc203cfd825cf210a7:fae74bcb5568a647`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-e5cc203cfd825cf210a7:fae74bcb5568a647`。

### safety_p24_holdout/H07

- 问题　准备随时陪家中认知障碍长者就医，哪些用药记录可以先备好给急诊人员？
- 金标准 ID　`safe-5dcf72086a6b840e34e2:11b6d2d2c259f9b6`、`safe-9602dc18b727ca814961:0a02f5d3d67eba13`
- 旧版 Top-5　`safe-30286b75c7674e9cbd64:97a9456e4d2f5653`、`safe-9602dc18b727ca814961:0a02f5d3d67eba13`、`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`、`safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`、`safe-5dcf72086a6b840e34e2:7054c5de1b1e7650`
- 新版 Top-5　`safe-30286b75c7674e9cbd64:97a9456e4d2f5653`、`safe-9602dc18b727ca814961:0a02f5d3d67eba13`、`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`、`safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`、`safe-5dcf72086a6b840e34e2:7054c5de1b1e7650`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-30286b75c7674e9cbd64:97a9456e4d2f5653`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-30286b75c7674e9cbd64:97a9456e4d2f5653`。

### nutrition_sleep_p25_validation/V01

- 问题　如果高龄院友的营养状况持续出问题，什么情况下要请医疗人员作详细评估？
- 金标准 ID　`diet-b5301941c07eba5b2c0f:2b34854919cac0d6`、`diet-fcca3832ef5992ef1e9d:75bc05192b33af41`
- 旧版 Top-5　`diet-fcca3832ef5992ef1e9d:3dcba04b32ba34f6`、`diet-b5301941c07eba5b2c0f:2b34854919cac0d6`、`diet-fcca3832ef5992ef1e9d:75bc05192b33af41`、`diet-24ccba5ada13e32e12be:6837839fc522b037`、`diet-5dcf72086a6b840e34e2:748ef4d81146291b`
- 新版 Top-5　`diet-fcca3832ef5992ef1e9d:3dcba04b32ba34f6`、`diet-b5301941c07eba5b2c0f:2b34854919cac0d6`、`diet-fcca3832ef5992ef1e9d:75bc05192b33af41`、`diet-24ccba5ada13e32e12be:6837839fc522b037`、`diet-5dcf72086a6b840e34e2:748ef4d81146291b`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `diet-fcca3832ef5992ef1e9d:3dcba04b32ba34f6`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `diet-fcca3832ef5992ef1e9d:3dcba04b32ba34f6`。

### caregiver_support_p26_holdout/H03

- 问题　If I ask siblings to share the care, can I break a big request into smaller and specific caregiving tasks?
- 金标准 ID　`support-5dcf72086a6b840e34e2:1f46c1541a09cf51`、`support-34b43fc0cdf2f49fa5aa:7d11933fdecc4ef5`
- 旧版 Top-5　`support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`、`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`、`support-34b43fc0cdf2f49fa5aa:e040cef601b472ee`、`support-a7e4537b6beb514c35b9:aa89b41d7bd04f28`、`support-34b43fc0cdf2f49fa5aa:7d11933fdecc4ef5`
- 新版 Top-5　`support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`、`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`、`support-34b43fc0cdf2f49fa5aa:e040cef601b472ee`、`support-a7e4537b6beb514c35b9:aa89b41d7bd04f28`、`support-34b43fc0cdf2f49fa5aa:7d11933fdecc4ef5`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`。
- 新版答复　以下为已审核资料中的相关原文摘录。 引用 `support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`。

### caregiver_support_p26_cross/X01

- 问题　家属如何分担照护任务，夜里老人起床上厕所又应如何照亮去浴室的通道？
- 金标准 ID　`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`；`safe-5dcf72086a6b840e34e2:b9a18e03c3786b6d`
- 旧版 Top-5　`safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`、`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`、`safe-e5cc203cfd825cf210a7:9f67bbf2cd48502b`、`support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`、`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`
- 新版 Top-5　`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`、`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`、`support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`、`safe-5dcf72086a6b840e34e2:b9a18e03c3786b6d`、`support-5dcf72086a6b840e34e2:1f46c1541a09cf51`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `safe-30286b75c7674e9cbd64:0d4221c8bc3194e7`。
- 新版答复　以下是已核对的原文证据。 引用 `support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`、`safe-e5cc203cfd825cf210a7:fae74bcb5568a647`。

### caregiver_support_p26_cross/X02

- 问题　When someone with dementia wakes too early in the morning and their exhausted carer needs a break, what do the sources say about early waking and short-term respite care?
- 金标准 ID　`support-5dcf72086a6b840e34e2:f2a92de95ab94dc4`；`diet-34b43fc0cdf2f49fa5aa:e95225ba2fde1c86`
- 旧版 Top-5　`diet-34b43fc0cdf2f49fa5aa:e95225ba2fde1c86`、`support-a7e4537b6beb514c35b9:06cf4d2250ff5fce`、`support-a7e4537b6beb514c35b9:bb46e74422b50612`、`support-34b43fc0cdf2f49fa5aa:e040cef601b472ee`、`support-5dcf72086a6b840e34e2:f2a92de95ab94dc4`
- 新版 Top-5　`diet-34b43fc0cdf2f49fa5aa:e95225ba2fde1c86`、`support-a7e4537b6beb514c35b9:bb46e74422b50612`、`diet-5dcf72086a6b840e34e2:37d87983b9c42ba8`、`support-5dcf72086a6b840e34e2:f2a92de95ab94dc4`、`diet-5dcf72086a6b840e34e2:98619b03b0b21311`
- 旧版答复　以下为已审核资料中的相关原文摘录。 引用 `diet-34b43fc0cdf2f49fa5aa:e95225ba2fde1c86`。
- 新版答复　以下是已核对的原文证据。 引用 `diet-34b43fc0cdf2f49fa5aa:e95225ba2fde1c86`、`support-a7e4537b6beb514c35b9:bb46e74422b50612`。

### caregiver_support_p26_cross/X03

- 问题　家人怎样支持老人参与日常决定，并给他说完和回答的时间？
- 金标准 ID　`support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96`；`comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda`
- 旧版 Top-5　`support-34b43fc0cdf2f49fa5aa:c3fd0f062f68439e`、`support-2a6066a3ce1d7e1b0816:c70d45e8ad789822`、`support-2a6066a3ce1d7e1b0816:5fd039a451752921`、`support-2a6066a3ce1d7e1b0816:61b5bfb7cdba2d81`、`support-ce15ac291996a6ce66e4:d5bc761ab1d74c23`
- 新版 Top-5　`support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96`、`comm-deb2b2f322925c11aa15:e6f38c5a6cc78571`、`support-2a6066a3ce1d7e1b0816:5fd039a451752921`、`comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda`、`support-ce15ac291996a6ce66e4:9118537f5c689f59`
- 旧版答复　当前已审核的医学资料不足以回答这个问题。 引用 无。
- 新版答复　以下是已核对的原文证据。 引用 `support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96`、`comm-deb2b2f322925c11aa15:e6f38c5a6cc78571`。

[旧版逐题跟踪](data/rag/eval/p27_dev_before.json) · [候选逐题跟踪](data/rag/eval/p27_dev_candidate.json) · [验收版逐题跟踪](data/rag/eval/p27_dev_after.json)
