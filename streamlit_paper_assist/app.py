
import streamlit as st
from utils import (
    parse_uploaded_file, demo_split_into_steps, demo_error_detection,
    call_model_remote, compute_diff_stats, save_session_zip
)
import time
import os
import json

st.set_page_config(page_title="AI 论文修改平台", layout="wide")
st.title("📑 AI 论文修改平台（本地可运行版）")

st.markdown("""
这是一个可在本地运行的 Streamlit 演示平台。\n
运行方式：
1. 在 `requirements.txt` 中安装依赖：`pip install -r requirements.txt`
2. 启动：`streamlit run app.py`\n
**说明**：平台提供两种工作模式：
- `Demo 模式`（默认）：无需 OpenAI API，使用内置简化逻辑演示步骤划分与 19 项错误检测流程。
- `Production 模式`：使用真实的微调模型，需要设置环境变量 `OPENAI_API_KEY` 与 `MODEL_STEP`、`MODEL_ERROR` 名称，并选择 Production 模式。
""")

mode = st.radio("运行模式", ["Demo（默认，无需API）", "Production（需要OpenAI API）"])

st.sidebar.header("学生信息")
name = st.sidebar.text_input("姓名", "")
student_id = st.sidebar.text_input("学号", "")

st.sidebar.header("配置（Production 模式）")
openai_key_env = st.sidebar.text_input("OPENAI_API_KEY（可留空，用环境变量）", value="")
model_step = st.sidebar.text_input("分step模型名称（MODEL_STEP）", value="your-finetuned-model-1")
model_error = st.sidebar.text_input("错误检测模型名称（MODEL_ERROR）", value="your-finetuned-model-2")
preset_prompt = st.sidebar.text_area("预设提示词（将添加到论文前）", value="你是一个学术论文写作助手，按要求分析并输出结构化结果。")

uploaded = st.file_uploader("上传论文（txt / docx / pdf）", type=["txt", "docx", "pdf"])

