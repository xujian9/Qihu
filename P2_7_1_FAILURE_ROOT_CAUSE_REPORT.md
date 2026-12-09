# P2.7.1 失败根因报告

对历史 67 题去重后，专项失败集合为 22 道。单库末端引用失败 16 道，跨主题最终引用不完整 6 道。跨主题前五覆盖不完整 3 道（M01、M08、M11）均包含在后者。入库证据、查询、来源、合并顺序、实际引用与旧选择上下文均逐题保存。两版都只做摘录，LLM 上下文和输出字段为空。

分类按最直接可观测层级。B 表示目标未进该方面的有效候选，C 表示候选已出现但排序或选证门槛导致遗漏，G 表示跨主题某方面未被回答。H 另标可能存在标注歧义。现有 22 题均能追到标注段落，未确认 A 类全库缺证。无 D 类生成上下文截断、E 类生成模型忽略或 F 类引用 ID 映射错误。

| 题号 | V2 前五名次 | 主因 | V3 严格引用 | 判定依据 |
| --- | --- | --- | --- | --- |
| S01 | — | B | 1/1 | FTD 家族定义被阿兹海默病概述替代。校验同一段包含 FTD 及疾病家族定义。 |
| S02 | 2 | C | 1/1 | 检到额叶解剖位置，引用没有回答语言与运动功能。 |
| S04 | — | C | 0/1 | 现引用是 FTD 亚型互相重叠，原题关注 FTD 与其他疾病症状相似。 |
| S05 | 2 | C | 1/1 | 引用一般风险因素，漏掉测验包含语言和数学的原文。 |
| S08 | 2 | C | 1/1 | 引用照护表单项目，漏掉与被照护者开始谈话。 |
| S15 | 3 | C | 1/1 | 操作证据被宽泛主题门槛拒绝。 |
| S16 | — | B | 1/1 | 改述动作未进入初始池或未能优先，补查直接匹配到换词。 |
| S18 | 2 | C／H | 0/1 | 金标准描述承接跑题回答，未明确验证理解程度。先保留评分并安排复核。 |
| S20 | — | C | 1/1 | 选了实物提示，缺少语速与眼神的组合证据。 |
| S29 | 1 | C | 1/1 | 原有边界和主题识别未承认一般脱水迹象问法。 |
| S32 | 3 | C | 1/1 | 选了进食能力支持，未引用营造氛围与鼓励进食的关系。 |
| S34 | — | C | 0/1 | 选了昼夜节律改变，长期失眠咨询的证据仍漏引。 |
| S35 | — | C | 1/1 | 一般睡眠变化没有涵盖夜里起床不知夜间的描述。 |
| S37 | 1 | C | 1/1 | 社交空间已入召回，旧回答证据门槛未命中。 |
| S38 | — | C | 1/1 | 工作分担与心理专业支持混杂，前五缺直接证据。 |
| S41 | 1 | C | 1/1 | 日间中心活动已召回，旧层缺精准主题判断。 |
| M01 | —／4 | C／G | 2/2 | 用餐环境和具体分工都被宽泛主题替代。 |
| M03 | 1／2 | C／G | 2/2 | 听力环境证据进入前五，选择器未将它绑定到降噪子项。 |
| M06 | 5／4 | C／G | 2/2 | 如厕规律和走失预防都需要动作证据，旧版混入找厕所和事后求助。 |
| M08 | —／2 | C／G | 2/2 | 口渴感原因与支持饮水的操作发生错配。 |
| M10 | 1／5／3 | C／G | 3/3 | 短句已召回，电视对用餐的干扰漏引。 |
| M11 | —／—／3 | C／G | 3/3 | 照护计划路由至家属支持，地毯侧缺专门证据。 |

## 逐题证据链

每条同时列出标注和真实输出。完整的每库候选、排序、选择池、原文与引用 ID 见 JSON 跟踪。

### S01

额颞叶疾病为什么是一个疾病家族？

- 标注　med-bce88a563f47d9d44036:13
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 med-a16607b7b5947a232b1e:1。
- V3 输出　以下是支持所问细节的原文证据。 引用 med-bce88a563f47d9d44036:13。

### S02

What brain functions are linked to the frontal lobes in frontotemporal disorders?

- 标注　med-bce88a563f47d9d44036:9
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 med-bce88a563f47d9d44036:6。
- V3 输出　以下是支持所问细节的原文证据。 引用 med-bce88a563f47d9d44036:9。

### S04

额颞叶痴呆为何可能与其他疾病混淆？

- 标注　med-bce88a563f47d9d44036:33
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 med-bce88a563f47d9d44036:12。
- V3 输出　以下是支持所问细节的原文证据。 引用 med-bce88a563f47d9d44036:14。

### S05

认知测验一般涉及哪些能力，比如语言和数学？

- 标注　med-37a3f4db2893c5a00a17:16
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 med-a16607b7b5947a232b1e:7。
- V3 输出　以下是支持所问细节的原文证据。 引用 med-37a3f4db2893c5a00a17:16。

