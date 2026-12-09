"""Audit dimensions for the P2 medical corpus, independent of index admission."""

import re

REVIEWED_ON = "2026-11-23"
POLICY_CATEGORY = "卫生政策"
REUSE_ALLOWED = {"public_domain_text", "official_administrative_text"}
ASSOCIATION_USE = "取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。"
NIA_TRANSLATION_USE = (
    "取得可核验的官方中文版，或核实译者、译文权利与 NIA 要求的署名声明，由具备医学能力的双语审核者复核正文。"
)

# Topic checks describe the particular local copy. Receiving permission alone would
# not clear these checks.
ASSOCIATION_CHECKS = {
    "Donanemab": "核对适应证、批准地区、风险监测及当前监管版本。排除第 10 页空白页。",
    "Lecanemab": "核对批准地区、给药规格和风险警示，保留版本日期并排除个体用药建议。",
    "亚裔美国人": "核对调查年份、美国样本与人群定义，避免把该人群统计转用于中国老人。",
    "亨廷顿舞蹈症": "核对疾病名称与遗传表述，区分症状管理和治愈。",
    "克雅氏病": "核对疾病亚型、病程及转诊表述，排除其他疾病的推荐卡片。",
    "后皮层萎缩": "核对视觉空间症状与潜在病因的表述，区分症候群和病因。",
    "唐氏综合征": "核对年龄、风险统计口径与筛查建议，避免把关联写成个人预后。",
    "处理他人记忆问题": "核对十步内容是否齐全，并区分美国就医和求助资源的适用范围。",
    "帕金森病": "核对帕金森病痴呆与路易体痴呆的鉴别表述，排除个体诊断规则。",
    "应对治疗方案": "核对药物及可及性段落的当前版本与地域范围。排除第 11 页空白页。",
    "正常压力脑积水": "核对诊断评估与转诊表述，避免承诺干预可以逆转所有症状。",
    "混合性痴呆症": "核对混合病理及例示，和已索引 NIA 痴呆概览去除重合片段。",
    "痴呆症与阿尔茨海默病": "核对综合征与病因的定义边界，和已索引 NIA 疾病概览去除重合片段。",
    "睡眠变化": "核对非药物措施与药物段落，面向家属的科普只纳入审定的通用措施。",
    "科萨科夫综合征": "核对与硫胺素缺乏的关系和急症表述，排除自行治疗建议。",
    "血管性痴呆": "核对与血管性认知障碍的用语及适用范围，与本地非官方概要和 NIA 重合内容去重。",
    "行为治疗": "核对行为管理步骤，复核药物、风险与更新版本，和 NIA 行为管理段落去重。",
    "记忆、认知": "对照当前来源复核药品清单、药物警示和地区适用性，排除可被当成用药方案的段落。",
    "阿尔茨海默病与痴呆症的10个": "核对十条迹象齐全，每条保留语境，与现有阶段和症状段落去重。",
    "阿尔茨海默病与痴呆症诊断": "复核各类检测及批准状态的日期，区分筛查、诊断和分型。",
    "阿尔茨海默病阶段": "核对阶段及个体差异描述，与已索引 NIA 中文阶段资料去除重合片段。",
    "阿杜卡努单抗": "保留停用事件及日期的历史语境，复核不同地区状态。排除第 7 页空白页。",
    "额颞叶痴呆": "核对行为变异与语言亚型，和已索引 NIH 额颞叶疾病手册去除重合片段。",
}
SENSITIVE_TOPICS = (
    "Donanemab",
    "Lecanemab",
    "阿杜卡努单抗",
    "应对治疗方案",
    "记忆、认知",
    "睡眠变化",
    "行为治疗",
    "阿尔茨海默病与痴呆症诊断",
)