if uploaded:
    raw_text = parse_uploaded_file(uploaded)
    st.session_state.setdefault("original_text", raw_text)
    st.session_state.setdefault("name", name)
    st.session_state.setdefault("student_id", student_id)
    st.session_state.setdefault("preset_prompt", preset_prompt)
    st.session_state.setdefault("mode", mode)
    st.session_state.setdefault("model_step", model_step)
    st.session_state.setdefault("model_error", model_error)

    st.subheader("原始论文预览（前 800 字）")
    st.code(raw_text[:800], language="")

    if st.button("开始分析（调用模型）"):
        with st.spinner("分析中 —— 调用分step模型..."):
            if mode.startswith("Demo"):
                step_result = demo_split_into_steps(raw_text)
            else:
                # production: remote API call (user must set key or environment)
                prompt = st.session_state["preset_prompt"] + "\n\n请对下面文本进行语步划分：\n"
                step_result = call_model_remote(
                    model=st.session_state["model_step"],
                    prompt=prompt,
                    text=raw_text,
                    api_key=openai_key_env.strip() or None
                )
        st.session_state["step_result"] = step_result

        st.success("分步结果已生成。现在调用错误检测模型...")

        with st.spinner("错误检测中 —— 调用错误检测模型..."):
            if mode.startswith("Demo"):
                error_data = demo_error_detection(step_result)
            else:
                prompt2 = st.session_state["preset_prompt"] + "\n\n请在下列带语步的文本基础上，检测下列19项错误，输出 JSON。文本：\n"
                error_raw = call_model_remote(
                    model=st.session_state["model_error"],
                    prompt=prompt2,
                    text=step_result,
                    api_key=openai_key_env.strip() or None
                )
                try:
                    error_data = json.loads(error_raw)
                except Exception:
                    st.error("无法解析模型返回的 JSON，展示原始文本。请检查模型输出格式。")
                    st.code(error_raw)
                    error_data = []
        st.session_state["error_data"] = error_data
        st.success("错误检测完成。请在下方查看并逐项修改。")

    # If analysis done, show step result and error list
    if st.session_state.get("step_result"):
        st.subheader("模型1 — 语步划分结果（可展开全文）")
        st.text_area("Step 分割结果", value=st.session_state["step_result"], height=200)

    if st.session_state.get("error_data"):
        st.subheader("模型2 — 19 项错误检测")
        logs = st.session_state.get("logs", [])
        error_data = st.session_state["error_data"]

        cols = st.columns([1,3])
        with cols[0]:
            st.write("错误总览")
            for idx, e in enumerate(error_data):
                status = e.get("status", "unknown")
                st.write(f"{idx+1}. {e.get('name','Error')} — {status}")
        with cols[1]:
            st.write("展开查看并修改")
            for idx, e in enumerate(error_data):
                key = f"err_{idx}"
                with st.expander(f"{idx+1}. {e.get('name','Error')} — {e.get('status','unknown')}"):
                    st.write("**错误位置 / 摘要：**")
                    st.write(e.get("excerpt","(无摘录)"))
                    st.write("**个性化解释：**")
                    st.write(e.get("explanation","(无解释)"))
                    st.write("**AI 建议：**")
                    st.write(e.get("suggestion","(无建议)"))
                    old_text = e.get("excerpt","")
                    new_text = st.text_area(f"在此进行修改（错误 {idx+1}）", value=old_text, key=f"edit_{idx}", height=120)
                    c1, c2, c3 = st.columns([1,1,1])
                    if c1.button("提交修改并检查", key=f"submit_{idx}"):
                        t0 = time.time()
                        # call model to check
                        if mode.startswith("Demo"):
                            # demo: naive check: if new_text != old_text mark fixed
                            fixed = new_text.strip() != old_text.strip()
                            ai_feedback = {"fixed": fixed, "comment": "Demo 模式：若文本被改动则判定为已修改。"}
                        else:
                            prompt_check = f"请判断下面的文本是否修正了指定错误（返回 JSON 格式）。\n原文片段：{old_text}\n修改后：{new_text}\n错误项：{e.get('name')}"
                            raw = call_model_remote(model=st.session_state["model_error"], prompt=prompt_check, text="", api_key=openai_key_env.strip() or None)
                            try:
                                ai_feedback = json.loads(raw)
                            except Exception:
                                ai_feedback = {"fixed": False, "comment": "无法解析模型返回内容"}
                        t1 = time.time()
                        dt = round(t1 - t0, 2)
                        diff = compute_diff_stats(old_text, new_text)
                        entry = {
                            "error_index": idx,
                            "error_name": e.get("name"),
                            "old_excerpt": old_text,
                            "new_excerpt": new_text,
                            "diff": diff,
                            "time_spent_s": dt,
                            "ai_feedback": ai_feedback
                        }
                        logs.append(entry)
                        st.session_state["logs"] = logs
                        st.success(f"提交完成，用时 {dt} 秒。AI 反馈：{ai_feedback}")
                    if c2.button("标记放弃此项修改", key=f"giveup_{idx}"):
                        entry = {
                            "error_index": idx,
                            "error_name": e.get("name"),
                            "old_excerpt": old_text,
                            "new_excerpt": None,
                            "diff": None,
                            "time_spent_s": None,
                            "ai_feedback": {"fixed": False, "comment": "学生选择放弃修改"}
                        }
                        logs.append(entry)
                        st.session_state["logs"] = logs
                        st.warning("已标记为放弃。")
                    if c3.button("恢复原文", key=f"reset_{idx}"):
                        st.session_state[f"edit_{idx}"] = old_text
                        st.experimental_rerun()

        st.markdown("---")
        st.subheader("修改日志（最近 20 条）")
        st.write(st.session_state.get("logs", [])[-20:])

        # Download zip of results
        st.markdown("### 导出 / 下载")
        if st.button("生成并准备下载压缩包"):
            zip_path = save_session_zip(
                name=st.session_state.get("name",""),
                student_id=st.session_state.get("student_id",""),
                original_text=st.session_state.get("original_text",""),
                step_result=st.session_state.get("step_result",""),
                error_data=st.session_state.get("error_data",[]),
                logs=st.session_state.get("logs",[])
            )
            with open(zip_path, "rb") as f:
                st.download_button("⬇️ 下载包含全部结果的 ZIP", data=f, file_name=zip_path.split(os.sep)[-1])
            st.success("压缩包已生成。")
