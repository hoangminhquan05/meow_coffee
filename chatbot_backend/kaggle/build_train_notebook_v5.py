"""Sinh notebook Colab `train_meow_tools_colab.ipynb`: fine-tune Qwen3-4B-Instruct-2507 gọi công cụ (cách D, dataset v5).

Chạy lại script này mỗi khi sửa ô hoặc sinh lại dataset v5 (notebook nhúng mã sha của dữ liệu và khuôn chat):
    .venv\\Scripts\\python.exe kaggle\\build_train_notebook_v5.py

Dữ liệu train là dataset/v5/{train,val}_sft.jsonl: prompt + completion ĐÃ dựng bằng khuôn chat Ollama dùng lúc chạy
(datagen/render_v5.py, đã so từng ký tự bằng scripts/check_template_v5.py) → notebook chỉ tokenize, không dựng khuôn.
Khuôn Jinja của model gốc (local/qwen3_instruct_2507.jinja) được nhúng vào notebook và ghi lại vào GGUF khi xuất
→ Ollama dựng prompt cho model fine-tune y như lúc train.
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "train_meow_tools_colab.ipynb"
DATA = ROOT / "dataset" / "v5"
TEMPLATE = ROOT / "local" / "qwen3_instruct_2507.jinja"
GGUF_NAME = "meow-tools-q4_k_m.gguf"


def sha12(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


INTRO = """# Meow Coffee: fine-tune Qwen3-4B gọi công cụ (cách D, dataset v5) trên Colab

**Trước khi chạy**
1. *Runtime → Change runtime type → **T4 GPU***.
2. Tải 2 file `chatbot_backend/dataset/v5/train_sft.jsonl` và `val_sft.jsonl` lên Google Drive, vào thư mục
   **`MyDrive/meow-tools-v1/data/`**. Không tải bộ test khóa (`test_tools.jsonl`).
3. Chọn chế độ ở ô 1: `SMOKE = True` để **thử nhanh** (~15 phút: 20 bước, chấm 40 câu val, không xuất GGUF);
   `SMOKE = False` để **train đủ** (2 epoch, ~1,5–2 giờ, chấm cả val, xuất GGUF).
4. *Runtime → Run all*. Ô 1 hỏi quyền truy cập Drive: chọn đúng tài khoản có thư mục trên.
5. **Chạy thử xong, trước khi train đủ: *Runtime → Restart session*** (giải phóng GPU và model của lần thử; không
   restart thì model đã gắn LoRA lần thử còn trong bộ nhớ, dễ hết VRAM), rồi đặt `SMOKE = False` và *Run all*.

**Kết quả** (trong `MyDrive/meow-tools-v1/out/`): `adapter/` (LoRA), `ckpt/` (để chạy tiếp nếu Colab ngắt),
`train_log.json`, `val_pred.jsonl` + `val_eval.json`, **`meow-tools-q4_k_m.gguf`**.
Colab ngắt giữa chừng → mở lại, *Run all*: ô train tự chạy tiếp từ checkpoint gần nhất trên Drive.

