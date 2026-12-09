"""Sinh notebook Kaggle `train_meow_kaggle.ipynb` (fine-tune Qwen3-4B bằng Unsloth + LoRA).

Chạy lại script này mỗi khi sửa ô:
    .venv\\Scripts\\python.exe kaggle\\build_train_notebook.py

Hai chế độ, tự nhận theo cách chạy:
- Chạy tay trong editor (Interactive)  → THỬ NHANH: 15 bước, kiểm tra mask, chấm 30 câu val, không xuất GGUF.
- Save Version → Save & Run All (Batch) → TRAIN ĐỦ: 2 epoch, chấm cả val, xuất GGUF; Kaggle giữ file output.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "train_meow_kaggle.ipynb"

INTRO = """# Meow Coffee — fine-tune Qwen3-4B nhận diện ý định (Unsloth + LoRA)

**Trước khi chạy:** cột phải → *Session options*: **Accelerator = GPU T4 x2**, **Internet = On**.
**Input:** dataset riêng tư chứa `train.jsonl` + `val.jsonl` (tự tìm trong `/kaggle/input`). **Không** đưa `test.jsonl` lên.

| Cách chạy | Làm gì |
|---|---|
| Bấm *Run All* trong editor | **Thử nhanh** (~10 phút): 15 bước train, kiểm tra mask loss, chấm 30 câu val. Không xuất GGUF. |
| *Save Version* → *Save & Run All (Commit)* | **Train đủ** (chạy nền, tắt máy được): 2 epoch, chấm toàn bộ val, xuất `meow-intent-q4_k_m.gguf`. |

