# P2.7.2 S18 独立标注审核

审核由独立标注子代理完成。只向它提供原问题、冻结题集和已发布通信库，未向它提供预测、优化规则或调参结果。该审核是资料语义复核，未经过具名临床专家审核。

原问题 `How can a carer check understanding even when the answer seems out of context?` 对「谁理解谁」描述不清。原金标准 `comm-efebdb519b3f9b7ff521:47cea0b91534ad09` 对应 NHS 第 12–14 段，直接支持承接看似无关的答复并邀请对方展开。它未提供确认长者理解原问题的依据。

同一资料第 29–34 段 `comm-efebdb519b3f9b7ff521:d8d0de4fa186af43` 说明如何检查**照护者对答复的理解是否准确**。WHO 手册第 44 页的相关段落支持认真对待长者表达，无法单独支持确认理解的技巧。如果问题要求检验**长者是否理解照护者原问题**，本次审核结论为证据不足。

独立审核建议发布候选标注 `S18-v2-proposed`，明确询问两个方面，分别绑定 NHS 第 12–14 段和第 29–34 段。它们应作为两个并列所需证据。新标注版本留待维护者确认，未计入独立正式评分。原 S18 题文、金标准、历史评分和文件哈希均保留。

通过真实 Agent 接口显式提交两个子问题时，两个段落均独立绑定成功。这项验证只覆盖显式分项。冻结题 J01 的隐式问法仍漏掉承接答复的证据。

[原冻结题](backend/tests/fixtures/p27_final_holdout.jsonl#L18) · [独立审核附加标注](data/rag/processed/p272/S18_annotation_v2_proposed.json) · [官方资料](https://www.nhs.uk/conditions/dementia/living-with-dementia/communication/)