**Sau khi có GGUF** (trên máy): tải `meow-tools-q4_k_m.gguf` về `D:\\mq\\DACN2\\models\\`, chạy
`.\\scripts\\setup_tools_model.ps1`, rồi `scripts\\check_template_v5.py --model meow-tools` và
`scripts\\eval_val_v5.py --model meow-tools`.
"""

CELL_CONFIG = '''# 1) Cấu hình + Google Drive
# Đổi từ SMOKE = True sang False: Runtime → Restart session TRƯỚC, rồi mới Run all (không dùng lại model lần thử).
SMOKE = True  # @param {type:"boolean"}
import glob, hashlib, json, os, time
from google.colab import drive
drive.mount("/content/drive")

BASE = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"   # đúng model gốc đang chạy trong Ollama
DRIVE = "/content/drive/MyDrive/meow-tools-v1"
DATA = f"{DRIVE}/data"
OUT = f"{DRIVE}/out" + ("_smoke" if SMOKE else "")
MAX_LEN = 2048        # mẫu dài nhất ~1 600 token (system + 4 công cụ ≈ 1 000 token)
EPOCHS = 2
LR = 1e-4
SEED = 42
EXPECTED_SHA = __EXPECTED_SHA__   # sha256[:12] lúc sinh notebook — dữ liệu trên Drive phải đúng bản này
CHAT_TEMPLATE = __CHAT_TEMPLATE__
GGUF_NAME = "__GGUF_NAME__"

os.makedirs(OUT, exist_ok=True)
for name, want in EXPECTED_SHA.items():
    path = f"{DATA}/{name}"
    assert os.path.exists(path), f"Thiếu {path} → tải dataset/v5/{name} lên Drive"
    got = hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]
    assert got == want, f"{name}: sha {got} ≠ {want} → file trên Drive không phải bản dataset v5 hiện tại"
print(f"Chế độ: {'THỬ NHANH' if SMOKE else 'TRAIN ĐỦ'} | dữ liệu OK: {DATA} | kết quả: {OUT}")
'''

CELL_GPU = '''# 2) Kiểm tra GPU: hết lượt GPU thì Colab lặng lẽ cấp máy CPU → DỪNG ngay, không chạy tiếp
import shutil, subprocess
assert shutil.which("nvidia-smi"), ("Runtime KHÔNG có GPU (Colab hết lượt GPU, cấp máy CPU) → Runtime → Disconnect and "
                                    "delete runtime, đợi có lại GPU rồi Run all: train chạy tiếp từ checkpoint trên Drive")
print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv"],
                     capture_output=True, text=True, check=True).stdout)
'''

CELL_INSTALL = '''# 3) Cài Unsloth (~3–5 phút) + gguf (đọc metadata file GGUF)
!pip install -q unsloth gguf 2>&1 | tail -n 3
import importlib.metadata as md
for p in ("unsloth", "unsloth_zoo", "transformers", "trl", "peft", "torch", "datasets", "gguf"):
    try:
        print(f"{p:14s}", md.version(p))
    except md.PackageNotFoundError:
        print(f"{p:14s}", "—")
'''

CELL_MODEL = '''# 4) Nạp model gốc 4-bit + gắn LoRA
from unsloth import FastLanguageModel, is_bf16_supported
import torch

model, tokenizer = FastLanguageModel.from_pretrained(BASE, max_seq_length=MAX_LEN, load_in_4bit=True, dtype=None)
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16, lora_dropout=0, bias="none",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    use_gradient_checkpointing="unsloth", random_state=SEED)
model.print_trainable_parameters()
assert tokenizer.eos_token == "<|im_end|>", f"eos {tokenizer.eos_token!r}: completion phải kết thúc đúng bằng eos"
for t in ("<|im_start|>", "<|im_end|>", "<tool_call>", "</tool_call>"):
    assert len(tokenizer(t, add_special_tokens=False).input_ids) == 1, f"{t} không phải 1 token đặc biệt"
'''

CELL_DATA = '''# 5) Dữ liệu: prompt (đã dựng bằng khuôn Ollama) + completion; CHỈ tính loss trên completion
from datasets import load_dataset

raw = load_dataset("json", data_files={"train": f"{DATA}/train_sft.jsonl", "val": f"{DATA}/val_sft.jsonl"})

def encode(ex):
    p = tokenizer(ex["prompt"], add_special_tokens=False).input_ids
    c = tokenizer(ex["completion"], add_special_tokens=False).input_ids
    return {"input_ids": p + c, "attention_mask": [1] * (len(p) + len(c)), "labels": [-100] * len(p) + c}

ds = raw.map(encode, remove_columns=["id", "kind", "group", "prompt", "completion"])
lens = [len(x) for x in ds["train"]["input_ids"]]
print(f"train {len(ds['train'])} | val {len(ds['val'])} | token: trung vị {sorted(lens)[len(lens)//2]}, "
      f"dài nhất {max(lens)} (giới hạn {MAX_LEN})")
assert max(lens) <= MAX_LEN, "Có mẫu dài hơn MAX_LEN → tăng MAX_LEN"

# Kiểm tra mask: phần được học phải đúng bằng completion (lời gọi công cụ / câu trả lời), không dính prompt
for i in (0, 1, 2):
    ex = ds["train"][i]
    learned = tokenizer.decode([t for t, l in zip(ex["input_ids"], ex["labels"]) if l != -100])
    assert learned == raw["train"][i]["completion"], (learned, raw["train"][i]["completion"])
    assert "Khách hỏi" not in learned and "<|im_start|>" not in learned
    print(f"✔ mẫu {i} [{raw['train'][i]['group']}] học:", repr(learned)[:160])
'''

CELL_TRAINER = '''# 6) Trainer: checkpoint lưu trên Drive → Colab ngắt thì Run all lại là chạy tiếp
import transformers
from transformers import DataCollatorForSeq2Seq, Trainer, TrainingArguments

import dataclasses
CKPT = f"{OUT}/ckpt"
kw = dict(
    output_dir=CKPT, per_device_train_batch_size=2, gradient_accumulation_steps=4, per_device_eval_batch_size=2,
    learning_rate=LR, num_train_epochs=EPOCHS, max_steps=20 if SMOKE else -1,
    warmup_steps=0.03,   # transformers ≥5: số thực trong [0, 1) = tỉ lệ số bước (thay warmup_ratio đã bị bỏ)
    lr_scheduler_type="linear", optim="adamw_8bit", weight_decay=0.01,
    fp16=not is_bf16_supported(), bf16=is_bf16_supported(),
    logging_steps=5 if SMOKE else 10, eval_strategy="steps", eval_steps=20 if SMOKE else 200,
    save_strategy="steps", save_steps=20 if SMOKE else 100, save_total_limit=2,
    seed=SEED, report_to="none", remove_unused_columns=False)
# Báo MỘT lần mọi tham số bản transformers này không còn (thay vì lỗi từng cái một)
gone = sorted(set(kw) - {f.name for f in dataclasses.fields(TrainingArguments)})
assert not gone, f"TrainingArguments của transformers {transformers.__version__} không còn: {gone}"
args = TrainingArguments(**kw)
trainer = Trainer(model=model, args=args, train_dataset=ds["train"], eval_dataset=ds["val"],
                  data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100))
'''

CELL_TRAIN = '''# 7) Train (chạy tiếp từ checkpoint nếu có)
resume = bool(glob.glob(f"{CKPT}/checkpoint-*"))
print("Chạy tiếp từ checkpoint" if resume else "Train từ đầu")
t0 = time.time()
stats = trainer.train(resume_from_checkpoint=resume or None)
mins = (time.time() - t0) / 60
logs = trainer.state.log_history
evals = [(l["step"], round(l["eval_loss"], 4)) for l in logs if "eval_loss" in l]
trains = [(l["step"], round(l["loss"], 4)) for l in logs if "loss" in l]
print(f"Xong sau {mins:.1f} phút | {stats.global_step} bước")
print("train loss:", trains[:3], "...", trains[-3:])
print("eval loss :", evals)
json.dump({"minutes": round(mins, 1), "steps": stats.global_step, "n_train": len(ds["train"]), "epochs": EPOCHS,
           "lr": LR, "train_loss": trains, "eval_loss": evals, "smoke": SMOKE, "data_sha": EXPECTED_SHA},
          open(f"{OUT}/train_log.json", "w"), indent=1)
model.save_pretrained(f"{OUT}/adapter")
tokenizer.save_pretrained(f"{OUT}/adapter")
print("Đã lưu LoRA:", os.listdir(f"{OUT}/adapter"))
'''

CELL_EVAL = '''# 8) Chấm nhanh trên val (greedy, đúng prompt lúc chạy). Chấm kỹ (writer.check, ý nghĩa tham số) làm trên máy
#    bằng scripts/eval_val_v5.py với GGUF trong Ollama.
import re
FastLanguageModel.for_inference(model)
tokenizer.padding_side = "left"
rows = [json.loads(l) for l in open(f"{DATA}/val_sft.jsonl", encoding="utf-8")]
if SMOKE:
    rows = rows[:40]

def calls(text):
    out = []
    for m in re.findall(r"<tool_call>\\s*(\\{.*?\\})\\s*</tool_call>", text, re.S):
        try:
            d = json.loads(m)
            out.append((d.get("name"), json.dumps(d.get("arguments", {}), sort_keys=True, ensure_ascii=False)))
        except ValueError:
            out.append(("<hỏng>", m))
    return sorted(out)

preds, B = [], 8
for i in range(0, len(rows), B):
    batch = rows[i:i + B]
    enc = tokenizer([r["prompt"] for r in batch], return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
    with torch.no_grad():
        gen = model.generate(**enc, max_new_tokens=160, do_sample=False, pad_token_id=tokenizer.pad_token_id)
    for r, seq in zip(batch, gen[:, enc["input_ids"].shape[1]:]):
        text = tokenizer.decode(seq, skip_special_tokens=False).split("<|im_end|>")[0]
        want = r["completion"].removesuffix("<|im_end|>")
        preds.append({"id": r["id"], "kind": r["kind"], "group": r["group"], "want": want, "got": text,
                      "tool_ok": [c[0] for c in calls(text)] == [c[0] for c in calls(want)],
                      "exact_calls": calls(text) == calls(want), "exact_text": text.strip() == want.strip()})

with open(f"{OUT}/val_pred.jsonl", "w", encoding="utf-8") as f:
    for p in preds:
        f.write(json.dumps(p, ensure_ascii=False) + "\\n")
call_p = [p for p in preds if p["kind"] == "call"]
summary = {"n": len(preds), "call_n": len(call_p),
           "tool_ok": round(sum(p["tool_ok"] for p in call_p) / max(len(call_p), 1), 3),
           "exact_calls": round(sum(p["exact_calls"] for p in call_p) / max(len(call_p), 1), 3)}
by_group = {}
for p in call_p:
    g = by_group.setdefault(p["group"], [0, 0, 0])
    g[0] += 1; g[1] += p["tool_ok"]; g[2] += p["exact_calls"]
summary["by_group"] = {g: {"n": v[0], "tool": round(v[1] / v[0], 2), "exact": round(v[2] / v[0], 2)}
                       for g, v in sorted(by_group.items())}
print(json.dumps(summary, ensure_ascii=False, indent=1))
for p in [p for p in call_p if not p["exact_calls"]][:12]:
    print("✗", p["group"], "\\n   nhãn:", p["want"][:200], "\\n   ra  :", p["got"][:200])
json.dump(summary, open(f"{OUT}/val_eval.json", "w"), ensure_ascii=False, indent=1)
'''

CELL_GGUF = '''# 9) Xuất GGUF q4_k_m (chỉ khi train đủ; ~15–20 phút) với ĐÚNG khuôn chat của model gốc
import shutil, subprocess
if SMOKE:
    print("Chế độ thử nhanh: bỏ qua xuất GGUF.")
else:
    tokenizer.chat_template = CHAT_TEMPLATE   # khuôn Ollama dùng lúc chạy = khuôn đã dựng dữ liệu train
    work = "/content/meow_gguf"
    model.save_pretrained_gguf(work, tokenizer, quantization_method="q4_k_m")
    # Chỉ tìm trong thư mục xuất (tùy bản Unsloth: work/ hoặc work_gguf/) — không quét cả ổ (có Drive đã mount)
    found = sorted({g for d in (work, f"{work}_gguf") for g in glob.glob(f"{d}/*.gguf") if "q4_k_m" in g.lower()})
    assert len(found) == 1, f"Cần đúng 1 file .gguf q4_k_m trong {work}(_gguf)/, thấy: {found}"
    src = found[0]

    from gguf import GGUFReader
    def chat_template_of(path):
        f = GGUFReader(path).fields["tokenizer.chat_template"]
        return bytes(f.parts[f.data[0]]).decode("utf-8")
    if chat_template_of(src) != CHAT_TEMPLATE:   # Unsloth đổi khuôn → ghi đè lại đúng khuôn
        print("Khuôn trong GGUF khác khuôn model gốc → ghi lại")
        fixed = src.replace(".gguf", ".tpl.gguf")
        subprocess.run(["gguf-new-metadata", src, fixed, "--chat-template", CHAT_TEMPLATE], check=True)
        src = fixed
    assert chat_template_of(src) == CHAT_TEMPLATE, "GGUF vẫn mang khuôn chat sai → KHÔNG dùng file này"
    final = f"{OUT}/{GGUF_NAME}"
    shutil.copy(src, final)
    print("✔ Khuôn chat trong GGUF đúng khuôn model gốc")
    print(final, round(os.path.getsize(final) / 2**30, 2), "GB")
!ls -la "{OUT}"
'''


def code(src: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": src.strip("\n").splitlines(keepends=True)}


def config_cell() -> str:
    expected = {name: sha12(DATA / name) for name in ("train_sft.jsonl", "val_sft.jsonl")}
    template = TEMPLATE.read_text(encoding="utf-8")
    return (CELL_CONFIG.replace("__EXPECTED_SHA__", json.dumps(expected))
            .replace("__CHAT_TEMPLATE__", repr(template)).replace("__GGUF_NAME__", GGUF_NAME))


def notebook() -> dict:
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                     "language_info": {"name": "python"}, "accelerator": "GPU",
                     "colab": {"provenance": [], "gpuType": "T4"}},
        "cells": [{"cell_type": "markdown", "metadata": {}, "source": INTRO.strip("\n").splitlines(keepends=True)}]
                 + [code(c) for c in (config_cell(), CELL_GPU, CELL_INSTALL, CELL_MODEL, CELL_DATA, CELL_TRAINER,
                                      CELL_TRAIN, CELL_EVAL, CELL_GGUF)],
    }


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.write_text(json.dumps(notebook(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
