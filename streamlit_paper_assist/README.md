
# Streamlit AI 论文修改平台（本地可运行版）

## 包含文件
- `app.py` — 主程序（Streamlit）
- `utils.py` — 辅助函数：文件解析、Demo 模型逻辑、diff 与压缩导出
- `requirements.txt` — 依赖清单
- `README.md` — 使用说明

## 快速开始（Demo 模式，无需 OpenAI API）
1. 在终端中创建并激活 Python 虚拟环境（建议使用 Python 3.8+）。
2. 安装依赖：
   ```
   pip install -r requirements.txt
   ```
3. 启动 Streamlit：
   ```
   streamlit run app.py
   ```
4. 在页面选择 Demo 模式后，上传论文并点击「开始分析（调用模型）」进行演示流程。

## 使用 Production（真实微调模型）
1. 安装依赖后，在系统环境变量中设置 `OPENAI_API_KEY`，或在侧边栏填入。
2. 在侧边栏填写 `MODEL_STEP` 与 `MODEL_ERROR` 的模型名称（你的微调模型）。
3. 选择 Production 模式并运行。注意：utils.call_model_remote 期望 OpenAI Python 包可用并且模型返回可解析的 JSON（错误检测模型需要返回结构化 JSON）。

## 说明
- Demo 模式提供简单启发式示例，**仅用于演示平台交互与日志记录功能**。科研实验请在 Production 模式下接入你的微调模型。