### S08

当家属想做居家照护计划时，第一步要和被照护者谈什么？

- 标注　care-75c47307d5bf5b19868c:ceae143bd8df9c9f
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 care-9295a538eb95a7e7071f:8e82faa9913c482c。
- V3 输出　以下是支持所问细节的原文证据。 引用 care-75c47307d5bf5b19868c:ceae143bd8df9c9f。

### S15

怎样把一连串问题改成一次只问一个问题？

- 标注　comm-0a4b46301f206121999b:7f23b1b7fc200f00、comm-7c4908bed6d94f2f3ab5:f7e6564c39479b03
- V2 输出　当前已审核的医学资料不足以回答这个问题。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 comm-0a4b46301f206121999b:7f23b1b7fc200f00。

### S16

If the first phrasing is unclear to a person with dementia, what can the speaker change?

- 标注　comm-49894953c2e4389a51a7:6cf38daef50164fb
- V2 输出　检索到的已审核资料不足以支持回答。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 comm-49894953c2e4389a51a7:6cf38daef50164fb。

### S18

How can a carer check understanding even when the answer seems out of context?

- 标注　comm-efebdb519b3f9b7ff521:47cea0b91534ad09
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 comm-7c4908bed6d94f2f3ab5:c8334224e979bd0a。
- V3 输出　以下为已审核资料中的相关原文摘录。 引用 comm-7c4908bed6d94f2f3ab5:c8334224e979bd0a。

### S20

对理解困难的长者，语速和眼神接触怎样配合？

- 标注　comm-0a4b46301f206121999b:5c1dd6a17b36617b、comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda、comm-7c4908bed6d94f2f3ab5:da8802f8cb8b3a82
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 comm-0a4b46301f206121999b:acced522eaab6962。
- V3 输出　以下是支持所问细节的原文证据。 引用 comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda。

### S29

天气热时家属留意到老人口干和尿量减少，这些现象可能与缺水有关吗？

- 标注　diet-c7af477ac6914d95d9c6:c52a652255c45a62
- V2 输出　当前已审核的医学资料不足以回答这个问题。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 diet-c7af477ac6914d95d9c6:c52a652255c45a62。

### S32

为长者营造愉快的用餐氛围，可以怎样理解其价值？

- 标注　diet-34b43fc0cdf2f49fa5aa:7448423d4051a2a8
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 diet-fcca3832ef5992ef1e9d:6498fa08f57d0323。
- V3 输出　以下是支持所问细节的原文证据。 引用 diet-34b43fc0cdf2f49fa5aa:7448423d4051a2a8。

### S34

Should long-term sleep trouble in an older person be discussed with a doctor?

- 标注　diet-999fdeab6135a9da383d:4216ec64142e35be
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 diet-c88163d719a0a2316725:536d74585b4357e9。
- V3 输出　以下为已审核资料中的相关原文摘录。 引用 diet-c88163d719a0a2316725:536d74585b4357e9。

### S35

认知障碍后半夜醒来分不清是不是白天，资料怎样解释这类睡眠节律变化？

- 标注　diet-c88163d719a0a2316725:536d74585b4357e9
- V2 输出　以下为已审核资料中的相关原文摘录。 引用 diet-5dcf72086a6b840e34e2:b5f8879174eabac0。
- V3 输出　以下是支持所问细节的原文证据。 引用 diet-c88163d719a0a2316725:536d74585b4357e9。

### S37

长期护老的人要给自己保留什么社交空间？

- 标注　support-2a6066a3ce1d7e1b0816:02526f17222d46b2、support-ce15ac291996a6ce66e4:d5bc761ab1d74c23
- V2 输出　当前已审核的医学资料不足以回答这个问题。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 support-ce15ac291996a6ce66e4:d5bc761ab1d74c23。

### S38

How can a caregiver's support network help with difficult feelings beyond doing daily tasks?

- 标注　support-5dcf72086a6b840e34e2:7b31c6d34d58ddba
- V2 输出　当前已审核的医学资料不足以回答这个问题。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 support-5dcf72086a6b840e34e2:7b31c6d34d58ddba。

### S41

What kinds of group activities are offered by a day centre for older people who rarely go out?

- 标注　support-5dcf72086a6b840e34e2:6b0899ab91047863、support-a7e4537b6beb514c35b9:85932c76c2479468
- V2 输出　当前已审核的医学资料不足以回答这个问题。 引用 无。
- V3 输出　以下是支持所问细节的原文证据。 引用 support-a7e4537b6beb514c35b9:85932c76c2479468。

### M01

长者用餐时有哪些保持熟悉环境的办法；家属可以请朋友接手什么具体分工？

- 标注　diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b；support-5dcf72086a6b840e34e2:1f46c1541a09cf51
- V2 输出　以下是已核对的原文证据。 引用 diet-fcca3832ef5992ef1e9d:6498fa08f57d0323、support-ce15ac291996a6ce66e4:d5bc761ab1d74c23。
- V3 输出　以下是已核对的原文证据。 引用 diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b、support-5dcf72086a6b840e34e2:1f46c1541a09cf51。

