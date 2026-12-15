"""待人工审核的适老说明。仅登记隔离站已实际选中的英文原句。

v2（2026-12-10）：按原文核对补全要点并统一称“长辈”，新增厕所门标记一条。
草稿由开发人员整理，不经模型自动盖章；人工审校通过后才可移入 care_explanation.REVIEWED。
"""

DRAFT_VERSION = "p1061-zh-draft-v2"
DRAFTS = {
    "med-37a3f4db2893c5a00a17:5": {
        "It’s important to consider a person’s current abilities and to monitor for changes over time that could signal dementia.":
            "先了解长辈现在能做哪些事，再留意这些能力有没有随时间变化。这些变化可能是认知障碍的线索。",
    },
    "care-2d95ba417ca12ab90b47:6525d952b58c69d7": {
        "Resistance to Bathing o Experiment with changing days and times of bathing o Ensure the environment is comfortable and free from distractions o Allow them some control over actions they are still able to do o Make simple and direct statements such as “Your bath is ready!”":
            "如果长辈不愿洗澡，可以试着换一天或换个时间。让环境舒适，少些干扰。还能自己做的步骤，尽量让长辈自己来做或自己决定。提醒时把话说得简单直接，比如“可以洗澡了”。",
    },
    "comm-7c4908bed6d94f2f3ab5:2273ad8ad0e0c4b9": {
        "In case of repetition, try to focus on comforting the person you care for. z Try to identify what comes before the repetitive behaviour and what may increase it.":
            "如果长辈反复问或反复做同一件事，先试着安抚。留意反复出现前发生了什么，以及哪些情况可能让反复更频繁。",
    },
    "safe-2bc83871e3f037173301:48bc397c8cad72dc": {
        "It can help to avoid confusion and reduce the risk of falls.":
            "家里光线更清楚，可能帮助长辈少些困惑，也有助于降低跌倒风险。",
        "Try to reduce glare, shadows and reflections.": "尽量减少刺眼的光、阴影和反光。",
    },
    "diet-5dcf72086a6b840e34e2:98619b03b0b21311": {
        "People with Alzheimer’s also may experience sundowning — restlessness, agitation, irritability, or confusion that can begin or worsen as daylight begins to fade.":
            "有些阿尔茨海默病患者在天快黑时，可能开始出现或更明显地感到坐立不安、焦躁、易怒或糊涂。这种现象叫“日落综合征”。",
        "Being overly tired can increase late-afternoon and nighttime restlessness.":
            "太累时，傍晚和夜里可能更容易坐立不安。",
    },
    "care-c22b531977cd209cabec:5adb87cd4478dd4d": {
        "put a sign on the toilet door – pictures and words work well":
            "可以在厕所门上贴个标记，图画加文字通常更容易认出来。",
    },
}
