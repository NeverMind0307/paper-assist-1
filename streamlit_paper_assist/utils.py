
import io
import json
import re
from collections import defaultdict
from pathlib import Path
import zipfile
import difflib

def parse_uploaded_file(uploaded_file):
    """Parse uploaded txt/docx/pdf to plain text. Handles common encodings."""
    name = uploaded_file.name.lower()
    data = uploaded_file.read()
    if name.endswith(".txt"):
        try:
            return data.decode("utf-8")
        except:
            return data.decode("gbk", errors="ignore")
    elif name.endswith(".docx"):
        try:
            from docx import Document
        except Exception as e:
            raise RuntimeError("docx support not installed. Please install python-docx.") from e
        f = io.BytesIO(data)
        doc = Document(f)
        texts = [p.text for p in doc.paragraphs]
        return "\\n\\n".join(texts)
    elif name.endswith(".pdf"):
        try:
            import PyPDF2
        except Exception as e:
            raise RuntimeError("pdf support not installed. Please install PyPDF2.") from e
        f = io.BytesIO(data)
        reader = PyPDF2.PdfReader(f)
        pages = []
        for p in reader.pages:
            pages.append(p.extract_text() or "")
        return "\\n\\n".join(pages)
    else:
        # fallback
        try:
            return data.decode("utf-8")
        except:
            return data.decode("utf-8", errors="ignore")

# ---------------- Demo model implementations ----------------
def demo_split_into_steps(text):
    """
    Simple heuristic step splitter for demo:
    - split by paragraphs and label common step types based on keywords.
    """
    paragraphs = [p.strip() for p in text.split("\\n\\n") if p.strip()]
    steps = []
    for p in paragraphs:
        label = "other"
        kl = p.lower()
        if any(k in kl for k in ["research", "previous", "related work", "literature"]):
            label = "reviewing previous research"
        elif any(k in kl for k in ["we propose", "this paper", "in this paper", "we present"]):
            label = "presenting contribution"
        elif any(k in kl for k in ["problem", "challenge", "issue", "motivat"]):
            label = "describing a real-world problem"
        steps.append({"label": label, "text": p})
    # render structured text
    out = []
    for i,s in enumerate(steps):
        out.append(f"[step_{i+1}][{s['label']}]\n{s['text']}\n")
    return "\\n".join(out)

# Define 19 demo error names
ERROR_NAMES = [
    "Lack of clear problem statement",
    "Weak literature review",
    "Unclear contribution",
    "Overlong sentences",
    "Incorrect citations",
    "Grammar issues",
    "Passive voice overuse",
    "Vague language",
    "Missing definitions",
    "Poor paragraph structure",
    "Inconsistent tense",
    "Incorrect word choice",
    "Formatting issues",
    "Unsupported claims",
    "Redundancy",
    "Lack of logical flow",
    "Insufficient evidence",
    "Improper use of figures/tables",
    "Reference list problems"
]

def demo_error_detection(step_text):
    """
    Produce a demo JSON list of 19 errors with simple heuristics:
    Each item: {name, status, excerpt, explanation, suggestion}
    """
    out = []
    text = step_text
    for name in ERROR_NAMES:
        status = "no"
        excerpt = ""
        explanation = ""
        suggestion = ""
        # heuristics
        if name == "Overlong sentences":
            # if any sentence > 200 chars
            long_sents = [s for s in re.split(r'[。.!?\\n]', text) if len(s) > 200]
            if long_sents:
                status = "yes"
                excerpt = long_sents[0][:300]
                explanation = "检测到过长句子，可能影响可读性。"
                suggestion = "尝试拆分为更短的句子，保留单一主旨。"
        elif name == "Passive voice overuse":
            if re.search(r'be\s+\\w+ed\\b', text):
                status = "yes"
                m = re.search(r'\\b\\w+\\s+be\\s+\\w+ed\\b', text)
                excerpt = m.group(0) if m else text[:200]
                explanation = "检测到被动语态表达，可能导致句子模糊。"
                suggestion = "将句子改为主动语态以增强表达清晰度。"
        elif name == "Incorrect citations":
            if re.search(r'\\[\\d+\\]|\\(\\w+,\\s*\\d{4}\\)', text):
                status = "no"
            else:
                status = "yes"
                excerpt = text[:150]
                explanation = "未检测到标准引用格式，可能缺少引用。"
                suggestion = "检查引用格式并补充必要文献。"
        elif name == "Grammar issues":
            if re.search(r'\\bteh\\b|\\brecieve\\b|\\boccured\\b', text.lower()):
                status = "yes"
                excerpt = text[:150]
                explanation = "检测到常见拼写错误。"
                suggestion = "使用拼写检查工具或逐句校对。"
        else:
            # default: mark as no for demo
            status = "no"
        out.append({
            "name": name,
            "status": status,
            "excerpt": excerpt,
            "explanation": explanation,
            "suggestion": suggestion
        })
    return out