Output của bản Commit: `adapter/` (LoRA), `gguf/*.gguf`, `train_log.json`, `val_eval.json`.
Sau đó: trang version → *Output* → **New Dataset** (Private) `meow-intent-gguf` → gắn vào notebook phục vụ.
"""

CELL_CONFIG = '''# 1) Cấu hình
import glob, json, os, time
os.environ["CUDA_VISIBLE_DEVICES"] = "0"          # Unsloth train trên 1 GPU
os.environ["TOKENIZERS_PARALLELISM"] = "false"

RUN_TYPE = os.environ.get("KAGGLE_KERNEL_RUN_TYPE", "Interactive")
SMOKE = RUN_TYPE != "Batch"      # chạy tay = thử nhanh; Save & Run All = train đủ
EXPORT_GGUF = not SMOKE          # đặt True để ép xuất GGUF khi chạy tay

BASE = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"
MAX_LEN = 1024                   # prompt dài nhất ~600 token
N_TRAIN = None                   # None = đủ 2 100 mẫu; 500 / 1000 để đo learning curve
EPOCHS = 2
LR = 1e-4
SEED = 42
OUT = "/kaggle/working"

found = sorted(glob.glob("/kaggle/input/**/train.jsonl", recursive=True))
assert found, "Không thấy train.jsonl → Add Input → dataset chứa train.jsonl + val.jsonl"
DATA = os.path.dirname(found[0])
assert os.path.exists(f"{DATA}/val.jsonl"), f"Thiếu val.jsonl trong {DATA}"
print(f"Chế độ: {'THỬ NHANH' if SMOKE else 'TRAIN ĐỦ'} ({RUN_TYPE}) | dữ liệu: {DATA}")
'''

CELL_GPU = '''# 2) Kiểm tra GPU — không thấy Tesla T4 thì DỪNG (không train bằng CPU)
!nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv
'''

CELL_INSTALL = '''# 3) Cài Unsloth (~3–5 phút). Nếu báo xung đột phiên bản: Restart & clear outputs rồi chạy lại.
!pip install -q --upgrade unsloth unsloth_zoo 2>&1 | tail -n 3
import importlib.metadata as md
for p in ("unsloth", "unsloth_zoo", "transformers", "trl", "peft", "torch", "datasets"):
    try:
        print(f"{p:14s}", md.version(p))
    except md.PackageNotFoundError:
        print(f"{p:14s}", "—")
'''

CELL_MODEL = '''# 4) Nạp model gốc 4-bit + gắn LoRA
from unsloth import FastLanguageModel, is_bf16_supported
import torch

model, tokenizer = FastLanguageModel.from_pretrained(BASE, max_seq_length=MAX_LEN,
                                                     load_in_4bit=True, dtype=None)
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16, lora_dropout=0, bias="none",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    use_gradient_checkpointing="unsloth", random_state=SEED)
model.print_trainable_parameters()
print("VRAM đang dùng:", round(torch.cuda.memory_allocated() / 2**30, 2), "GB")
'''

CELL_DATA = '''# 5) Dữ liệu: bỏ cột meta, ghép prompt + completion theo khuôn ChatML
# Tự viết khuôn (KHÔNG dùng tokenizer.apply_chat_template): template của Unsloth chèn
# thẻ <think></think> rỗng trước câu trả lời, còn Ollama lúc chạy thật thì không → phải khớp Ollama.
from datasets import load_dataset

def chatml(messages, add_generation_prompt=False):
    text = "".join(f"<|im_start|>{m['role']}\\n{m['content']}<|im_end|>\\n" for m in messages)
    return text + ("<|im_start|>assistant\\n" if add_generation_prompt else "")

raw = load_dataset("json", data_files={"train": f"{DATA}/train.jsonl", "val": f"{DATA}/val.jsonl"})
raw = raw.remove_columns([c for c in ("meta",) if c in raw["train"].column_names])
if N_TRAIN:
    raw["train"] = raw["train"].shuffle(seed=SEED).select(range(N_TRAIN))

def to_text(ex):
    return {"text": chatml(ex["prompt"] + ex["completion"])}

ds = raw.map(to_text, remove_columns=["prompt", "completion"])
lens = [len(tokenizer(t).input_ids) for t in ds["train"]["text"]]
print(f"train {len(ds['train'])} | val {len(ds['val'])} | token dài nhất {max(lens)} (giới hạn {MAX_LEN})")
assert max(lens) <= MAX_LEN, "Có mẫu dài hơn MAX_LEN → tăng MAX_LEN"
print("—— Mẫu đầu tiên sau khi ghép template ——")
print(ds["train"][0]["text"][-700:])
'''

CELL_TRAINER = '''# 6) Trainer + CHỈ tính loss trên câu trả lời (JSON) — kiểm tra mask
from trl import SFTConfig, SFTTrainer
from unsloth.chat_templates import train_on_responses_only

args = SFTConfig(
    dataset_text_field="text", max_length=MAX_LEN, packing=False,
    per_device_train_batch_size=4, gradient_accumulation_steps=2, per_device_eval_batch_size=4,
    learning_rate=LR, num_train_epochs=EPOCHS, max_steps=15 if SMOKE else -1,
    warmup_steps=2 if SMOKE else 15, lr_scheduler_type="linear", optim="adamw_8bit", weight_decay=0.01,
    fp16=not is_bf16_supported(), bf16=is_bf16_supported(),
    logging_steps=5, eval_strategy="steps", eval_steps=15 if SMOKE else 50,
    save_strategy="no", seed=SEED, output_dir=f"{OUT}/ckpt", report_to="none")
trainer = SFTTrainer(model=model, processing_class=tokenizer, args=args,
                     train_dataset=ds["train"], eval_dataset=ds["val"])
trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\\n",
                                  response_part="<|im_start|>assistant\\n")

ex = trainer.train_dataset[0]
kept = [t for t, l in zip(ex["input_ids"], ex["labels"]) if l != -100]
learned = tokenizer.decode(kept)
print("Phần model được học (loss):", repr(learned))
assert learned.startswith("{") and "<think>" not in learned and "Khách hỏi" not in learned, \\
    "Mask SAI: loss đang tính cả prompt → dừng, sửa instruction_part/response_part"
print("Mask đúng ✔ — chỉ học phần JSON")
'''

CELL_TRAIN = '''# 7) Train
t0 = time.time()
stats = trainer.train()
mins = (time.time() - t0) / 60
logs = trainer.state.log_history
evals = [(l["step"], round(l["eval_loss"], 4)) for l in logs if "eval_loss" in l]
trains = [(l["step"], round(l["loss"], 4)) for l in logs if "loss" in l]
print(f"Xong sau {mins:.1f} phút | {stats.global_step} bước")
print("train loss:", trains[:3], "...", trains[-3:])
print("eval loss :", evals)
json.dump({"minutes": round(mins, 1), "steps": stats.global_step, "n_train": len(ds["train"]),
           "epochs": EPOCHS, "lr": LR, "train_loss": trains, "eval_loss": evals,
           "smoke": SMOKE}, open(f"{OUT}/train_log.json", "w"), indent=1)
'''

CELL_SAVE = '''# 8) Lưu LoRA adapter (nhỏ, ~130 MB)
model.save_pretrained(f"{OUT}/adapter")
tokenizer.save_pretrained(f"{OUT}/adapter")
print(os.listdir(f"{OUT}/adapter"))
'''

CELL_EVAL = '''# 9) Chấm trên val ngay trong notebook (greedy) — so khớp nguyên JSON với nhãn
FastLanguageModel.for_inference(model)
tokenizer.padding_side = "left"
val_rows = [json.loads(l) for l in open(f"{DATA}/val.jsonl", encoding="utf-8")]
if SMOKE:
    val_rows = val_rows[:30]

def clean(d):
    return {k: v for k, v in d.items() if v is not None} if isinstance(d, dict) else d

results, B = [], 8
for i in range(0, len(val_rows), B):
    batch = val_rows[i:i + B]
    prompts = [chatml(r["prompt"], add_generation_prompt=True) for r in batch]
    enc = tokenizer(prompts, return_tensors="pt", padding=True).to("cuda")
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=96, do_sample=False,
                             pad_token_id=tokenizer.pad_token_id)
    for r, seq in zip(batch, out[:, enc["input_ids"].shape[1]:]):
        text = tokenizer.decode(seq, skip_special_tokens=True).strip()
        want = json.loads(r["completion"][0]["content"])
        try:
            got, ok_json = clean(json.loads(text)), True
        except ValueError:
            got, ok_json = None, False
        results.append({"msg": r["prompt"][1]["content"].split("Khách hỏi: ", 1)[1],
                        "want": want, "got": got, "raw": text, "json_ok": ok_json,
                        "action_ok": isinstance(got, dict) and got.get("action") == want["action"],
                        "exact": got == want})

n = len(results)
summary = {k: round(sum(r[k] for r in results) / n, 4) for k in ("json_ok", "action_ok", "exact")}
summary["n"] = n
print(summary)
for r in [r for r in results if not r["exact"]][:15]:
    print("✗", r["msg"], "\\n   nhãn:", r["want"], "\\n   ra  :", r["raw"])
json.dump({"summary": summary, "results": results}, open(f"{OUT}/val_eval.json", "w"),
          ensure_ascii=False, indent=1)
'''

CELL_GGUF = '''# 10) Xuất GGUF q4_k_m cho Ollama (chỉ bản Commit; ~10–15 phút) + dọn file lớn
import shutil
if EXPORT_GGUF:
    # Làm trong /tmp (đĩa lớn): bản merge 16-bit + GGUF f16 trung gian ~16 GB,
    # /kaggle/working chỉ cho 20 GB. Chỉ chuyển file q4_k_m cuối cùng về OUT.
    !df -h /tmp /kaggle/working | tail -n 2
    os.chdir("/tmp")
    model.save_pretrained_gguf("/tmp/meow_gguf", tokenizer, quantization_method="q4_k_m")
    os.chdir(OUT)
    ggufs = [g for g in glob.glob("/tmp/**/*.gguf", recursive=True) if "q4_k_m" in g.lower()]
    assert ggufs, "Không thấy file .gguf q4_k_m"
    print("Tìm thấy:", ggufs)
    os.makedirs(f"{OUT}/gguf_final", exist_ok=True)
    final = f"{OUT}/gguf_final/meow-intent-q4_k_m.gguf"
    shutil.move(ggufs[0], final)
    # Bỏ bản merge 16-bit (~8 GB) và file trung gian để output dataset gọn
    for p in glob.glob(f"{OUT}/*"):
        if os.path.basename(p) not in ("adapter", "gguf_final", "train_log.json", "val_eval.json"):
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    print(final, round(os.path.getsize(final) / 2**30, 2), "GB")
else:
    print("Bỏ qua xuất GGUF (chế độ thử nhanh). Bản Commit sẽ tự xuất.")
!ls -la /kaggle/working
'''


def code(src: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": src.strip("\n").splitlines(keepends=True)}


def main():
    nb = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3",
                                    "language": "python"},
                     "language_info": {"name": "python"},
                     "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True,
                                "isGpuEnabled": True}},
        "cells": [{"cell_type": "markdown", "metadata": {},
                   "source": INTRO.strip("\n").splitlines(keepends=True)}]
                 + [code(c) for c in (CELL_CONFIG, CELL_GPU, CELL_INSTALL, CELL_MODEL, CELL_DATA,
                                      CELL_TRAINER, CELL_TRAIN, CELL_SAVE, CELL_EVAL, CELL_GGUF)],
    }
    OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