def describe_review(row: dict, text: str, proof: dict):
    filename = row["file"]
    review = dict(
        authority="unverified",
        source_verification="unverified",
        freshness="unverified",
        reuse_status="pending",
        document_version="版本未标注",
        publication_date="",
        effective_date="",
        source_page_date="",
        source_check_note="缺少可验证的原始发布记录。",
        admission_reason="来源、版本及索引用途尚未核实。",
        admission_requirements="提供官方发布页、可核验版本和适用于索引及证据展示的使用依据。",
        document_quality_note="文本可抽取，正文完整性仍需结合来源核对。",
        reviewed_on="",
    )
    if not proof and "alz.org" not in filename and "非官方" not in filename:
        return review

    review["reviewed_on"] = REVIEWED_ON
    if row["review"] == "approved":
        review.update(
            authority="authoritative",
            source_verification="verified",
            freshness="fit_for_scope",
            reuse_status="public_domain_text",
            document_version=row["date"] or "官方网页副本，按原文件 SHA-256 固定",
            source_check_note="已核对机构、文档标识与获准使用的正文范围。",
            admission_reason="机构来源及复用范围已核验。仅批准标注的正文范围。",
            admission_requirements="换版、扩大正文范围或改变用途时重新审核。",
            document_quality_note="可提取的获准正文已通过范围核对。",
        )
        if row["date_kind"] == "出版月":
            review["publication_date"] = row["date"]
    elif "alz.org" in filename:
        topic = next((prefix for prefix in ASSOCIATION_CHECKS if filename.startswith(prefix)), "")
        review.update(
            authority="authoritative",
            source_verification="official_reference",
            freshness="time_sensitive" if topic.startswith(SENSITIVE_TOPICS) else "version_unverified",
            reuse_status="permission_required",
            source_check_note="对应协会官网英文主题页。当前中文网页副本的发布身份和版本未核实。",
            admission_reason="协会为专业发布机构。中文副本的版本和译本授权待核，网站条款要求复用许可。",
            admission_requirements=ASSOCIATION_USE + ASSOCIATION_CHECKS.get(topic, "核对正文、版本和适用范围。"),
            document_quality_note="网页打印文本含导航及相关推荐，入库前需定位正文边界并核对中文译文。",
        )
    elif filename.startswith("世界卫生组织"):
        review.update(
            authority="authoritative",
            source_verification="official_reference",
            freshness="version_unverified",
            reuse_status="limited_extracts",
            source_check_note="WHO 中文官网可验证，本地转存文本的版本及完整性仍须对照。",
            admission_reason="WHO 网页条款明确覆盖研究或私人学习的摘录，本项目的全文索引和用户端证据展示范围待确认。",
            admission_requirements="确认该网页有适用许可或取得明确授权，再对照当前官方中文正文、版本与页码并裁定允许范围。",
        )
        if filename.endswith(".docx"):
            review["document_quality_note"] = "DOCX 以段落、表格抽取。需核对正文至参考文献范围，并建立稳定章节定位。"
            review["admission_requirements"] += "核对参考文献和段落定位，只读入与本知识库主题相关的范围。"
        else:
            review["admission_requirements"] += "核对流行病学数字对应的数据年份和一般科普段落。"
    elif "非官方" in filename:
        review.update(
            authority="unverified",
            source_verification="reference_only",
            source_check_note="本地标题页自述为原创、非官方概要。正文末尾的官方链接是引用。",
            admission_reason="概要不是所引用机构发布的原文。作者、版本、审校及授权没有独立依据。",
            admission_requirements="确认原创作者和版权授权，逐条对照引用并完成具名医学审校，再去除与同主题权威原文的重合正文。",
        )
        review["references_in_text"] = re.findall(r"https://[^\s)）]+", text)
    elif row["publisher"].startswith("National Institute on Aging"):
        review.update(
            authority="authoritative",
            source_verification="official_reference",
            freshness="version_unverified",
            reuse_status="translation_pending",
            document_version=row["date"] + "（副本标注审核日期）" if row["date"] else "译本版本未标注",
            source_check_note="NIA 英文来源可追溯。当前中文副本未确认由 NIA 发布。",
            admission_reason="NIA 正文复用政策已定位。中文译者、译本权利及正文准确性尚未核实。",
            admission_requirements=NIA_TRANSLATION_USE + "核对官网当前版本，排除网页横幅、导航和引用外部材料。",
        )
    review.update(proof.get("audit", {}))
    return review
