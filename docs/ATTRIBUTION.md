# 代码与资源来源

- 课程工作台、导师协作逻辑、证据复核及接口集成属于本项目开发内容。原仓库中的多模态解析器及其测试迁入 `packages/materials`，原提交历史保留在 Git 中。
- 账户与学习会话、Spring Boot 基础服务、前端状态和部分工具代码沿用并改造自 VisionaryTutor，版权声明与 MIT 许可见 [LICENSE](../LICENSE)。[上游组件说明](UPSTREAM.md) 保留原有项目的适用范围，未启用的功能不代表当前版本已集成。
- 群聊执行器使用 Microsoft Agent Framework 的 Python 依赖，项目实现任务分配、角色权限、证据核查及消息展示。详见 [框架仓库](https://github.com/microsoft/agent-framework) 和 [依赖清单](../services/mentors/requirements.txt)。
- 工作台的手绘素材来自本项目提供的生成式设计稿。演示课使用合成教学材料与模型生成的学习成果，不能据此推断真实学生表现。OCR、语音模型和可选视觉模型不随仓库分发。