# ---------------- Remote model call helper ----------------
def call_model_remote(model, prompt, text, api_key=None):
    """
    Minimal wrapper to call OpenAI-like API.
    In production, user should set OPENAI_API_KEY in env or pass `api_key`.
    This function attempts to call `openai` python package if available.
    """
    try:
        import os
        import openai
    except Exception:
        raise RuntimeError("OpenAI python package is not installed. For Production mode, install openai and set API key.")
    if api_key:
        openai.api_key = api_key
    else:
        openai.api_key = os.environ.get("OPENAI_API_KEY")
    if not openai.api_key:
        raise RuntimeError("OPENAI_API_KEY not set. Set in env or pass in the sidebar.")
    # Try ChatCompletion then fallback to the Chat API
    try:
        resp = openai.ChatCompletion.create(
            model=model,
            messages=[{"role":"system","content":prompt}, {"role":"user","content":text}],
            temperature=0
        )
        return resp.choices[0].message["content"]
    except Exception as e:
        # try newer .chat.completions (some SDKs)
        try:
            resp = openai.ChatCompletion.create(model=model, messages=[{"role":"user","content":prompt + "\\n" + text}])
            return resp.choices[0].message["content"]
        except Exception as e2:
            raise

# ---------------- Diff / logging ----------------
def compute_diff_stats(old, new):
    old_words = old.split()
    new_words = new.split()
    seq = difflib.SequenceMatcher(a=old_words, b=new_words)
    insert = delete = replace = 0
    for tag, i1, i2, j1, j2 in seq.get_opcodes():
        if tag == "replace":
            replace += max(i2-i1, j2-j1)
        elif tag == "delete":
            delete += (i2-i1)
        elif tag == "insert":
            insert += (j2-j1)
    return {"insert": insert, "delete": delete, "replace": replace}

def save_session_zip(name, student_id, original_text, step_result, error_data, logs):
    """
    Save a zip containing:
    - original.txt
    - steps.txt
    - errors.json
    - logs.json
    - full_interaction.txt (structured)
    Returns path to zip.
    """
    out_dir = Path("/mnt/data")
    fname = f"{(name or 'student')}_{(student_id or 'id')}_results.zip"
    zip_path = out_dir / fname
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("original.txt", original_text or "")
        z.writestr("steps.txt", step_result or "")
        z.writestr("errors.json", json.dumps(error_data, ensure_ascii=False, indent=2))
        z.writestr("logs.json", json.dumps(logs, ensure_ascii=False, indent=2))
        # full interaction readable
        parts = []
        parts.append("=== ORIGINAL ===\\n")
        parts.append(original_text or "")
        parts.append("\\n\\n=== STEPS ===\\n")
        parts.append(step_result or "")
        parts.append("\\n\\n=== ERRORS ===\\n")
        parts.append(json.dumps(error_data, ensure_ascii=False, indent=2))
        parts.append("\\n\\n=== LOGS ===\\n")
        parts.append(json.dumps(logs, ensure_ascii=False, indent=2))
        z.writestr("full_interaction.txt", "\\n".join(parts))
    return str(zip_path)