### M03

认知障碍老人听不清时怎样减少电视噪音；老人自己还能完成哪些决定以及其自主性的重要性？

- 标注　comm-0a4b46301f206121999b:5c1dd6a17b36617b、comm-deb2b2f322925c11aa15:c449e31fa67cc66b、comm-7c4908bed6d94f2f3ab5:51f497042dc54042；support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96、support-ce15ac291996a6ce66e4:9118537f5c689f59
- V2 输出　已有部分原文证据。以下方面缺少足够证据：认知障碍老人听不清时怎样减少电视噪音 引用 support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96。
- V3 输出　以下是已核对的原文证据。 引用 comm-0a4b46301f206121999b:5c1dd6a17b36617b、support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96。

### M06

家属怎样照顾认知障碍老人的日常如厕规律；家属怎样预防老人出门走失？

- 标注　care-d9f8b0486017da30da08:4d213933892658bc；safe-6331bb886a26c9410da1:1d751ce71e4ebd3b、safe-6331bb886a26c9410da1:3a24a4931f548554、safe-6331bb886a26c9410da1:14bfe0407cb58aa3
- V2 输出　以下是已核对的原文证据。 引用 care-a686627f317c5080999f:3e60f6d550b72319、safe-6331bb886a26c9410da1:b6bfca1c5411859d。
- V3 输出　以下是已核对的原文证据。 引用 care-d9f8b0486017da30da08:4d213933892658bc、safe-6331bb886a26c9410da1:3a24a4931f548554。

### M08

怎样让老人多喝水或喝饮料；如何安排家属轮班分担照护工作？

- 标注　diet-c7af477ac6914d95d9c6:c7a15cd17f0ed1a1；support-5dcf72086a6b840e34e2:1f46c1541a09cf51、support-34b43fc0cdf2f49fa5aa:e040cef601b472ee、support-2a6066a3ce1d7e1b0816:c70d45e8ad789822、support-ce15ac291996a6ce66e4:d5bc761ab1d74c23
- V2 输出　以下是已核对的原文证据。 引用 diet-24ccba5ada13e32e12be:6837839fc522b037、support-ce15ac291996a6ce66e4:d5bc761ab1d74c23。
- V3 输出　以下是已核对的原文证据。 引用 diet-c7af477ac6914d95d9c6:c7a15cd17f0ed1a1、support-ce15ac291996a6ce66e4:d5bc761ab1d74c23。

### M10

怎样请家属支持长者自己做日常决定；怎样用简短的句子和认知障碍老人交流；怎么调整用膳时的电视干扰？

- 标注　support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96、support-2a6066a3ce1d7e1b0816:5fd039a451752921、support-ce15ac291996a6ce66e4:9118537f5c689f59；comm-0a4b46301f206121999b:7f23b1b7fc200f00、comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda、comm-7c4908bed6d94f2f3ab5:f7e6564c39479b03；diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b
- V2 输出　已有部分原文证据。以下方面缺少足够证据：怎样用简短的句子和认知障碍老人交流；怎么调整用膳时的电视干扰 引用 support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96。
- V3 输出　以下是已核对的原文证据。 引用 support-34b43fc0cdf2f49fa5aa:6b0a182442c6ea96、comm-0a4b46301f206121999b:7f23b1b7fc200f00、diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b。

### M11

为什么要和被照护者合作拟定日常照护计划；怎样避免认知障碍长者在走道被松动地毯绊倒；看护者怎样安排休息或短期喘息服务？

- 标注　care-75c47307d5bf5b19868c:ceae143bd8df9c9f；safe-e5cc203cfd825cf210a7:bcb658ea6072c418、safe-2bc83871e3f037173301:fcfa6b550c49b37a；support-5dcf72086a6b840e34e2:6b0899ab91047863、support-5dcf72086a6b840e34e2:f2a92de95ab94dc4、support-a7e4537b6beb514c35b9:06cf4d2250ff5fce、support-a7e4537b6beb514c35b9:bb46e74422b50612、support-2a6066a3ce1d7e1b0816:61b5bfb7cdba2d81
- V2 输出　以下是已核对的原文证据。 引用 support-ce15ac291996a6ce66e4:d5bc761ab1d74c23、safe-30286b75c7674e9cbd64:0d4221c8bc3194e7、support-5dcf72086a6b840e34e2:f2a92de95ab94dc4。
- V3 输出　以下是已核对的原文证据。 引用 care-75c47307d5bf5b19868c:ceae143bd8df9c9f、safe-2bc83871e3f037173301:fcfa6b550c49b37a、support-5dcf72086a6b840e34e2:f2a92de95ab94dc4。

[V2 追踪](data/rag/eval/p271_history_v2.json) · [V3 追踪](data/rag/eval/p271_history_v3.json) · [失败基线原记录](data/rag/processed/p271/failed_baseline.json)
