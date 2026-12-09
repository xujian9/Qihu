# P7 第三方来源及许可

P7.8 通过已安装的 Companion Engine 0.6.0 复用 MIT 许可的 ViduAvatar。新增浏览器依赖 `@volcengine/rtc 4.69.5`（BSD-3-Clause）与其依赖 EventEmitter3（MIT），锁定在前端包清单。完整声明随前端产物 `licenses/` 发布。Vidu 平台使用授权、素材权利和视频计费以服务账户及条款为准。[许可文件](frontend/public/licenses) · [P7.8 适配及费用](P7_8_VIDU_RTC_ACCEPTANCE.md)

## P7 首版记录

既有 `companion-engine 0.6.0` 依赖来自 Anima Brain，版权为 Copyright (c) 2026 Anima Brain contributors，许可证为 MIT。后端依赖清单保留原提交和 ZIP 哈希。本轮继续通过既有适配器调用 SQLite 引擎，未复制上游 UI、音视频示例素材、模型权重、品牌或人物形象。依赖包的 `LICENSE` 和 `THIRD_PARTY_NOTICES.md` 继续由发行包保留。再分发上游代码或实质性部分时应保留完整版权和许可声明。上游品牌及形象授权与代码许可分开。[上游许可证](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/LICENSE) · [上游第三方声明](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/THIRD_PARTY_NOTICES.md)

本轮没有新增安装依赖。继续使用项目既有 FastAPI、Pydantic、SQLAlchemy、LangGraph、Vue、Element Plus、Pillow 及浏览器原生接口。浏览器语音服务依设备和浏览器提供商而异。豆包、Vidu 和托管 RTC 仅作为参考，当前栖护没有安装这些客户端、登记服务凭证或启用网络调用。
